"""S3 사진 저장소 어댑터(미리 서명 주소 = Valet Key). 파일은 서버를 거치지 않음."""

from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models.common import DependencyUnavailableError
from app.application.ports import PhotoStoragePort


class S3PhotoStorage(PhotoStoragePort):
    """사진 키 앞에 접두어를 붙여 코스 서비스와 같은 버킷을 나눠 씀."""

    def __init__(self, client: Any, bucket: str, key_prefix: str) -> None:
        self._client = client
        self._bucket = bucket
        self._prefix = key_prefix

    def _object_key(self, photo_key: str) -> str:
        """버킷 안 실제 키."""
        return f"{self._prefix}{photo_key}"

    def upload_url(self, photo_key: str, content_type: str, size_bytes: int, ttl_seconds: int) -> str:
        """파일 하나 · 크기 · 종류 범위로 묶인 올리기 주소."""
        try:
            return str(
                self._client.generate_presigned_url(
                    "put_object",
                    Params={
                        "Bucket": self._bucket,
                        "Key": self._object_key(photo_key),
                        "ContentType": content_type,
                        "ContentLength": size_bytes,
                    },
                    ExpiresIn=ttl_seconds,
                )
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError(f"photo upload url failed: {type(exc).__name__}") from exc

    def view_url(self, photo_key: str, ttl_seconds: int) -> str:
        """짧은 기한 보기 주소."""
        try:
            return str(
                self._client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self._bucket, "Key": self._object_key(photo_key)},
                    ExpiresIn=ttl_seconds,
                )
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError(f"photo view url failed: {type(exc).__name__}") from exc

    def exists(self, photo_key: str) -> int | None:
        """파일이 있으면 크기, 없으면 None. 그 밖 저장소 오류는 일시 불가."""
        try:
            head = self._client.head_object(Bucket=self._bucket, Key=self._object_key(photo_key))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise DependencyUnavailableError(f"photo head failed: {type(exc).__name__}") from exc
        except BotoCoreError as exc:
            raise DependencyUnavailableError(f"photo head failed: {type(exc).__name__}") from exc
        return int(head["ContentLength"])
