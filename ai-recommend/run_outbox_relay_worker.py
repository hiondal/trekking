"""아웃박스 중계 작업자 실행 스크립트."""
import logging

from app.bootstrap import create_outbox_relay_worker

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    create_outbox_relay_worker().run_forever()
