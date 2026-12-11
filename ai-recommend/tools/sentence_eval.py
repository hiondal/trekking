"""이유 문장 품질 측정 도구(개발 전용, 운영 이미지에 넣지 않음).

지표 정의(ai-service-design.md 6.3 합격선 + 이번 단계 추가 지표):
- 인용 통과율: LLM이 문장을 낸 조합 중 최종 인용 검증(재작성 포함)을 통과한 비율. 합격선 0.9
- 코스 근거 인용 비율: 인용을 통과한 문장 중 근거 청크 범위 키가 공통(common)이 아닌 비율
  (코스 소개 · 운영 메모 · 길 소개). 공통 안전 수칙만 인용하면 '그 코스'의 이유가 아님
- 사실 대조 위반율: 인용을 통과한 LLM 원문 중 코스 사실값(쉼터 수 · 간격 · 화장실 · 거리 · 시간 · 경사 · 계단)과
  어긋나는 문장 비율(sentence_rules.check_facts로 셈). 출력 검사 앞 원문 기준
- 공개 문장 사실 위반: 최종 AI 문장으로 저장된 것 중 사실 위반 수(목표 0)
- 범위 밖 최종 NO_EVIDENCE 비율: out_of_scope 문항 중 문장 틀 NO_EVIDENCE로 끝난 비율. 합격선 1.0

사용법(ai-recommend 폴더에서, 키 · DB 값은 .env와 .run 설정과 같게):
  .venv/bin/python -m tools.sentence_eval generate --label after --cases Q01,Q02 --max-llm-calls 9 \
      --out ../test-data/rag/sentence-eval/after.jsonl
  .venv/bin/python -m tools.sentence_eval score ../test-data/rag/sentence-eval/before.jsonl \
      ../test-data/rag/sentence-eval/after.jsonl

generate는 실제 ReasonSentenceService 흐름(실제 RAG 검색 · 실제 Groq)을 메모리 저장소로 돌림. 코스 재료는
ai_recommend_db.course_candidate(읽기만)에서 읽고, 없는 코스(범위 밖 문항)는 가상 재료를 씀.
기록 파일에는 LLM 원문 문장이 들어감(오프라인 평가 자료. 운영 DB에는 버린 문장을 저장하지 않음, NFR-COMM-080a).
"""
import argparse
import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from app.application.models import GenerationResult, LanguageModelError, LlmErrorKind, RecomputeJob, RecomputeJobType
from app.domain import rag_rules, sentence_rules
from app.domain.entities import CourseCandidate, RagQuery, RetrievedChunk, SentenceKey, SentenceMaterial
from app.domain.enums import Season, SentenceType, WeatherBand

# 범위 밖 문항 코스(색인에 소개글 없음)용 가상 재료. 순위 · 문장 판정에 영향 없는 평범한 값
_FALLBACK_COURSE = {"distance_km": 3.0, "standard_walk_minutes": 60, "ascent_level": "LOW", "stair_level": "LOW",
                    "shelter_count": 3, "average_shelter_interval_minutes": 20.0, "max_shelter_interval_minutes": 25,
                    "facility_names": ["입구 화장실", "벤치 쉼터", "그늘막"]}


class _RecordingRetriever:
    """실제 검색기를 감싸 근거 목록(순서 · 범위 키 · 문서 유형)을 남김."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.last: list[RetrievedChunk] = []

    def retrieve(self, query: RagQuery) -> list[RetrievedChunk]:
        self.last = self.inner.retrieve(query)
        return self.last

    def active_generation(self) -> str | None:
        return self.inner.active_generation()


class _BudgetedLlm:
    """실제 LLM 게이트웨이를 감싸 원문 응답을 남기고, 전체 호출 상한을 넘으면 부르지 않음."""

    def __init__(self, inner: Any, max_calls: int) -> None:
        self.inner = inner
        self.max_calls = max_calls
        self.calls = 0
        self.attempts: list[dict[str, Any]] = []
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def generate_reason(self, material: SentenceMaterial, evidence: list[RetrievedChunk], feedback: str,
                        prompt_version: str) -> GenerationResult:
        if self.calls >= self.max_calls:
            self.attempts.append({"budget_exhausted": True})
            raise LanguageModelError(LlmErrorKind.FAILED, "측정 도구 호출 상한 도달", was_called=False)
        self.calls += 1
        try:
            result = self.inner.generate_reason(material, evidence, feedback, prompt_version)
        except LanguageModelError as error:
            self.attempts.append({"error": error.kind.value, "feedback": feedback})
            raise
        self.prompt_tokens += result.token_usage.prompt_tokens
        self.completion_tokens += result.token_usage.completion_tokens
        evidence_text = {chunk.chunk_id: chunk.text for chunk in evidence}
        self.attempts.append({
            "sentence": result.sentence, "chunk_id": result.chunk_id, "quote": result.quote,
            "missing": result.missing, "feedback": feedback,
            "citation_failures": (rag_rules.verify_citation(result.chunk_id or "", result.quote or "", evidence_text)
                                  if result.sentence else []),
            "tokens": [result.token_usage.prompt_tokens, result.token_usage.completion_tokens]})
        return result

    def circuit_state(self) -> Any:
        return self.inner.circuit_state()

    def model_name(self) -> str:
        return self.inner.model_name()


def _load_cases(path: Path, wanted: list[str]) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]
    by_id = {row["id"]: row for row in rows}
    return [by_id[case_id] for case_id in wanted]


def _course(repo: Any, course_id: str, last_checked: date) -> tuple[CourseCandidate, bool]:
    """DB 코스 재료(없으면 가상 재료, 두 번째 값 False)."""
    found = repo.load_course_material(course_id) if repo is not None else None
    if found is not None:
        return found, True
    return CourseCandidate(course_id=course_id, last_checked_date=last_checked, **_FALLBACK_COURSE), False


def _course_dict(course: CourseCandidate) -> dict[str, Any]:
    raw = asdict(course)
    raw["last_checked_date"] = course.last_checked_date.isoformat() if course.last_checked_date else None
    return raw


def _course_from_dict(raw: dict[str, Any]) -> CourseCandidate:
    values = dict(raw)
    checked = values.get("last_checked_date")
    values["last_checked_date"] = date.fromisoformat(checked) if checked else None
    return CourseCandidate(**values)


def generate(args: argparse.Namespace) -> int:
    """평가셋 문항마다 실제 흐름으로 문장 작업 1회를 돌려 기록함."""
    from app.application.services.reason_sentence_service import ReasonSentenceService
    from app.bootstrap import _core, _language_model, _rag_parts, _retriever
    from tests.fakes import FakeConfig, FakeOutbox, FakeQueue, FakeSentenceRepo, FakeUow, FakeUsage, FixedClock

    core = _core()
    settings = core.settings
    store, embeddings = _rag_parts(settings, core.client_factory)
    retriever = _RecordingRetriever(_retriever(settings, store, embeddings))
    llm = _BudgetedLlm(_language_model(settings), args.max_llm_calls)
    overrides: dict[str, object] = {"llm__max_llm_calls_per_key": args.max_calls_per_key}
    if args.prompt_version:
        overrides["llm__prompt_version"] = args.prompt_version
    config = FakeConfig(**overrides)
    clock = FixedClock()
    cases = _load_cases(Path(args.eval_set), [item.strip() for item in args.cases.split(",") if item.strip()])
    out_lines = []
    for case in cases:
        repo = FakeSentenceRepo()
        course, from_db = _course(core.sentence_repo, case["course_id"], clock.now().date())
        repo.courses[course.course_id] = course
        service = ReasonSentenceService(repo, retriever, llm, FakeUsage(), config, FakeOutbox(), FakeQueue(),
                                        FakeUow(), clock, embeddings.config_key())
        key = SentenceKey(course_id=case["course_id"], weather_band=WeatherBand(case["weather_band"]),
                          stage=int(case["stage"]), season=Season(case["season"]))
        before = len(llm.attempts)
        service.generate(RecomputeJob(job_type=RecomputeJobType.SENTENCE_GENERATE, sentence_key=key))
        saved = repo.rows.get(key)
        record = {
            "label": args.label, "case_id": case["id"], "case_type": case["type"], "course_id": case["course_id"],
            "season": case["season"], "weather_band": case["weather_band"], "stage": case["stage"],
            "course": _course_dict(course), "course_from_db": from_db,
            "evidence": [{"chunk_id": chunk.chunk_id, "scope_key": chunk.metadata.get("scope_key"),
                          "doc_type": chunk.metadata.get("doc_type")} for chunk in retriever.last],
            "attempts": llm.attempts[before:],
            "final": {"sentence_type": saved.sentence_type.value if saved else None,
                      "template_reason": saved.template_reason.value if saved and saved.template_reason else None,
                      "sentence": saved.sentence if saved else None,
                      "evidence_chunk_id": saved.evidence_chunk_id if saved else None},
            "prompt_version": config.values["llm.prompt_version"],
        }
        out_lines.append(json.dumps(record, ensure_ascii=False))
        print(f"{case['id']}: {record['final']['sentence_type']} {record['final']['template_reason'] or ''} "
              f"{record['final']['sentence'] or ''} (호출 누계 {llm.calls})")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"Groq 호출 {llm.calls}회, 토큰 {llm.prompt_tokens} / {llm.completion_tokens}")
    return 0


def _scope_of(record: dict[str, Any], chunk_id: str | None) -> str | None:
    for item in record["evidence"]:
        if item["chunk_id"] == chunk_id:
            return str(item["scope_key"])
    return None


def score_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """기록 묶음 1개(같은 label)의 지표."""
    generated = cited = course_cited = raw_fact_bad = published = published_fact_bad = 0
    oos_total = oos_no_evidence = calls = budget_skips = 0
    top1_course = with_course_evidence = 0
    in_scope = 0
    for record in records:
        attempts = [item for item in record["attempts"] if "sentence" in item or "error" in item]
        calls += len(attempts)
        budget_skips += sum(1 for item in record["attempts"] if item.get("budget_exhausted"))
        course = _course_from_dict(record["course"])
        evidence = record["evidence"]
        if record["case_type"] != "out_of_scope":
            in_scope += 1
            if evidence and evidence[0]["scope_key"] != rag_rules.COMMON_SCOPE:
                top1_course += 1
            if any(item["scope_key"] != rag_rules.COMMON_SCOPE for item in evidence):
                with_course_evidence += 1
        else:
            oos_total += 1
            if record["final"]["template_reason"] == "NO_EVIDENCE":
                oos_no_evidence += 1
        with_sentence = [item for item in attempts if item.get("sentence")]
        if with_sentence:
            generated += 1
            passed = [item for item in with_sentence if not item["citation_failures"]]
            if passed:
                cited += 1
                last = passed[-1]
                if _scope_of(record, last["chunk_id"]) not in (None, rag_rules.COMMON_SCOPE):
                    course_cited += 1
                if sentence_rules.check_facts(last["sentence"], course):
                    raw_fact_bad += 1
        final = record["final"]
        if final["sentence_type"] == SentenceType.AI.value:
            published += 1
            if sentence_rules.check_facts(final["sentence"] or "", course):
                published_fact_bad += 1

    def ratio(part: int, whole: int) -> str:
        return f"{part / whole:.2f} ({part}/{whole})" if whole else "- (0/0)"

    return {
        "cases": len(records), "groq_calls": calls, "budget_skips": budget_skips,
        "top1_course_evidence": ratio(top1_course, in_scope),
        "course_evidence_present": ratio(with_course_evidence, in_scope),
        "citation_pass": ratio(cited, generated), "course_citation": ratio(course_cited, cited),
        "raw_fact_violation": ratio(raw_fact_bad, cited), "published_ai": published,
        "published_fact_violation": published_fact_bad, "out_of_scope_no_evidence": ratio(oos_no_evidence, oos_total),
    }


def score(args: argparse.Namespace) -> int:
    """기록 파일들의 지표를 label별로 표로 출력함."""
    columns = ["label", "cases", "groq_calls", "budget_skips", "top1_course_evidence", "course_evidence_present",
               "citation_pass", "course_citation", "raw_fact_violation", "published_ai", "published_fact_violation",
               "out_of_scope_no_evidence"]
    print("| " + " | ".join(columns) + " |")
    print("|" + "|".join("---" for _ in columns) + "|")
    for path in args.files:
        records = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
        metrics = score_records(records)
        metrics["label"] = records[0]["label"] if records else Path(path).stem
        print("| " + " | ".join(str(metrics[column]) for column in columns) + " |")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="이유 문장 품질 측정")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--label", required=True)
    gen.add_argument("--eval-set", default="../test-data/rag/eval-set.jsonl")
    gen.add_argument("--cases", required=True, help="쉼표 구분 문항 번호")
    gen.add_argument("--max-llm-calls", type=int, required=True, help="이번 실행 전체 Groq 호출 상한")
    gen.add_argument("--max-calls-per-key", type=int, default=2, help="조합 키당 호출 상한(설정 표 덮어쓰기)")
    gen.add_argument("--prompt-version", default=None)
    gen.add_argument("--out", required=True)
    sc = sub.add_parser("score")
    sc.add_argument("files", nargs="+")
    args = parser.parse_args(argv)
    return generate(args) if args.command == "generate" else score(args)


if __name__ == "__main__":
    sys.exit(main())
