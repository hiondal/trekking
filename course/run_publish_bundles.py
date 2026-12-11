"""길 정보 묶음 발행 도구(일회성 CLI): python run_publish_bundles.py {코스ID} [{코스ID} ...]

테스트 데이터 적재(`test-data/load.py`)가 시험용 대표 코스의 묶음을 만들 때 부름. 발행은 운영과 같은 BundleService 경로임.
"""
import sys

from app.bootstrap import create_service
from app.presentation.workers import publish_bundles

if __name__ == "__main__":
    ids = sys.argv[1:]
    if not ids:
        sys.exit("사용법: run_publish_bundles.py {코스ID} [{코스ID} ...]")
    for course_id, version in publish_bundles(create_service(), ids).items():
        print(f"{course_id} -> {'없는 코스' if version is None else f'v{version}'}")
