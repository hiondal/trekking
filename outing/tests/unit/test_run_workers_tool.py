"""tools/backing/run_workers.py: 종료는 프로세스가 실제로 사라질 때까지 기다림(중복 기동 방지)."""

import importlib.util
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[3] / "tools" / "backing" / "run_workers.py"


@pytest.fixture()
def tool(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("run_workers_under_test", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    (tmp_path / "svc").mkdir()
    return module


def _spawn(tmp_path, name, body):
    script = tmp_path / "svc" / name
    script.write_text(textwrap.dedent(body))
    proc = subprocess.Popen([sys.executable, str(script)])
    time.sleep(0.8)  # 신호 처리기 등록 대기
    return proc


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return (
        subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()[:1] != "Z"
    )


def test_stop_waits_for_slow_graceful_exit(tool, tmp_path):
    proc = _spawn(
        tmp_path,
        "run_worker_bundle.py",
        """
        import signal, time
        stop = []
        signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
        while not stop: time.sleep(0.1)
        time.sleep(2)  # 대기열 긴 대기처럼 늦게 끝남
    """,
    )
    tool.stop_workers("svc", timeout=15)
    assert not _alive(proc.pid)
    proc.wait()


def test_stop_kills_process_ignoring_sigterm_and_spares_api(tool, tmp_path):
    stubborn = _spawn(
        tmp_path,
        "run_event_consumer.py",
        """
        import signal, time
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        time.sleep(60)
    """,
    )
    api = _spawn(tmp_path, "run_api.py", "import time\ntime.sleep(60)\n")
    try:
        tool.stop_workers("svc", timeout=2)
        assert not _alive(stubborn.pid)
        assert _alive(api.pid)
    finally:
        api.kill()
        stubborn.kill()
        api.wait()
        stubborn.wait()


def test_worker_scripts_prefers_bundle_else_long_running_workers(tool, tmp_path):
    svc = tmp_path / "svc"
    for name in ("run_api.py", "run_event_consumer.py", "run_outbox_relay_worker.py", "run_nightly_job.py"):
        (svc / name).write_text("")
    names = [script.name for script, _ in tool.worker_scripts("svc")]
    assert names == ["run_event_consumer.py", "run_outbox_relay_worker.py"]  # API · 한 번 도는 작업 제외
    (svc / "run_worker_bundle.py").write_text("")
    assert [(s.name, log) for s, log in tool.worker_scripts("svc")] == [("run_worker_bundle.py", "svc-workers.log")]
