"""문자 서비스: 아웃박스 문자 작업(DELIVERY_JOB)을 읽어 바깥 문자 발송 포트로 보내고 결과를 기록함."""
import logging

from app.application.models.messaging import OutboxChannel, OutboxRecord, RelayResult
from app.application.ports import SmsGatewayPort
from app.application.services.context import MemberContext
from app.application.services.outbox_factory import SMS_KINDS_BY_EVENT
from app.domain.entities import SmsLogEntry
from app.domain.enums import SmsDeliveryStatus

logger = logging.getLogger(__name__)


class SmsService:
    """문자 작업 중계. 발송 실패는 '받지 못함'으로 기록해 자녀 화면이 다시 보내기를 안내할 수 있게 함."""

    def __init__(self, ctx: MemberContext, gateway: SmsGatewayPort):
        self.ctx = ctx
        self.gateway = gateway

    def relay_once(self) -> RelayResult:
        """미발송 문자 작업을 한 묶음 읽어 작업마다 발송함.

        방법: 작업 읽기 · 발송 · 기록 · 작업 표시를 한 트랜잭션에 둠. 다른 작업자는 SKIP LOCKED로 겹치지 않음.
        성공하면 작업 실림(번호 · 문구 · 일회용 번호 원문)을 지우고, 실패하면 FAILED로 표시함.
        """
        processed = failed = 0
        with self.ctx.uow.transaction():
            jobs = self.ctx.outbox.fetch_pending([OutboxChannel.DELIVERY_JOB], self.ctx.policy().outbox_batch_size)
            for job in jobs:
                if self._send(job):
                    processed += 1
                else:
                    failed += 1
        return RelayResult(processed=processed, failed=failed)

    def _send(self, job: OutboxRecord) -> bool:
        """작업 한 건을 보냄. 보냈으면 True."""
        now = self.ctx.clock.now()
        kind = SMS_KINDS_BY_EVENT.get(job.event_type)
        payload = job.payload or {}
        to_phone, text = payload.get("to_phone"), payload.get("text")
        if kind is None or not to_phone or not text:
            self.ctx.outbox.mark_failed(job.event_id, "문자 작업 형식 오류")
            return False
        result = self.gateway.send(to_phone, text)
        self.ctx.sms_logs.add(SmsLogEntry(
            log_id=self.ctx.random.new_id(), job_event_id=job.event_id, kind=kind, phone_number=to_phone,
            status=SmsDeliveryStatus.SENT if result.success else SmsDeliveryStatus.NOT_RECEIVED, attempted_at=now,
            person_id=payload.get("person_id"), failure_reason=result.failure_reason))
        if result.success:
            self.ctx.outbox.mark_sent(job.event_id, now, clear_payload=True)
            return True
        logger.warning("문자 발송 실패 kind=%s reason=%s", kind.value, result.failure_reason)  # 번호 · 문구는 남기지 않음
        self.ctx.outbox.mark_failed(job.event_id, result.failure_reason or "발송 실패")
        return False
