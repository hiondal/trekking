"""RAG 평가 비교 진입점(A10): python -m app.presentation.rag_eval_cli --eval-set test-data/rag/eval-set.jsonl
[--modes vector,hybrid] [--out test-data/rag/eval-result.md]

같은 평가셋을 모드별 검색기로 돌려 recall@K · 범위 밖 처리 · 범위 누수 · 평균 검색 시간을 표로 기록함.
"""
import argparse
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.application.models import AiRecommendError
from app.application.services.rag_eval_service import EvalCase, EvalResult

# 합격선(출발값, ai-service-design.md 6.3)
PASS_RECALL = 0.8
PASS_OUT_OF_SCOPE = 1.0
PASS_SCOPE_LEAK = 0


def load_cases(path: Path) -> list[EvalCase]:
    """eval-set.jsonl을 읽음(빈 줄 · '#' 줄 무시)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [EvalCase.from_dict(json.loads(line)) for line in lines if line.strip() and not line.startswith("#")]


def render_markdown(results: list[EvalResult], eval_set: str, generation: str | None) -> str:
    """비교 결과 기록 틀(명사체 · 표)."""
    rows = []
    for result in results:
        passed = (result.recall_at_k >= PASS_RECALL and result.out_of_scope_ratio >= PASS_OUT_OF_SCOPE
                  and result.scope_leak_count <= PASS_SCOPE_LEAK)
        rows.append(f"| {result.mode} | {result.case_count} | {result.recall_at_k:.4f} | "
                    f"{result.out_of_scope_ratio:.4f} | {result.scope_leak_count} | {result.avg_search_ms:.2f} | "
                    f"{'통과' if passed else '미달'} | {', '.join(result.misses) or '-'} |")
    return "\n".join([
        "# RAG 검색 평가 비교 기록(vector · hybrid)",
        "",
        f"- 실행 시각(UTC): {datetime.now(UTC).isoformat(timespec='seconds')}  ",
        f"- 평가셋: `{eval_set}`  ",
        f"- 색인 세대: `{generation or '-'}`  ",
        f"- 합격선: recall@5 {PASS_RECALL} 이상 · 범위 밖 처리 {PASS_OUT_OF_SCOPE} · 범위 누수 {PASS_SCOPE_LEAK}건  ",
        "- 범위 밖 처리는 검색 단계 판정(코스 고유 근거 0건). 최종 문장 틀(NO_EVIDENCE) 비율은 문장 작업 결과로 기록",
        "",
        "| 모드 | 문항 | recall@5 | 범위 밖 처리 | 범위 누수 | 평균 검색(ms) | 판정 | 놓친 문항 |",
        "|------|-----:|---------:|-------------:|----------:|--------------:|------|-----------|",
        *rows,
        "",
    ])


def main(argv: list[str] | None = None, service_factory: Callable[[str], Any] | None = None) -> int:
    """모드별로 평가하고 결과 표를 파일 · 표준 출력에 씀. 종료 코드: 0 실행 완료, 1 실행 실패."""
    parser = argparse.ArgumentParser(description="RAG 검색 평가 비교")
    parser.add_argument("--eval-set", required=True, help="eval-set.jsonl 경로")
    parser.add_argument("--modes", default="vector,hybrid", help="쉼표 구분 모드 목록")
    parser.add_argument("--out", default=None, help="결과 Markdown 경로(생략 시 표준 출력만)")
    args = parser.parse_args(argv)
    if service_factory is None:
        from app.bootstrap import create_rag_eval_service

        service_factory = create_rag_eval_service
    try:
        cases = load_cases(Path(args.eval_set))
        services = [service_factory(mode.strip()) for mode in args.modes.split(",") if mode.strip()]
        results = [service.evaluate(cases) for service in services]
    except (AiRecommendError, KeyError, TypeError, ValueError, OSError) as error:
        print(f"평가 실패: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    generation = services[0].retriever.active_generation() if services else None
    report = render_markdown(results, args.eval_set, generation)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
