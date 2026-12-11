"""AWS 클라이언트 생성(boto3). 로컬은 AWS_ENDPOINT_URL로 moto를 가리키고, 운영은 주소를 비워 실제 AWS를 씀."""

from __future__ import annotations

from typing import Any

import boto3
from botocore.config import Config

SQS_READ_TIMEOUT_SECONDS = 30  # 긴 폴링 대기(설정 consumer_wait_seconds)보다 길어야 함
CLIENT_CONFIG = Config(
    retries={"max_attempts": 2, "mode": "standard"}, connect_timeout=3, read_timeout=SQS_READ_TIMEOUT_SECONDS
)


def create_aws_client(service: str, region: str, endpoint_url: str | None) -> Any:
    """서비스(sns · sqs · s3 · cloudfront) 클라이언트를 만듦. 자격 증명은 boto3 기본 경로(환경변수 · IRSA)에서 읽음."""
    return boto3.client(service, region_name=region, endpoint_url=endpoint_url or None, config=CLIENT_CONFIG)
