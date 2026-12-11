"""구독 대기열(E-1 ~ E-6) 작업자 실행 스크립트."""
import logging

from app.bootstrap import create_event_consumer

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    create_event_consumer().run_forever()
