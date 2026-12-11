"""RAG 색인 배치 실행 스크립트(python -m app.presentation.rag_index_cli와 같음, 서버 기동 때 부르지 않음)."""
import logging
import sys

from app.presentation.rag_index_cli import main

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    raise SystemExit(main(sys.argv[1:]))
