"""통제 출처 마지막 성공값 · 공공 코스 정보 저장소(source_fetch_result · public_trail_info 표)."""

from __future__ import annotations

from app.application.models.records import PublicTrailRecord, SourceFetch, SourceFetchState
from app.application.ports import SourceFetchRepositoryPort
from app.domain.entities import LicenseInfo
from app.domain.enums import ControlSourceType
from app.infrastructure.database import SqlRepository, from_db_required, json_dump, json_load, to_db


class MariaDbSourceFetchRepository(SqlRepository, SourceFetchRepositoryPort):
    """SourceFetchRepositoryPort 구현."""

    def list_states(self) -> list[SourceFetchState]:
        """출처별 마지막 성공값 목록."""
        rows = self._rows("SELECT source_type, agency_name, controlled_refs, fetched_at FROM source_fetch_result")
        return [
            SourceFetchState(
                ControlSourceType(r["source_type"]),
                r["agency_name"],
                list(json_load(r["controlled_refs"]) or []),
                from_db_required(r["fetched_at"]),
            )
            for r in rows
        ]

    def save(self, fetch: SourceFetch) -> None:
        """출처 마지막 성공값을 덮어씀(출처당 1행)."""
        self._exec(
            "INSERT INTO source_fetch_result (source_type, agency_name, kogl_type, dataset_name, is_modified, "
            "controlled_refs, fetched_at) VALUES (:t, :a, :k, :d, 0, :refs, :at) "
            "ON DUPLICATE KEY UPDATE agency_name = VALUES(agency_name), kogl_type = VALUES(kogl_type), "
            "dataset_name = VALUES(dataset_name), controlled_refs = VALUES(controlled_refs), "
            "fetched_at = VALUES(fetched_at)",
            {
                "t": fetch.source_type.value,
                "a": fetch.agency_name,
                "k": fetch.kogl_type,
                "d": fetch.dataset_name,
                "refs": json_dump(fetch.controlled_refs),
                "at": to_db(fetch.fetched_at),
            },
        )

    def upsert_public_trails(self, records: list[PublicTrailRecord]) -> int:
        """공공 코스 정보를 넣거나 갱신함. 반환값: 처리한 행 수."""
        for r in records:
            self._exec(
                "INSERT INTO public_trail_info (trail_ref, trail_name, region_code, kogl_type, agency_name, "
                "dataset_name, is_modified) VALUES (:ref, :name, :region, :k, :a, :d, 0) "
                "ON DUPLICATE KEY UPDATE trail_name = VALUES(trail_name), region_code = VALUES(region_code), "
                "kogl_type = VALUES(kogl_type), agency_name = VALUES(agency_name), dataset_name = VALUES(dataset_name)",
                {
                    "ref": r.trail_ref,
                    "name": r.trail_name,
                    "region": r.region_code,
                    "k": r.kogl_type,
                    "a": r.agency_name,
                    "d": r.dataset_name,
                },
            )
        return len(records)

    def list_region_licenses(self, region_code: str) -> list[LicenseInfo]:
        """지역 공공 코스 정보의 출처 · 이용 조건(중복 없이, 이용 조건 번호 · 기관 순)."""
        rows = self._rows(
            "SELECT DISTINCT kogl_type, agency_name, dataset_name, is_modified FROM public_trail_info "
            "WHERE region_code = :r ORDER BY kogl_type, agency_name, dataset_name",
            {"r": region_code},
        )
        return [LicenseInfo(r["kogl_type"], r["agency_name"], r["dataset_name"], bool(r["is_modified"])) for r in rows]
