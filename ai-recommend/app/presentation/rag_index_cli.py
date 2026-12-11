"""RAG 색인 배치 진입점. API 서버와 분리해 실행함: python -m app.presentation.rag_index_cli [--full] [--dry-run]

종료 코드 0 = 게시 또는 변경 없음(no-op, "published": null), 1 = 색인 실패(포인터는 이전 세대 유지).
"""
import argparse
import json
import logging
import sys
from collections.abc import Callable
from typing import Any

from app.application.models import AiRecommendError, IndexSummary


def summary_to_dict(summary: IndexSummary, dry_run: bool) -> dict[str, Any]:
    """JSON 요약(문서 이름 · 건수만, 본문 없음)."""
    return {"dry_run": dry_run, "published": summary.published_generation, "changed": summary.changed,
            "removed": summary.removed, "license_skipped": summary.license_skipped,
            "chunk_count": summary.chunk_count, "embedded_count": summary.embedded_count,
            "changed_course_ids": summary.changed_course_ids, "common_changed": summary.common_changed,
            "enqueued_jobs": summary.enqueued_jobs}


def main(argv: list[str] | None = None, service_factory: Callable[[], Any] | None = None) -> int:
    """인자를 읽어 색인을 실행하고 JSON 요약을 표준 출력에 씀."""
    parser = argparse.ArgumentParser(description="RAG 색인 생성 · 게시")
    parser.add_argument("--full", action="store_true", help="모든 문서를 다시 처리(같은 text_hash 벡터는 재사용)")
    parser.add_argument("--dry-run", action="store_true", help="변경 판정만 출력하고 게시하지 않음")
    args = parser.parse_args(argv)
    if service_factory is None:
        from app.bootstrap import create_rag_index_service

        service_factory = create_rag_index_service
    try:
        summary = service_factory().run(full=args.full, dry_run=args.dry_run)
    except AiRecommendError as error:
        print(json.dumps({"error": error.code, "message": error.message}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(summary_to_dict(summary, args.dry_run), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    raise SystemExit(main())
