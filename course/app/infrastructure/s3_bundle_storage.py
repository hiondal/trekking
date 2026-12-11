"""정적 묶음 저장소 어댑터(S3 + CloudFront). 판 번호 파일은 바뀌지 않으므로 캐시 무효화는 목록 파일만 함."""

from __future__ import annotations

import hashlib
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from app.application.models.common import DependencyUnavailableError
from app.application.models.records import StoredBundle
from app.application.ports import BundleStoragePort, ClockPort

JSON_CONTENT_TYPE = "application/json"
NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}


class S3BundleStorage(BundleStoragePort):
    """BundleStoragePort를 S3로 구현함. CDN 배포 번호가 없으면(로컬) 무효화를 건너뜀."""

    def __init__(self, s3: Any, bucket: str, cloudfront: Any | None, distribution_id: str | None, clock: ClockPort):
        self._s3, self._bucket, self._cloudfront, self._distribution, self._clock = (
            s3,
            bucket,
            cloudfront,
            distribution_id,
            clock,
        )

    def put(self, path: str, data: bytes, cache_control: str) -> StoredBundle:
        """묶음 파일을 올림. 예외: 저장 실패면 DependencyUnavailableError."""
        try:
            self._s3.put_object(
                Bucket=self._bucket, Key=path, Body=data, ContentType=JSON_CONTENT_TYPE, CacheControl=cache_control
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError("묶음 저장소 올리기 실패") from exc
        return StoredBundle(path=path, sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data))

    def read(self, path: str) -> bytes | None:
        """묶음 파일을 읽음. 없으면 None. 예외: 저장소 오류면 DependencyUnavailableError."""
        try:
            return bytes(self._s3.get_object(Bucket=self._bucket, Key=path)["Body"].read())
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) in NOT_FOUND_CODES:
                return None
            raise DependencyUnavailableError("묶음 저장소 읽기 실패") from exc
        except BotoCoreError as exc:
            raise DependencyUnavailableError("묶음 저장소 연결 실패") from exc

    def invalidate(self, paths: list[str]) -> None:
        """CDN 캐시를 무효화함. CDN이 없는 환경이면 아무것도 하지 않음.

        예외: 무효화 실패면 DependencyUnavailableError.
        """
        if not self._distribution or self._cloudfront is None:
            return
        try:
            self._cloudfront.create_invalidation(
                DistributionId=self._distribution,
                InvalidationBatch={
                    "Paths": {"Quantity": len(paths), "Items": paths},
                    "CallerReference": self._clock.now().isoformat(),
                },
            )
        except (BotoCoreError, ClientError) as exc:
            raise DependencyUnavailableError("CDN 무효화 실패") from exc
