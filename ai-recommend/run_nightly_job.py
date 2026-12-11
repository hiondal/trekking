"""밤 작업(문장 재시도 적재 · 보관 기간 정리) 1회 실행 스크립트. 예약 실행기(크론)가 매일 밤 부름."""
import json
import logging

from app.bootstrap import create_nightly_job

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    summary, exit_code = create_nightly_job().run()
    print(json.dumps(summary, ensure_ascii=False))
    raise SystemExit(exit_code)
