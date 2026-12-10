"""AWS SDK(boto3) 클라이언트 생성 함수. 로컬은 moto 주소 · 가짜 키, 운영은 기본 자격 증명(IRSA)."""
from collections.abc import Callable
from typing import Any

import boto3
from botocore.config import Config

from app.infrastructure.settings import Settings

ClientFactory = Callable[[str], Any]


def build_client_factory(settings: Settings) -> ClientFactory:
    """서비스 이름('sns' · 'sqs' · 's3' · 'cloudwatch')을 받아 클라이언트를 만드는 함수를 반환함.

    연결 · 읽기 제한 시간을 짧게 두어 브로커 장애가 작업자를 오래 붙잡지 않게 함(긴 폴링 대기 시간은 따로 더함).
    """
    clients: dict[str, Any] = {}
    config = Config(connect_timeout=3, read_timeout=settings.queue_wait_seconds + 5, retries={"max_attempts": 2})

    def factory(service: str) -> Any:
        if service not in clients:
            kwargs: dict[str, Any] = {"region_name": settings.aws_region, "config": config}
            if settings.aws_endpoint_url:
                kwargs["endpoint_url"] = settings.aws_endpoint_url
            if settings.aws_access_key_id and settings.aws_secret_access_key:
                kwargs["aws_access_key_id"] = settings.aws_access_key_id.get_secret_value()
                kwargs["aws_secret_access_key"] = settings.aws_secret_access_key.get_secret_value()
            clients[service] = boto3.client(service, **kwargs)
        return clients[service]

    return factory
