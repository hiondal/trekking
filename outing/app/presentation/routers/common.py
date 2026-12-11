"""라우터 공통: 경로 값 검증 형식, 다중 성공 코드 응답 도우미."""

from typing import Annotated

from fastapi import Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel

UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
OutingIdPath = Annotated[str, Path(pattern=UUID_PATTERN)]
OpaqueIdPath = Annotated[str, Path(min_length=1, max_length=128)]


def respond(status_code: int, model: BaseModel) -> JSONResponse:
    """서비스가 정한 성공 코드(200 · 201 · 202)로 응답."""
    return JSONResponse(status_code=status_code, content=model.model_dump(mode="json"))
