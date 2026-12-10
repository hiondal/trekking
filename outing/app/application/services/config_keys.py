"""설정 표 키 이름(값은 설정 표 시드 · 운영 변경, 코드에 값 없음)."""

REST_SIGNAL_BUNDLE_SECONDS = "rest_signal.bundle_seconds"
REST_ALERT_REMINDER_MINUTES = "rest_alert.reminder_minutes"
INACTIVITY_CHECK_MINUTES = "inactivity.check_minutes"
INACTIVITY_STOP_AFTER_MINUTES = "inactivity.stop_after_minutes"
SEPARATION_CORRECTION_METERS = "separation.correction_meters"
SEPARATION_MAX_POINT_AGE_SECONDS = "separation.max_point_age_seconds"
LOCATION_INTERVAL_SECONDS = "location.interval_seconds"
LOCATION_ACCURACY_LIMIT_METERS = "location.accuracy_limit_meters"
LOCATION_RETENTION_DAYS = "location.retention_days"
LOCATION_MEMORY_MAP_RETENTION_DAYS = "location.memory_map_retention_days"
LOCATION_DELETE_BATCH_SIZE = "location.delete_batch_size"
LOCATION_PARTITION_MONTHS_AHEAD = "location.partition_months_ahead"
CHEER_OPEN_INTERVAL_MINUTES = "cheer.open_interval_minutes"
CHEER_PENDING_LIMIT = "cheer.pending_limit"
CHEER_PRESET_PHRASES = "cheer.preset_phrases"
POINT_CHILD_CHEER = "point.child_cheer"
POINT_WALK_REVIEW = "point.walk_review"
POINT_PHOTO = "point.photo"
POINT_OUTING_CAP = "point.outing_cap"
PHOTO_MAX_PER_OUTING = "photo.max_per_outing"
PHOTO_MAX_BYTES = "photo.max_bytes"
PHOTO_UPLOAD_URL_TTL_SECONDS = "photo.upload_url_ttl_seconds"
PHOTO_VIEW_URL_TTL_SECONDS = "photo.view_url_ttl_seconds"
NOTIFICATION_POLL_INTERVAL_SECONDS = "notification.poll_interval_seconds"
SURVEY_REMINDER_MINUTES = "survey.reminder_minutes"
RESULT_RETRY_AFTER_SECONDS = "result.retry_after_seconds"
OUTBOX_MAX_ATTEMPTS = "outbox.max_attempts"
OUTBOX_SENT_RETENTION_DAYS = "outbox.sent_retention_days"
OUTBOX_FAILED_RETENTION_DAYS = "outbox.failed_retention_days"
PROCESSED_EVENT_RETENTION_DAYS = "processed_event.retention_days"
SCHEDULE_CLOSED_RETENTION_DAYS = "schedule.closed_retention_days"
WORKER_BATCH_SIZE = "worker.batch_size"
WORKER_IDLE_SECONDS = "worker.idle_seconds"
QUEUE_WAIT_SECONDS = "queue.wait_seconds"

OUTING_POLICY_KEYS: list[str] = [
    REST_SIGNAL_BUNDLE_SECONDS,
    REST_ALERT_REMINDER_MINUTES,
    INACTIVITY_CHECK_MINUTES,
    INACTIVITY_STOP_AFTER_MINUTES,
    SEPARATION_CORRECTION_METERS,
    SEPARATION_MAX_POINT_AGE_SECONDS,
    LOCATION_INTERVAL_SECONDS,
    LOCATION_ACCURACY_LIMIT_METERS,
    CHEER_OPEN_INTERVAL_MINUTES,
]
"""나들이 시작 때 고정하는 설정(걷는 중 값이 바뀌어도 그 나들이는 같은 값)."""
