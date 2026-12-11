"""사진 저장소 어댑터(S3 미리 서명 주소, Valet Key): 사진 바이트는 서비스를 거치지 않음."""

from __future__ import annotations

import uuid
from datetime import UTC, timedelta
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models.common import DependencyUnavailableError
from app.application.models.records import PhotoUploadTicket
from app.application.ports import ClockPort, PhotoKeyPort

EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png"}  # 허용 사진 형식(API 계약 PhotoUploadKeyRequest)
NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}


class S3PhotoKeys(PhotoKeyPort):
    """PhotoKeyPort를 S3로 구현함. 올리기 주소는 파일 하나 범위 · 짧은 기한임."""

    def __init__(self, s3: Any, bucket: str, key_prefix: str, view_ttl_seconds: int, clock: ClockPort):
        self._s3, self._bucket, self._prefix, self._view_ttl, self._clock = (
            s3,
            bucket,
            key_prefix,
            view_ttl_seconds,
            clock,
        )

    def issue_upload_keys(self, count: int, content_type: str, ttl_seconds: int) -> list[PhotoUploadTicket]:
        """파일 하나 범위 · 짧은 기한 올리기 주소를 count개 발급함. 예외: 서명 실패면 DependencyUnavailableError."""
        expires_at = self._clock.now().astimezone(UTC) + timedelta(seconds=ttl_seconds)
        tickets = []
        for _ in range(count):
            key = f"{self._prefix}{uuid.uuid4()}.{EXTENSIONS[content_type]}"
            try:
                url = self._s3.generate_presigned_url(
                    "put_object",
                    Params={"Bucket": self._bucket, "Key": key, "ContentType": content_type},
                    ExpiresIn=ttl_seconds,
                )
            except (BotoCoreError, ClientError) as exc:
                raise DependencyUnavailableError("사진 올리기 주소 서명 실패") from exc
            tickets.append(PhotoUploadTicket(photo_key=key, upload_url=url, expires_at=expires_at))
        return tickets

    def exists(self, photo_key: str) -> bool:
        """사진 키가 저장소에 있는지 확인함. 예외: 저장소 오류면 DependencyUnavailableError."""
        try:
            self._s3.head_object(Bucket=self._bucket, Key=photo_key)
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) in NOT_FOUND_CODES:
                return False
            raise DependencyUnavailableError("사진 저장소 확인 실패") from exc
        except BotoCoreError as exc:
            raise DependencyUnavailableError("사진 저장소 연결 실패") from exc
        return True

    def public_url(self, photo_key: str) -> str:
        """화면이 사진을 받을 주소(짧은 기한 미리 서명 보기 주소)."""
        return str(
            self._s3.generate_presigned_url(
                "get_object", Params={"Bucket": self._bucket, "Key": photo_key}, ExpiresIn=self._view_ttl
            )
        )
