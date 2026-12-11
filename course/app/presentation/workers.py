"""작업자 루프: 구독 사건 소비 · 아웃박스 전달 · 정기 작업.

반복 주기는 설정 표(worker_settings · scheduled_jobs)에서 읽음.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.application.models.common import DependencyUnavailableError, UnsupportedSchemaError
from app.domain.enums import OutboxChannel

logger = logging.getLogger(__name__)
SNS_NOTIFICATION = "Notification"  # SNS 봉투 종류(원본 전달이 꺼진 구독 대비)
RELAY_CHANNELS = (
    OutboxChannel.SERVICE_EVENT,
    OutboxChannel.INNER_EVENT,
)  # 아웃박스 전달 경로(DELIVERY_JOB은 코스 서비스 미사용)
JOB_NAMES = ("weather_refresh", "control_refresh", "daily_shelter_check", "retention_cleanup")


def _decode(body: str) -> dict[str, Any]:
    """대기열 본문을 사건 dict로 바꿈. SNS 봉투(Type=Notification)면 안쪽 Message를 꺼냄."""
    message = json.loads(body)
    if isinstance(message, dict) and message.get("Type") == SNS_NOTIFICATION and "Message" in message:
        message = json.loads(message["Message"])
    if not isinstance(message, dict):
        raise ValueError("사건 본문이 객체가 아님")
    return message


def consume_once(services: Any) -> int:
    """구독 대기열에서 한 번 받아 처리함. 반환값: 확인(ack)한 메시지 수.

    방법: 처리에 성공한 메시지만 ack함. 모르는 형식 판 · 필수 칸 누락 · 저장소 장애는 ack하지 않아 다시 받게 둠
    (대기열 설정의 최대 수신 횟수 뒤 DLQ로 이동).
    """
    settings = services.policy().value("worker_settings")
    acked = 0
    for receipt, body in services.queue.receive(
        int(settings["consumer_batch_size"]), int(settings["consumer_wait_seconds"])
    ):
        try:
            message = _decode(body)
            outcome = services.intake.handle_message(message)
        except (UnsupportedSchemaError, KeyError, ValueError, SQLAlchemyError) as exc:
            logger.warning("사건 처리 실패, 확인하지 않음: %s: %s | %s", type(exc).__name__, exc, body[:300])
            continue
        services.queue.ack(receipt)
        acked += 1
        logger.info("사건 처리: %s", outcome.value)
    return acked


def relay_once(services: Any) -> int:
    """아웃박스 경로별로 한 번씩 전달함. 반환값: 보낸 줄 수."""
    return sum(services.relay.run_once(channel).sent for channel in RELAY_CHANNELS)


class ScheduledJobs:
    """정기 작업 4종(날씨 갱신 · 통제 갱신 · 일일 쉼터 점검 · 보관 정리)을 주기가 된 것만 실행함."""

    def __init__(self, services: Any, clock: Any):
        self._services, self._clock = services, clock
        self._last_run: dict[str, datetime] = {}

    def run_due(self) -> list[str]:
        """주기가 지난(또는 처음인) 작업을 실행하고 실행한 작업 이름을 돌려줌. 한 작업 실패가 다른 작업을 막지 않음."""
        policy = self._services.policy()
        schedule = policy.value("scheduled_jobs")
        now = self._clock.now()
        ran: list[str] = []
        for name in JOB_NAMES:
            last = self._last_run.get(name)
            if last is not None and (now - last).total_seconds() < int(schedule[f"{name}_seconds"]):
                continue
            self._last_run[name] = now
            try:
                self._run(name, policy.local_today(now).isoformat())
            except (DependencyUnavailableError, SQLAlchemyError) as exc:
                logger.warning("정기 작업 실패(%s): %s", name, exc)
                continue
            ran.append(name)
        return ran

    def _run(self, name: str, today: str) -> None:
        if name == "weather_refresh":
            self._services.weather.refresh_all()
        elif name == "control_refresh":
            self._services.control.refresh_all()
        elif name == "daily_shelter_check":
            self._services.shelter_check.run_daily_check(f"daily-{today}")  # 같은 날 재실행은 멱등
        else:
            self._services.ops.cleanup()


def loop_forever(step: Callable[[], object], interval_seconds: Callable[[], float], stop: threading.Event) -> None:
    """step을 반복 실행함. 예외는 기록하고 다음 반복으로 넘어감(작업자 프로세스가 죽지 않게)."""
    while not stop.is_set():
        try:
            step()
        except Exception:
            logger.exception("작업자 반복 실패")
        stop.wait(interval_seconds())


def publish_bundles(services: Any, course_ids: list[str]) -> dict[str, int | None]:
    """지정한 코스의 길 정보 묶음 새 판을 발행함(테스트 데이터 적재 뒤 시험용 대표 코스 준비에 씀).

    반환값: 코스 번호별 새 판 번호(코스가 없으면 None). 한 코스가 실패하면 예외를 그대로 올림(적재 도구가 실패로 보고).
    """
    return {course_id: services.bundles.publish_course(course_id) for course_id in course_ids}
