"""재계산 대기열(부부 순위 · 이유 문장) 작업자 실행 스크립트."""
import logging

from app.bootstrap import create_recompute_worker

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    create_recompute_worker().run_forever()
