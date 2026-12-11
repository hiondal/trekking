"""통합 시험 환경: 실제 MariaDB · moto에 붙고, 시계 · 바깥 서비스 · 푸시는 시험 구현으로 바꿈."""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.application.models import ApiConfig
from app.application.models.common import DependencyUnavailableError
from app.application.models.events import DepartureStatus, MemberNotificationProfile
from app.bootstrap import Assembly, Overrides, assemble
from app.domain.walk.entities import PushMessage
from app.infrastructure.settings import Settings
from app.presentation.api import create_app

BASE_TIME = datetime(2026, 12, 12, 1, 0, 0, tzinfo=UTC)


class MutableClock:
    """시험이 직접 움직이는 시계."""

    def __init__(self, start: datetime = BASE_TIME) -> None:
        self.current = start

    def now(self) -> datetime:
        """현재 시각."""
        return self.current

    def advance(self, **delta: float) -> datetime:
        """시계를 앞으로 돌림."""
        self.current += timedelta(**delta)
        return self.current


class FakeCourseClient:
    """코스 서비스(S-2) 대역. 결과 · 실패를 시험이 정함."""

    def __init__(self) -> None:
        self.allowed = True
        self.block_reason: str | None = None
        self.weather_warning = False
        self.fail = False
        self.calls = 0

    def check_departure(self, course_id: str, bundle_version: int) -> DepartureStatus:
        """출발 확인."""
        self.calls += 1
        if self.fail:
            raise DependencyUnavailableError("course down")
        return DepartureStatus(self.allowed, self.block_reason, bundle_version, self.weather_warning, "북한산 둘레길")


class FakeMemberClient:
    """회원 서비스(S-3) 대역."""

    def __init__(self) -> None:
        self.fail = False
        self.profiles: dict[str, MemberNotificationProfile] = {}

    def get_notification_profile(self, couple_id: str) -> MemberNotificationProfile:
        """알림 대상."""
        if self.fail:
            raise DependencyUnavailableError("member down")
        return self.profiles[couple_id]


class RecordingPush:
    """푸시 대역(보낸 것을 모아 두고, 실패를 시험이 정함)."""

    def __init__(self) -> None:
        self.sent: list[PushMessage] = []
        self.fail = False

    def send(self, message: PushMessage) -> None:
        """보냄."""
        if self.fail:
            raise DependencyUnavailableError("push down")
        self.sent.append(message)


# 시험이 만든 부부 번호의 머리글. 개발 DB·대기열을 실제 서비스와 같이 쓰므로, 정리는 이 머리글의 나들이에만 적용함
# (서비스가 막 받은 마침 사건 · 위치 메시지를 시험이 지워 기록이 안 생기던 결함 방지)
TEST_COUPLE_PREFIX = "7e570000-"
TEST_OUTING_IDS = f"SELECT outing_id FROM outing WHERE couple_id LIKE '{TEST_COUPLE_PREFIX}%'"


def cleanup_test_leftovers(engine: Any) -> None:
    """앞선 시험이 남긴 대기 작업만 정리(실제 서비스 · 다른 사람이 만든 나들이의 줄은 건드리지 않음)."""
    with engine.begin() as conn:
        cleanup_test_leftovers_in(conn)


def cleanup_test_leftovers_in(conn: Any) -> None:
    """같은 연결 · 트랜잭션 안에서 정리(시험용으로 분리)."""
    conn.execute(
        text(
            "UPDATE schedule_job SET status = 'CANCELLED' WHERE status = 'PENDING' "
            f"AND outing_id IN ({TEST_OUTING_IDS})"
        )
    )
    conn.execute(
        text(
            "UPDATE outbox SET status = 'SENT' WHERE status = 'PENDING' "
            f"AND JSON_VALUE(payload, '$.outing_id') IN ({TEST_OUTING_IDS})"
        )
    )
    conn.execute(
        text(
            "UPDATE outing_participant SET status = 'STOPPED' WHERE status IN ('WALKING', 'CHECKING') "
            f"AND outing_id IN ({TEST_OUTING_IDS})"
        )
    )


@dataclass
class Couple:
    """시험용 부부(약한 쪽 · 강한 쪽)."""

    couple_id: str = field(default_factory=lambda: TEST_COUPLE_PREFIX + uuid.uuid4().hex[:4] + str(uuid.uuid4())[13:])
    weak: str = field(default_factory=lambda: f"p-{uuid.uuid4().hex[:12]}")
    strong: str = field(default_factory=lambda: f"p-{uuid.uuid4().hex[:12]}")
    child_id: str = field(default_factory=lambda: str(uuid.uuid4()))


class NoWaitConfig:
    """대기열 긴 대기(long polling)를 0초로 줄이는 설정 포장(시험 속도용). 나머지 값은 그대로 전달."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def get_snapshot(self, keys: list[str] | None = None) -> Any:
        """대기 시간만 0으로 바꾼 스냅숏."""
        from app.application.models.common import ConfigSnapshot

        snap = self._inner.get_snapshot(keys)
        values = dict(snap.values)
        if "queue.wait_seconds" in values:
            values["queue.wait_seconds"] = 0
        return ConfigSnapshot(snap.version, values)


class World:
    """통합 시험이 쓰는 도구 모음."""

    def __init__(self, assembly: Assembly, settings: Settings, private_pem: str) -> None:
        self.assembly = assembly
        self.settings = settings
        self.clock = MutableClock()
        self.course = FakeCourseClient()
        self.member = FakeMemberClient()
        self.push = RecordingPush()
        self._private_pem = private_pem
        self.client = TestClient(create_app(assembly.api, ApiConfig()), raise_server_exceptions=False)
        self.db = assembly.engines[0]
        self.location_db = assembly.engines[1]

    def new_couple(self) -> Couple:
        """부부를 만들고 회원 대역에 알림 대상을 등록."""
        couple = Couple()
        self.member.profiles[couple.couple_id] = MemberNotificationProfile(
            pseudonym_id=f"ps_{uuid.uuid4().hex[:16]}",
            device_tokens={couple.weak: [f"fcm:{couple.weak}"], couple.strong: [f"fcm:{couple.strong}"]},
            child_share_settings={
                couple.weak: {couple.child_id: ["CHEER_RECEIVE", "OUTING_FINISHED"]},
                couple.strong: {couple.child_id: ["CHEER_RECEIVE", "OUTING_FINISHED"]},
            },
        )
        return couple

    def token(self, claims: dict[str, Any]) -> dict[str, str]:
        """ES256 서명 토큰이 든 Authorization 머리글."""
        now = int(datetime.now(UTC).timestamp())
        payload = {"iss": self.settings.token_issuer, "iat": now, "exp": now + 3600, **claims}
        return {"Authorization": "Bearer " + jwt.encode(payload, self._private_pem, algorithm="ES256")}

    def parent(self, person_id: str, couple: Couple) -> dict[str, str]:
        """부모님 토큰."""
        return self.token({"sub": person_id, "couple_id": couple.couple_id, "device_id": f"dev-{person_id}"})

    def child_link(self, couple: Couple, accepted: list[str]) -> dict[str, str]:
        """자녀 링크 열쇠."""
        return self.token(
            {
                "sub": couple.child_id,
                "couple_id": couple.couple_id,
                "accepted_parent_ids": accepted,
                "typ": "child_link",
                "key_id": "key-test",
            }
        )

    def admin(self, roles: list[str]) -> dict[str, str]:
        """운영자 토큰."""
        return self.token({"sub": f"op-{uuid.uuid4().hex[:8]}", "roles": roles})

    def scalar(self, sql: str, **params: Any) -> Any:
        """앱 계정으로 값 하나."""
        with self.db.connect() as conn:
            return conn.execute(text(sql), params).scalar()

    def rows(self, sql: str, **params: Any) -> list[Any]:
        """앱 계정으로 여러 행."""
        with self.db.connect() as conn:
            return list(conn.execute(text(sql), params).fetchall())

    def location_count(self, **params: Any) -> int:
        """위치 계정으로 위치 점 수(조건: person_id 필수, outing_id 선택)."""
        sql = "SELECT COUNT(*) FROM location_point WHERE person_id = :person_id"
        if "outing_id" in params:
            sql += " AND outing_id = :outing_id"
        with self.location_db.connect() as conn:
            return int(conn.execute(text(sql), params).scalar_one())

    def run_inner_and_outbox(self, rounds: int = 3) -> None:
        """안쪽 사건 · 아웃박스를 몇 바퀴 돌려 비움."""
        workers = self.workers
        for _ in range(rounds):
            workers.inner_dispatcher.run_once(100)
            workers.event_relay.run_once(100)
            workers.push_dispatch.run_once(100)

    workers: Any = None


@pytest.fixture(scope="session")
def keypair() -> tuple[str, str]:
    """시험용 ES256 키 한 쌍(개인 PEM, 공개 PEM)."""
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return private, public


@pytest.fixture(scope="session")
def settings(keypair: tuple[str, str]) -> Settings:
    """실제 환경변수 + 시험용 토큰 공개 키."""
    return Settings(token_public_key=keypair[1], auth_mode="local_jwt")  # type: ignore[arg-type]


def _is_test_message(body: str) -> bool:
    """시험이 만든 메시지인지(부부 번호 머리글)."""
    return TEST_COUPLE_PREFIX in body


def drain_test_messages(sqs: Any, url: str) -> None:
    """한 대기열에서 시험이 남긴 메시지만 지우고, 다른 메시지는 바로 다시 보이게 돌려 둠."""
    foreign: list[str] = []
    while True:
        messages = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=0).get("Messages", [])
        if not messages:
            break
        for message in messages:
            if _is_test_message(message["Body"]):
                sqs.delete_message(QueueUrl=url, ReceiptHandle=message["ReceiptHandle"])
            else:
                foreign.append(message["ReceiptHandle"])
        if len(foreign) > 200:
            break
    for handle in foreign:
        sqs.change_message_visibility(QueueUrl=url, ReceiptHandle=handle, VisibilityTimeout=0)


def _drain_queues(settings: Settings) -> None:
    """시험이 남긴 메시지만 지움(purge는 60초에 한 번만 허용 · 실제 서비스 메시지는 건드리지 않음)."""
    sqs = boto3.client("sqs", region_name=settings.aws_region, endpoint_url=settings.aws_endpoint_url)
    for url in (settings.location_queue_url, settings.subscription_queue_url):
        drain_test_messages(sqs, url)


@pytest.fixture(scope="session")
def backing_ready(settings: Settings) -> None:
    """연결 확인 뒤 대기열을 비움. 백킹서비스가 없으면 통합 시험을 건너뜀(통과로 세지 않음)."""
    assembly = assemble(settings)
    try:
        with assembly.engines[0].connect() as conn:
            conn.execute(text("SELECT 1 FROM config_entry LIMIT 1"))
        _drain_queues(settings)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"백킹서비스(MariaDB · moto) 미기동 또는 마이그레이션 전: {type(exc).__name__}")
    finally:
        for engine in assembly.engines:
            engine.dispose()


@pytest.fixture()
def world(settings: Settings, keypair: tuple[str, str], backing_ready: None) -> Iterator[World]:
    """시험마다 새 시계 · 대역 · 서비스 조립(DB는 공유, 번호는 시험마다 새로 만듦)."""
    clock, course, member, push = MutableClock(), FakeCourseClient(), FakeMemberClient(), RecordingPush()
    assembly = assemble(settings, Overrides(clock=clock, course_client=course, member_client=member, push=push))
    w = World(assembly, settings, keypair[0])
    cleanup_test_leftovers(w.db)
    w.clock, w.course, w.member, w.push = clock, course, member, push
    w.workers = assembly.workers
    for consumer in (assembly.workers.location_consumer, assembly.workers.subscription_consumer):
        consumer.config = NoWaitConfig(consumer.config)
    yield w
    for engine in assembly.engines:
        engine.dispose()
