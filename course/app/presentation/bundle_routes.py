"""정적 묶음 파일 경로(로컬 BUNDLE_STATIC_ENABLED=true일 때만 등록, 운영은 CDN이 내어 줌, G-1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Request, Response

from app.application.models.common import CourseError
from app.application.services.bundle_service import MANIFEST_PATH, config_bundle_path, course_bundle_path
from app.presentation.deps import get_services
from app.presentation.parent_routes import UUID_PATTERN

JSON_MEDIA_TYPE = "application/json"
NOT_FOUND_MESSAGE = "찾는 묶음이 없어요"
VERSION_FILE_CACHE_CONTROL = (
    "public, max-age=31536000, immutable"  # 판 번호 파일은 바뀌지 않음(설정 bundle_file_cache_control과 같은 값)
)
MANIFEST_CACHE_CONTROL = "no-cache"  # 목록 파일은 매번 새로 확인(설정 bundle_manifest_cache_control과 같은 값)

bundle_router = APIRouter(prefix="/bundles", tags=["Bundle"])


def _serve(request: Request, path: str, cache_control: str) -> Response:
    data = get_services(request).bundles.read(path)
    if data is None:
        raise CourseError("NOT_FOUND", NOT_FOUND_MESSAGE, 404)
    return Response(content=data, media_type=JSON_MEDIA_TYPE, headers={"Cache-Control": cache_control})


@bundle_router.get("/manifest.json", operation_id="getBundleManifest")
def get_bundle_manifest(request: Request) -> Response:
    """묶음 목록 파일(판 번호 · sha256)."""
    return _serve(request, MANIFEST_PATH, MANIFEST_CACHE_CONTROL)


@bundle_router.get("/courses/{course_id}/{bundle_version}.json", operation_id="getCourseBundle")
def get_course_bundle(
    request: Request, course_id: Annotated[str, Path(pattern=UUID_PATTERN)], bundle_version: Annotated[int, Path(ge=1)]
) -> Response:
    """코스 묶음 vN."""
    return _serve(request, course_bundle_path(course_id, bundle_version), VERSION_FILE_CACHE_CONTROL)


@bundle_router.get("/config/{config_version}.json", operation_id="getConfigBundle")
def get_config_bundle(request: Request, config_version: Annotated[int, Path(ge=1)]) -> Response:
    """설정 묶음 vN."""
    return _serve(request, config_bundle_path(config_version), VERSION_FILE_CACHE_CONTROL)
