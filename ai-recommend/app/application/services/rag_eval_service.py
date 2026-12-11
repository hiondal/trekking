"""RAG 평가 흐름(A10): 평가셋 조합마다 검색해 recall@K · 범위 밖 처리 · 범위 누수 · 처리 시간을 모음.

vector · hybrid 비교는 같은 평가셋을 검색기 두 개로 돌려 결과를 나란히 기록함(ai-service-design.md 6.3).
LLM은 부르지 않음(인용 통과율 · RAGAS는 문장 작업 결과로 따로 기록).
"""
import time
from dataclasses import dataclass, field

from app.application.ports import RetrieverPort
from app.domain import rag_rules
from app.domain.entities import RagQuery
from app.domain.enums import Season, WeatherBand

CASE_TYPES = ("simple", "compound", "out_of_scope", "scope_trap")


@dataclass(frozen=True)
class EvalCase:
    """평가셋 한 문항(eval-set.jsonl 한 줄). gold_chunk_ids가 비면 '근거 없음'이 정답."""

    case_id: str
    case_type: str
    course_id: str
    season: Season
    weather_band: WeatherBand
    emphasis: list[str]
    gold_chunk_ids: list[str]

    @staticmethod
    def from_dict(raw: dict[str, object]) -> EvalCase:
        """JSON 한 줄을 문항으로 바꿈. 예외: 칸 누락 · 모르는 유형이면 KeyError · ValueError, 목록 칸 형식 오류면 TypeError."""
        case_type = str(raw["type"])
        if case_type not in CASE_TYPES:
            raise ValueError(f"모르는 문항 유형: {case_type}")
        emphasis = raw.get("emphasis") or []
        gold = raw.get("gold_chunk_ids") or []
        if not isinstance(emphasis, list) or not isinstance(gold, list):
            raise TypeError("emphasis · gold_chunk_ids는 목록이어야 함")
        return EvalCase(case_id=str(raw["id"]), case_type=case_type, course_id=str(raw["course_id"]),
                        season=Season(str(raw["season"])), weather_band=WeatherBand(str(raw["weather_band"])),
                        emphasis=[str(word) for word in emphasis], gold_chunk_ids=[str(cid) for cid in gold])


@dataclass
class EvalResult:
    """모드 1개의 평가 결과."""

    mode: str
    case_count: int = 0
    recall_at_k: float = 0.0
    out_of_scope_ratio: float = 1.0
    scope_leak_count: int = 0
    avg_search_ms: float = 0.0
    misses: list[str] = field(default_factory=list)


class RagEvalService:
    """검색기 하나로 평가셋 전체를 돌림. 범위 누수 = 그 코스 범위 키 밖 청크가 근거에 든 건수."""

    def __init__(self, retriever: RetrieverPort, mode: str, scope_keys_of: dict[str, list[str]]) -> None:
        self.retriever = retriever
        self.mode = mode
        self.scope_keys_of = scope_keys_of

    def evaluate(self, cases: list[EvalCase]) -> EvalResult:
        """recall@K(정답 있는 문항) · 범위 밖 처리 비율(코스 고유 근거 0건) · 범위 누수 · 평균 검색 시간을 계산함."""
        result = EvalResult(mode=self.mode, case_count=len(cases))
        recalls: list[float] = []
        out_scope_ok: list[bool] = []
        elapsed: list[float] = []
        for case in cases:
            query = RagQuery(course_id=case.course_id,
                             text=rag_rules.query_text(case.season, case.weather_band, case.emphasis))
            started = time.perf_counter()
            hits = self.retriever.retrieve(query)
            elapsed.append((time.perf_counter() - started) * 1000)
            allowed = self.scope_keys_of.get(case.course_id) or rag_rules.scope_keys_for_course(case.course_id, [])
            result.scope_leak_count += sum(1 for hit in hits if hit.metadata.get("scope_key") not in allowed)
            found = {hit.chunk_id for hit in hits}
            if case.case_type == "out_of_scope":
                # 검색 단계 판정: 코스 고유 근거 0건(공통 안전 안내만 남음). 최종 NO_EVIDENCE는 LLM 단계에서 기록
                own = [hit for hit in hits if hit.metadata.get("scope_key") != rag_rules.COMMON_SCOPE]
                out_scope_ok.append(not own)
                if own:
                    result.misses.append(case.case_id)
            elif case.gold_chunk_ids:
                recall = len(found & set(case.gold_chunk_ids)) / len(case.gold_chunk_ids)
                recalls.append(recall)
                if recall < 1.0:
                    result.misses.append(case.case_id)
        result.recall_at_k = round(sum(recalls) / len(recalls), 4) if recalls else 0.0
        result.out_of_scope_ratio = round(sum(out_scope_ok) / len(out_scope_ok), 4) if out_scope_ok else 1.0
        result.avg_search_ms = round(sum(elapsed) / len(elapsed), 2) if elapsed else 0.0
        return result
