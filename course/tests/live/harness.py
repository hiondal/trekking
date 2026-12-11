"""BE ↔ AI 사건 연동 실서비스 시험 도우미.

실제로 떠 있는 4개 서비스 API(8081 ~ 8084)와 작업자 9개(사건 소비 · 아웃박스 중계 · 재계산), MariaDB, moto를 씀.
시험 데이터는 test-data 시드(docs/develop/test-data.md)이며, 끝난 뒤 `python3 test-data/load.py`로 되돌림.
증거는 `evidence()`가 `[증거]` 줄로 출력함(pytest -s).
"""

from __future__ import annotations

import os
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parents[3]
PORTS = {"member": 8081, "course": 8082, "outing": 8083, "ai": 8084}
DB_USERS = {"member_db": "member_app", "course_db": "course_app", "outing_db": "outing_app",
            "ai_recommend_db": "ai_recommend_app"}
PIN = "135790"  # 시드 공통 핀(docs/develop/test-data.md 1.1, 로컬 가상 값)
WAIT_SECONDS = 90  # 사건 한 바퀴(중계 주기 + 대기열 긴 폴링 + 재계산)를 기다리는 최대 시간
_engines: dict[str, Engine] = {}


def load_run_env(service: str) -> None:
    """{service}/.run/{service}.run.xml의 환경변수를 비어 있는 것에 한해 채움(비밀 값은 .env가 담당)."""
    tree = ET.parse(ROOT / service / ".run" / f"{service}.run.xml")
    for node in tree.getroot().iter("env"):
        os.environ.setdefault(node.get("name", ""), node.get("value", "").replace("$PROJECT_DIR$", str(ROOT)))


def evidence(scenario: str, **facts: Any) -> None:
    """시나리오 증거 한 줄(DB · 대기열 · API 응답 값)을 출력함."""
    print("[증거] " + scenario + " | " + " ; ".join(f"{k}={v}" for k, v in facts.items()))


def wait_until(check: Callable[[], Any], what: str, timeout: float = WAIT_SECONDS, interval: float = 1.0) -> Any:
    """check가 참(비어 있지 않은 값)을 돌려줄 때까지 기다리고 그 값을 돌려줌. 시간 초과면 AssertionError."""
    deadline = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() > deadline:
            raise AssertionError(f"시간 초과: {what}")
        time.sleep(interval)


def engine(db_name: str) -> Engine:
    """서비스 런타임 계정(`{서비스}_app`, 공통 DB_PASSWORD)으로 DB 연결을 만듦."""
    if db_name not in _engines:
        from app.infrastructure.database import create_db_engine
        from app.infrastructure.settings import load_settings

        s = load_settings()
        _engines[db_name] = create_db_engine(
            s.db_host, s.db_port, db_name, DB_USERS[db_name], s.db_password.get_secret_value(), 1
        )
    return _engines[db_name]


def sql(db_name: str, statement: str, **params: Any) -> list[Any]:
    """읽기용 SQL을 실행해 모든 행을 돌려줌."""
    with engine(db_name).connect() as conn:
        return list(conn.execute(text(statement), params).all())


def db_now() -> Any:
    """DB 서버의 현재 시각(UTC, 시험 시작 기준점)."""
    return sql("course_db", "SELECT NOW(6)")[0][0]


def call(service: str, method: str, path: str, token: str | None = None, **kwargs: Any) -> httpx.Response:
    """서비스 API 호출(토큰이 있으면 Bearer 머리)."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.request(method, f"http://127.0.0.1:{PORTS[service]}{path}", headers=headers, timeout=20, **kwargs)


def parent_token(device_no: int) -> str:
    """시드 부모님 기기 번호(1 ~ 20)의 핀 로그인 접근 토큰."""
    device = f"90000000-0000-4000-8000-0000000000{device_no:02d}"
    response = call("member", "POST", "/auth/pin-login", json={"device_id": device, "pin": PIN})
    assert response.status_code == 200, response.text
    return str(response.json()["access_token"])


def operator_token(operator_id: str) -> str:
    """시드 운영자(member/seed/README.md 표의 가상 출입 번호)로 로컬 로그인한 토큰."""
    readme = (ROOT / "member" / "seed" / "README.md").read_text(encoding="utf-8")
    found = re.search(rf"\|\s*{re.escape(operator_id)}\s*\|[^|]*\|\s*(\S+)\s*\|", readme)
    assert found, f"{operator_id} 출입 번호를 README에서 찾지 못함"
    response = call("member", "POST", "/admin/auth/local-login",
                    json={"operator_id": operator_id, "access_code": found.group(1)})
    assert response.status_code == 200, response.text
    return str(response.json()["access_token"])


def recommendations(token: str) -> dict[str, Any]:
    """메인 추천 카드 응답(코스 서비스 GET /courses/recommendations)."""
    response = call("course", "GET", "/courses/recommendations", token)
    assert response.status_code == 200, response.text
    return dict(response.json())


def pseudonym(couple_no: int) -> str:
    """시드 부부 번호의 가명 번호."""
    return f"ps_c{couple_no:023d}"


def dump_rows(db_name: str, table: str, where: str, **params: Any) -> list[dict[str, Any]]:
    """조건에 맞는 행을 사전 목록으로 떠 둠(시험이 바꾼 행을 되돌릴 때 씀)."""
    with engine(db_name).connect() as conn:
        return [dict(r) for r in conn.execute(text(f"SELECT * FROM {table} WHERE {where}"), params).mappings()]


def restore_rows(db_name: str, table: str, rows: list[dict[str, Any]]) -> None:
    """dump_rows로 떠 둔 행을 다시 넣음."""
    with engine(db_name).begin() as conn:
        for row in rows:
            columns = ", ".join(row)
            values = ", ".join(f":{c}" for c in row)
            conn.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({values})"), row)


class FakeKma:
    """기상청(공공데이터포털) 대역 HTTP 서버. 실제 키가 미승인이라 날씨 갱신 경로를 이 서버로 시험함.

    격자(nx, ny)별 날씨 값을 정해 두고, 등록되지 않은 격자는 503을 돌려줌(그 지역은 마지막 저장값 유지 확인용).
    """

    def __init__(self, grids: dict[tuple[int, int], dict[str, float]]):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from urllib.parse import parse_qs, urlparse

        outer = self
        self.grids, self.requests = grids, 0

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 (http.server 규약 이름)
                outer.requests += 1
                query = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
                items: list[dict[str, str]] = []
                if "getVilageFcst" in self.path:
                    grid = (int(query.get("nx", 0)), int(query.get("ny", 0)))
                    if grid not in outer.grids:
                        self.send_response(503)
                        self.end_headers()
                        return
                    from datetime import datetime, timedelta, timezone

                    kst = datetime.now(timezone(timedelta(hours=9)))
                    values = outer.grids[grid]
                    days = [(kst + timedelta(days=d)).strftime("%Y%m%d") for d in range(-1, 8)]  # 시계를 앞당겨도 맞게
                    items = [{"category": c, "fcstDate": day, "fcstValue": str(v)} for day in days
                             for c, v in values.items()]
                body = {"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL_SERVICE"},
                                     "body": {"items": {"item": items} if items else ""}}}
                payload = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args: object) -> None:  # 시험 출력 조용히
                return

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> FakeKma:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()


class OffsetClock:
    """실제 시각에서 일정 시간 뒤를 돌려주는 시계. 날씨 기준 시각이 AI에 저장된 값보다 새 것이 되게 함."""

    def __init__(self, ahead_hours: float):
        from datetime import timedelta

        self._ahead = timedelta(hours=ahead_hours)

    def now(self) -> Any:
        from datetime import UTC, datetime

        return datetime.now(UTC) + self._ahead


def refresh_weather_via(kma_url: str, ahead_hours: float) -> Any:
    """운영 구성과 같은 부품으로 날씨 정기 갱신(refresh_all)을 한 번 실행함(바깥 기상청 주소만 대역으로 교체).

    반환값: 갱신 요약. 구간이 바뀐 지역은 코스 DB 아웃박스에 E-4가 쌓이고, 떠 있는 코스 중계 작업자가 발행함.
    """
    import httpx as _httpx

    from app.application.services.weather_service import WeatherService
    from app.infrastructure.config_store_reader import ConfigStoreReader
    from app.infrastructure.database import MariaDbUnitOfWork
    from app.infrastructure.kma_weather_client import KmaWeatherClient
    from app.infrastructure.mariadb_outbox import MariaDbOutbox
    from app.infrastructure.mariadb_weather_cache import MariaDbWeatherCache
    from app.infrastructure.public_data_client import PublicDataClient
    from app.infrastructure.resilience import CircuitBreaker
    from app.infrastructure.settings import load_settings
    from app.infrastructure.system_clock import SystemClock

    s = load_settings()
    eng = engine("course_db")
    uow = MariaDbUnitOfWork(eng)
    clock = OffsetClock(ahead_hours)
    client = PublicDataClient("live-test-key", CircuitBreaker("기상청 대역", 50, 5), _httpx.Client())
    api = KmaWeatherClient(client, kma_url, s.kma_warning_station_id, clock)
    service = WeatherService(MariaDbWeatherCache(uow), api, MariaDbOutbox(uow), uow, SystemClock(),
                             ConfigStoreReader(eng, 0))
    return service.refresh_all()


def restart_ai_recompute_worker(extra_env: dict[str, str] | None = None) -> Any:
    """AI 재계산 작업자만 다시 띄움(실행 중인 것을 끝내고 run.xml 환경 + 추가 환경으로 시작). 반환값: 새 프로세스.

    장애 주입(예: GROQ_BASE_URL을 닿지 않는 주소로)이나 원래 설정 복구에 씀. AI API 서버(8084)는 건드리지 않음.
    """
    import subprocess

    script = ROOT / "ai-recommend" / "run_recompute_worker.py"
    subprocess.run(["pkill", "-f", str(script)], check=False)
    time.sleep(2)
    env = dict(os.environ)
    tree = ET.parse(ROOT / "ai-recommend" / ".run" / "ai-recommend.run.xml")
    for node in tree.getroot().iter("env"):
        env[node.get("name", "")] = node.get("value", "").replace("$PROJECT_DIR$", str(ROOT))
    env.update(extra_env or {})
    env["PYTHONUNBUFFERED"] = "1"
    log = open(ROOT / "logs" / "ai-recommend-run_recompute_worker.py.log", "a")  # noqa: SIM115 (작업자가 쓰는 동안 열어 둠)
    process = subprocess.Popen(
        [str(ROOT / "ai-recommend" / ".venv" / "bin" / "python"), str(script)],
        cwd=ROOT / "ai-recommend", env=env, stdout=log, stderr=log, start_new_session=True,
    )
    time.sleep(3)
    assert process.poll() is None, "AI 재계산 작업자가 바로 끝남"
    return process
