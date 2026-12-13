"""코스 · 설정 묶음 발행 서비스(G-1 · UFR-CRSE-100). 판 번호 파일 + 목록 파일, E-3 추천 후보 발행."""

from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any

from app.application.models.common import DependencyUnavailableError
from app.application.models.records import StoredBundle
from app.application.ports import (
    BundleStoragePort,
    ClockPort,
    ConfigPort,
    CourseRepositoryPort,
    OutboxPort,
    PhotoKeyPort,
    UnitOfWorkPort,
    WeatherCachePort,
)
from app.application.services.common import attributions, control_notice, iso, new_event
from app.application.services.policy import CoursePolicy, load_fresh_policy, load_policy
from app.domain.control_rules import decide_control_status
from app.domain.entities import Course, GeoPoint
from app.domain.enums import ControlStatus, OutboxChannel, ShelterAvailability, ShelterType
from app.domain.shelter_rules import effective_check_status
from app.domain.sun_rules import sunset_table
from app.domain.walk_time_rules import interval_stats, usable_shelters

MANIFEST_PATH = "bundles/manifest.json"  # 휴대폰이 짧은 주기로 받는 목록 파일 경로(API 계약 고정 경로)


def course_bundle_path(course_id: str, version: int) -> str:
    """코스 묶음 판 번호 파일 경로."""
    return f"bundles/courses/{course_id}/{version}.json"


def config_bundle_path(version: int) -> str:
    """설정 묶음 판 번호 파일 경로."""
    return f"bundles/config/{version}.json"


def _nearest_index(points: list[GeoPoint], target: GeoPoint) -> int:
    """경로 점 가운데 대상과 가장 가까운 점의 위치(평면 근사, 코스 규모에서 충분)."""
    scale = math.cos(math.radians(target.lat))
    return min(
        range(len(points)),
        key=lambda i: (points[i].lat - target.lat) ** 2 + ((points[i].lng - target.lng) * scale) ** 2,
    )


class BundleOversizeError(Exception):
    """묶음 파일이 최대 크기(설정 bundle_max_bytes)를 넘음(NFR-P08). 발행하지 않고 이전 판을 유지함."""


class BundleService:
    """묶음 파일을 만들어 저장소에 올리고 목록 파일을 갱신함.

    저장은 BundleStoragePort, 후보 판 번호는 WeatherCachePort(행 잠금 +1)에 맡김. 구현체 생성은 하지 않음.
    """

    def __init__(
        self,
        courses: CourseRepositoryPort,
        regions: WeatherCachePort,
        storage: BundleStoragePort,
        photos: PhotoKeyPort,
        outbox: OutboxPort,
        uow: UnitOfWorkPort,
        clock: ClockPort,
        config: ConfigPort,
    ):
        self._courses, self._regions, self._storage, self._photos = courses, regions, storage, photos
        self._outbox, self._uow, self._clock, self._config = outbox, uow, clock, config

    @staticmethod
    def _encode(document: dict[str, Any]) -> bytes:
        return json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def _put(self, path: str, document: dict[str, Any], policy: CoursePolicy, cache_key: str) -> StoredBundle:
        data = self._encode(document)
        if len(data) > int(policy.value("bundle_max_bytes")):
            raise BundleOversizeError(f"{path}: {len(data)} bytes")
        return self._storage.put(path, data, str(policy.value(cache_key)))

    def _read_manifest(self) -> dict[str, Any] | None:
        raw = self._storage.read(MANIFEST_PATH)
        return json.loads(raw) if raw else None

    def _write_manifest(self, manifest: dict[str, Any], policy: CoursePolicy, now: datetime) -> None:
        manifest["generated_at"] = iso(now)
        manifest["schema_version"] = int(policy.value("bundle_schema_version"))
        self._put(MANIFEST_PATH, manifest, policy, "bundle_manifest_cache_control")
        self._storage.invalidate(["/" + MANIFEST_PATH])

    def build_config_document(self, version: int, policy: CoursePolicy, now: datetime) -> dict[str, Any]:
        """설정 묶음 본문(지역 목록 · 판정 설정값 · 세 가지 질문 · 응원 문구). 값은 설정 표에서만 읽음."""
        walk_policy = dict(policy.value("walk_policy"))
        walk_policy["fitness_weights"] = policy.value("fitness_weights")
        return {
            "schema_version": int(policy.value("bundle_schema_version")),
            "config_version": version,
            "published_at": iso(now),
            "regions": policy.value("regions"),
            "walk_policy": walk_policy,
            "survey_questions": policy.value("survey_questions"),
            "cheer_phrases": policy.value("cheer_phrases"),
        }

    def publish_config(self) -> int:
        """설정 묶음 새 판을 발행하고 목록 파일을 갱신함. 반환값: 새 판 번호.

        방법: 설정 표를 캐시 없이 읽음. ConfigChanged를 받은 작업자가 캐시(CONFIG_CACHE_TTL_SECONDS)에 남은
        바뀌기 전 값으로 발행하면 다시 발행할 계기가 없어 화면이 예전 값을 계속 받기 때문임.
        예외: 저장 실패면 DependencyUnavailableError(아웃박스가 다시 시도).
        """
        policy = load_fresh_policy(self._config)
        now = self._clock.now()
        manifest = self._read_manifest() or {"courses": []}
        version = int(manifest.get("config", {}).get("version", 0)) + 1
        stored = self._put(
            config_bundle_path(version),
            self.build_config_document(version, policy, now),
            policy,
            "bundle_file_cache_control",
        )
        manifest["config"] = {
            "version": version,
            "path": stored.path,
            "sha256": stored.sha256,
            "size_bytes": stored.size_bytes,
            "published_at": iso(now),
        }
        self._write_manifest(manifest, policy, now)
        return version

    def build_course_document(
        self, course: Course, version: int, policy: CoursePolicy, now: datetime
    ) -> dict[str, Any]:
        """코스 묶음 본문(경로 · 구간 · 쉼터 · 접근로 · 일몰 표 · 통제). 이용 불가 화장실은 찾기 후보에서 뺌."""
        points = course.route_points
        refs: dict[str, int] = {}
        endpoints = list(policy.value("segment_endpoint_refs"))
        refs[endpoints[0]], refs[endpoints[-1]] = 0, len(points) - 1
        for shelter in course.shelters:
            refs[shelter.client_ref] = _nearest_index(points, shelter.location)
        segments = []
        cursor = 0
        for seg in sorted(course.segments, key=lambda s: s.order):
            start = max(cursor, refs.get(seg.from_point_ref, cursor))
            end = max(start, refs.get(seg.to_point_ref, start))
            cursor = end
            segments.append(
                {
                    "order": seg.order,
                    "from_point_ref": seg.from_point_ref,
                    "to_point_ref": seg.to_point_ref,
                    "standard_minutes": seg.standard_minutes,
                    "route_start_index": start,
                    "route_end_index": end,
                    "checkpoints": [
                        {
                            "name": c.name,
                            "cumulative_standard_minutes": c.cumulative_standard_minutes,
                            "location": {"lat": c.location.lat, "lng": c.location.lng},
                        }
                        for c in seg.checkpoints
                    ],
                }
            )
        today = policy.local_today(now)
        months = int(policy.value("shelter_recheck_months"))
        shelters: list[dict[str, Any]] = []
        for s in sorted(course.shelters, key=lambda x: x.order):
            if s.shelter_type == ShelterType.TOILET and s.availability == ShelterAvailability.UNAVAILABLE:
                continue
            shelters.append(
                {
                    "shelter_id": s.shelter_id,
                    "client_ref": s.client_ref,
                    "shelter_type": s.shelter_type.value,
                    "name": s.name,
                    "order": s.order,
                    "location": {"lat": s.location.lat, "lng": s.location.lng},
                    "is_off_course": s.is_off_course,
                    "access_walk_minutes": s.access_path.walk_minutes if s.access_path else None,
                    "last_checked_date": s.last_checked_date.isoformat() if s.last_checked_date else None,
                    "check_status": effective_check_status(s, today, months).value,
                    "availability": s.availability.value,
                    "photo_urls": [self._photos.public_url(k) for k in s.photo_keys],
                    "access_description": s.access_path.description if s.access_path else None,
                    "access_path": {
                        "walk_minutes": s.access_path.walk_minutes,
                        "distance_m": s.access_path.distance_m,
                        "description": s.access_path.description,
                        "points": [],  # 명세 필수 칸. 등록 입력 · DB에 접근로 좌표가 없어 빈 목록(명세 빈틈, 보고)
                    }
                    if s.access_path
                    else None,
                }
            )
        sunsets = sunset_table(
            today,
            int(policy.value("sunset_table_days")),
            course.start.lat,
            course.start.lng,
            int(policy.value("local_utc_offset_hours")),
        )
        return {
            "schema_version": int(policy.value("bundle_schema_version")),
            "course_id": course.course_id,
            "bundle_version": version,
            "rule_version": str(policy.value("rule_version")),
            "course_name": course.course_name,
            "distinguishing_name": course.distinguishing_name,
            "region_code": course.region_code,
            "route_points": [{"lat": p.lat, "lng": p.lng} for p in points],
            "segments": segments,
            "shelters": shelters,
            "sunset_table": [{"date": d.isoformat(), "sunset_time": t} for d, t in sunsets],
            "control": control_notice(course, now, policy).model_dump(mode="json"),
            "attributions": [a.model_dump(mode="json") for a in attributions(course)],
            "published_at": iso(now),
        }

    def _candidates(self, region_code: str, now: datetime, policy: CoursePolicy) -> list[dict[str, Any]]:
        """E-3 추천 후보(통제 없음으로 확인된 지역 코스, 확인된 수치 · 시설 이름만)."""
        result = []
        for course in self._courses.list_by_region(region_code):
            status = decide_control_status(course.control_sources, now, policy.safety.stale_after_hours)
            if status != ControlStatus.NOT_CONTROLLED:
                continue
            stats = interval_stats(course)
            usable = usable_shelters(course)
            checked = [s.last_checked_date for s in usable if s.last_checked_date is not None]
            result.append(
                {
                    "course_id": course.course_id,
                    "distance_km": course.distance_km,
                    "standard_walk_minutes": stats.total_standard_minutes,
                    "ascent_level": course.ascent_level.value,
                    "stair_level": course.stair_level.value,
                    "shelter_count": len(usable),
                    "average_shelter_interval_minutes": round(stats.average_minutes, 1)
                    if stats.average_minutes is not None
                    else None,
                    "max_shelter_interval_minutes": stats.max_minutes,
                    "last_checked_date": min(checked).isoformat() if checked else None,
                    "facility_names": [s.name for s in usable],
                }
            )
        return result

    def publish_course(self, course_id: str) -> int | None:
        """코스 묶음 새 판을 발행함(CourseChanged 처리). 반환값: 새 판 번호, 코스가 없으면 None.

        방법: 묶음 vN 만들기(5MB 이하) → 저장소 올림 → 목록 파일 갱신 → 코스 판 번호 저장 +
        지역 후보 판 +1(행 잠금) + E-3 CourseCandidatesPublished 적재(한 트랜잭션).
        예외: 저장 실패 DependencyUnavailableError, 크기 초과 BundleOversizeError(이전 판 유지).
        """
        policy = load_policy(self._config)
        now = self._clock.now()
        with self._uow.transaction():
            course = self._courses.get(course_id)
        if course is None:
            return None
        manifest = self._read_manifest()
        if manifest is None or "config" not in manifest:
            self.publish_config()
            manifest = self._read_manifest()
        if manifest is None:
            raise DependencyUnavailableError("목록 파일을 읽지 못함")
        version = course.bundle_version + 1
        stored = self._put(
            course_bundle_path(course_id, version),
            self.build_course_document(course, version, policy, now),
            policy,
            "bundle_file_cache_control",
        )
        entries = [c for c in manifest.get("courses", []) if c["course_id"] != course_id]
        entries.append(
            {
                "course_id": course_id,
                "version": version,
                "path": stored.path,
                "sha256": stored.sha256,
                "size_bytes": stored.size_bytes,
                "published_at": iso(now),
            }
        )
        manifest["courses"] = sorted(entries, key=lambda c: c["course_id"])
        self._write_manifest(manifest, policy, now)
        with self._uow.transaction():
            self._courses.set_bundle_version(course_id, version)
            candidate_version = self._regions.bump_candidate_version(course.region_code)
            payload = {
                "region_code": course.region_code,
                "candidate_version": candidate_version,
                "candidates": self._candidates(course.region_code, now, policy),
            }
            self._outbox.append(new_event("CourseCandidatesPublished", payload, OutboxChannel.SERVICE_EVENT, now))
        return version

    def read(self, path: str) -> bytes | None:
        """정적 묶음 파일 본문(로컬 BUNDLE_STATIC_ENABLED 경로용). 없으면 None."""
        return self._storage.read(path)
