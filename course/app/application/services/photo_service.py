"""운영자 사진 올리기 열쇠 발급 서비스(AFR-CRSE-010). 운영자 웹이 저장소에 직접 올림."""

from __future__ import annotations

from app.application.models.api import PhotoUploadKey, PhotoUploadKeyResponse
from app.application.models.common import CourseError, DependencyUnavailableError
from app.application.ports import ConfigPort, PhotoKeyPort
from app.application.services.common import Messages
from app.application.services.policy import load_policy


class PhotoService:
    """서명된 올리기 주소(파일 하나 범위 · 짧은 기한)를 발급함."""

    def __init__(self, photos: PhotoKeyPort, config: ConfigPort):
        self._photos, self._config = photos, config

    def issue_upload_keys(self, file_count: int, content_type: str) -> PhotoUploadKeyResponse:
        """올리기 열쇠 목록을 발급함. 예외: 저장소 서명 실패면 CourseError(DEPENDENCY_UNAVAILABLE, 503)."""
        ttl = int(load_policy(self._config).value("photo_upload_ttl_seconds"))
        try:
            tickets = self._photos.issue_upload_keys(file_count, content_type, ttl)
        except DependencyUnavailableError as exc:
            raise CourseError("DEPENDENCY_UNAVAILABLE", Messages.DEPENDENCY_UNAVAILABLE, 503) from exc
        return PhotoUploadKeyResponse(
            keys=[
                PhotoUploadKey(photo_key=t.photo_key, upload_url=t.upload_url, expires_at=t.expires_at) for t in tickets
            ]
        )
