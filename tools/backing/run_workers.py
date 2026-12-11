#!/usr/bin/env python3
"""서비스 작업자 묶음 기동(로컬 개발용): 서비스의 `.run/{서비스}.run.xml` 환경값으로 `run_worker_bundle.py`를 띄움.

사용: python3 tools/backing/run_workers.py outing [--stop]
- 묶음 실행기(`run_worker_bundle.py`)가 없는 서비스(member · ai-recommend)는 상시 작업자
  (`run_*_consumer.py` · `run_*_worker.py`)를 하나씩 띄움(로그: logs/{서비스}-{스크립트}.log)
- 같은 서비스의 낱개 작업자(`run_*consumer.py` · `run_*worker.py` · `run_schedule_worker.py`)와 이전 묶음을 먼저 종료함
- 낱개로 띄우면 안쪽 사건 분배(`run_inner_event_consumer`) · 예약 작업(`run_schedule_worker`)이 빠지기 쉬워 묶음으로 띄움
  (안쪽 사건 분배가 없으면 걷기를 마쳐도 기록 행이 안 생겨 후기 · 사진 · 추억 API가 404가 됨)
- 로그: logs/{서비스}-workers.log
"""
import os
import re
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_env(service: str) -> dict:
    """run.xml의 <env>를 읽고 $PROJECT_DIR$를 저장소 루트로 치환."""
    root = ET.parse(ROOT / service / ".run" / f"{service}.run.xml").getroot()
    env = {e.get("name"): e.get("value", "").replace("$PROJECT_DIR$", str(ROOT)) for e in root.iter("env")}
    return {k: v for k, v in env.items() if k}


def find_worker_pids(service: str) -> list[int]:
    """이 서비스의 작업자 프로세스(API 제외) 번호."""
    pattern = rf"{re.escape(str(ROOT / service))}/run_[a-z_]+\.py"   # pgrep은 ERE라 'api 제외'는 아래에서 거름
    lines = subprocess.run(["pgrep", "-fl", pattern], capture_output=True, text=True).stdout.splitlines()
    return [int(line.split()[0]) for line in lines if not line.endswith("/run_api.py")]


def stop_workers(service: str, timeout: float = 30.0) -> None:
    """이 서비스의 작업자 프로세스(API 제외)를 종료하고 실제로 사라질 때까지 기다림.

    SIGTERM 뒤 정상 종료를 기다림(대기열 긴 대기 때문에 10초 이상 걸릴 수 있음). 시간이 지나도 남으면 SIGKILL.
    기다리지 않고 바로 새로 띄우면 이전 묶음이 남아 중복 기동됨.
    """
    pids = find_worker_pids(service)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and any(pid in find_worker_pids(service) for pid in pids):
        time.sleep(0.5)
    for pid in find_worker_pids(service):
        if pid in pids:
            os.kill(pid, signal.SIGKILL)
    time.sleep(0.5)


def worker_scripts(service: str) -> list[tuple[Path, str]]:
    """띄울 (스크립트, 로그 파일 이름). 묶음이 있으면 묶음 하나, 없으면 상시 작업자 낱개(한 번 도는 작업 제외)."""
    base = ROOT / service
    bundle = base / "run_worker_bundle.py"
    if bundle.exists():
        return [(bundle, f"{service}-workers.log")]
    scripts = sorted(set(base.glob("run_*_consumer.py")) | set(base.glob("run_*_worker.py")))
    return [(script, f"{service}-{script.name}.log") for script in scripts]


def main() -> None:
    service = sys.argv[1]
    stop_workers(service)
    if "--stop" in sys.argv:
        return
    python = ROOT / service / ".venv" / "bin" / "python"
    env = {**os.environ, **load_env(service)}
    for script, log_name in worker_scripts(service):
        log = open(ROOT / "logs" / log_name, "ab")
        subprocess.Popen(
            [str(python), str(script)], cwd=ROOT / service, env=env, stdout=log, stderr=log, start_new_session=True
        )
        print(f"{service} 작업자 기동: {script.name} (로그 logs/{log_name})")


if __name__ == "__main__":
    main()
