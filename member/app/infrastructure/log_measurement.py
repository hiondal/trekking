"""측정 사건 기록 어댑터: 구조화 JSON 로그 한 줄로 남기고 로그 지표 필터가 센다."""
import json
import logging

from app.application.ports import MeasurementPort

logger = logging.getLogger("member.measurement")


class LogMeasurement(MeasurementPort):
    """MeasurementPort를 구조화 로그로 구현함. 실림에는 사람 식별 정보가 없어야 함."""

    def record(self, event_type: str, payload: dict) -> None:
        """측정 사건을 로그 한 줄(JSON)로 남김."""
        logger.info(json.dumps({"metric_event": event_type, **payload}, ensure_ascii=False, default=str))
