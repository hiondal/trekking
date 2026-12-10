"""SentenceRepositoryPort 구현(reason_sentence · course_candidate · region_weather_band 읽기)."""
from typing import Any

from sqlalchemy import bindparam, text

from app.application.models import SentenceLookup, SentenceStatsMetrics
from app.application.ports import SentenceRepositoryPort
from app.domain.entities import CourseCandidate, ReasonSentence, SentenceKey
from app.domain.enums import Season, SentenceStatus, SentenceType, TemplateReason, WeatherBand
from app.domain.recommend_rules import STAGES
from app.infrastructure.mariadb_recommend_repository import candidate_from_row
from app.infrastructure.mariadb_unit_of_work import SessionFactory, to_db_time

# 지역 후보 코스 × 그 지역 현재 날씨 구간 · 계절(날씨 구간을 받은 지역만)
_CURRENT_COMBOS = ("SELECT DISTINCT cc.course_id, rwb.weather_band, rwb.season FROM course_candidate cc"
                   " JOIN region_weather_band rwb ON rwb.region_code = cc.region_code"
                   " WHERE rwb.weather_band IS NOT NULL")


def _expand(rows: Any) -> list[SentenceKey]:
    """(코스, 날씨 구간, 계절) 조합에 단계 1 ~ 3을 곱해 조합 키 목록을 만듦."""
    keys = []
    for row in rows:
        for stage in STAGES:
            keys.append(SentenceKey(course_id=row.course_id, weather_band=WeatherBand(row.weather_band), stage=stage,
                                    season=Season(row.season)))
    return sorted(keys, key=lambda key: (key.course_id, key.weather_band, key.season, key.stage))


class MariaDbSentenceRepository(SentenceRepositoryPort):
    """조합 키 단위 문장 저장소. 부부 정보를 다루지 않음. save만 쓰기."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def get_status(self, key: SentenceKey) -> SentenceLookup:
        """저장 상태(AI_READY · TEMPLATE_MARKED · MISSING) + 저장 지문 · 지시문 판."""
        with self._session_factory() as conn:
            row = conn.execute(text(
                "SELECT sentence_type, input_fingerprint, prompt_version FROM reason_sentence"
                " WHERE course_id = :c AND weather_band = :w AND stage = :s AND season = :se"),
                {"c": key.course_id, "w": key.weather_band.value, "s": key.stage, "se": key.season.value}).first()
        if row is None:
            return SentenceLookup(status=SentenceStatus.MISSING)
        status = SentenceStatus.AI_READY if row.sentence_type == "AI" else SentenceStatus.TEMPLATE_MARKED
        return SentenceLookup(status=status, stored_fingerprint=row.input_fingerprint,
                              stored_prompt_version=row.prompt_version)

    def find_keys_to_regenerate(self, region_code: str) -> list[SentenceKey]:
        """지역 후보 × 현재 날씨 구간 × 단계 1 ~ 3 × 계절 키."""
        with self._session_factory() as conn:
            rows = conn.execute(text(_CURRENT_COMBOS + " AND cc.region_code = :r"), {"r": region_code}).all()
        return _expand(rows)

    def find_missing_keys(self, region_code: str, weather_band: WeatherBand, season: Season) -> list[SentenceKey]:
        """새 날씨 구간 조합 중 저장 문장이 없는 키."""
        with self._session_factory() as conn:
            courses = [row.course_id for row in conn.execute(text(
                "SELECT course_id FROM course_candidate WHERE region_code = :r ORDER BY course_id"),
                {"r": region_code})]
            existing = {(row.course_id, row.stage) for row in conn.execute(text(
                "SELECT course_id, stage FROM reason_sentence WHERE weather_band = :w AND season = :s"),
                {"w": weather_band.value, "s": season.value})}
        return [SentenceKey(course_id=course, weather_band=weather_band, stage=stage, season=season)
                for course in courses for stage in STAGES if (course, stage) not in existing]

    def load_course_material(self, course_id: str) -> CourseCandidate | None:
        """후보 표의 가장 최근 코스 재료."""
        with self._session_factory() as conn:
            row = conn.execute(text("SELECT * FROM course_candidate WHERE course_id = :c"
                                    " ORDER BY received_at DESC LIMIT 1"), {"c": course_id}).first()
        return None if row is None else candidate_from_row(row)

    def save(self, sentence: ReasonSentence) -> None:
        """조합 키로 저장 · 갱신. 문장 표에는 AI · TEMPLATE만 저장함(비교 묶음 틀은 부부별이라 저장 안 함)."""
        if sentence.sentence_type is SentenceType.COMPARISON_TEMPLATE:
            raise ValueError("COMPARISON_TEMPLATE은 문장 표에 저장하지 않음")
        key = sentence.sentence_key
        with self._session_factory() as conn:
            conn.execute(text(
                "INSERT INTO reason_sentence (course_id, weather_band, stage, season, sentence, sentence_type,"
                " template_reason, input_fingerprint, evidence_chunk_id, evidence_quote, evidence_source,"
                " evidence_fingerprint, rag_generation, prompt_version, generated_at)"
                " VALUES (:c, :w, :s, :se, :txt, :t, :tr, :fp, :ec, :eq, :es, :ef, :rg, :pv, :at)"
                " ON DUPLICATE KEY UPDATE sentence = VALUES(sentence), sentence_type = VALUES(sentence_type),"
                " template_reason = VALUES(template_reason), input_fingerprint = VALUES(input_fingerprint),"
                " evidence_chunk_id = VALUES(evidence_chunk_id), evidence_quote = VALUES(evidence_quote),"
                " evidence_source = VALUES(evidence_source), evidence_fingerprint = VALUES(evidence_fingerprint),"
                " rag_generation = VALUES(rag_generation), prompt_version = VALUES(prompt_version),"
                " generated_at = VALUES(generated_at)"),
                {"c": key.course_id, "w": key.weather_band.value, "s": key.stage, "se": key.season.value,
                 "txt": sentence.sentence, "t": sentence.sentence_type.value,
                 "tr": sentence.template_reason.value if sentence.template_reason else None,
                 "fp": sentence.input_fingerprint, "ec": sentence.evidence_chunk_id, "eq": sentence.evidence_quote,
                 "es": sentence.evidence_source, "ef": sentence.evidence_fingerprint, "rg": sentence.rag_generation,
                 "pv": sentence.prompt_version, "at": to_db_time(sentence.generated_at)})

    def list_retry_keys(self, reasons: frozenset[TemplateReason]) -> list[SentenceKey]:
        """주어진 틀 사유로 저장된 조합 키."""
        if not reasons:
            return []
        statement = text("SELECT course_id, weather_band, stage, season FROM reason_sentence"
                         " WHERE sentence_type = 'TEMPLATE' AND template_reason IN :reasons"
                         " ORDER BY course_id, weather_band, season, stage").bindparams(
            bindparam("reasons", expanding=True))
        with self._session_factory() as conn:
            rows = conn.execute(statement, {"reasons": sorted(reason.value for reason in reasons)}).all()
        return [SentenceKey(course_id=row.course_id, weather_band=WeatherBand(row.weather_band), stage=row.stage,
                            season=Season(row.season)) for row in rows]

    def find_keys_for_rag_refresh(self, course_ids: list[str], include_all: bool) -> list[SentenceKey]:
        """색인 게시 뒤 다시 볼 키(현재 날씨 구간 × 단계 1 ~ 3 × 계절)."""
        with self._session_factory() as conn:
            if include_all:
                rows = conn.execute(text(_CURRENT_COMBOS)).all()
            elif course_ids:
                statement = text(_CURRENT_COMBOS + " AND cc.course_id IN :ids").bindparams(
                    bindparam("ids", expanding=True))
                rows = conn.execute(statement, {"ids": sorted(set(course_ids))}).all()
            else:
                rows = []
        return _expand(rows)

    def collect_stats(self) -> SentenceStatsMetrics:
        """종류 · 사유별 건수와 틀 대체 비율."""
        with self._session_factory() as conn:
            rows = conn.execute(text("SELECT sentence_type, template_reason, COUNT(*) AS n FROM reason_sentence"
                                     " GROUP BY sentence_type, template_reason")).all()
        ai_count = sum(row.n for row in rows if row.sentence_type == "AI")
        template_count = sum(row.n for row in rows if row.sentence_type == "TEMPLATE")
        reasons = {row.template_reason: int(row.n) for row in rows if row.template_reason}
        total = ai_count + template_count
        return SentenceStatsMetrics(total_count=total, ai_count=ai_count, template_count=template_count,
                                    fallback_ratio=(template_count / total) if total else 0.0,
                                    reuse_hit_ratio=None, template_reason_counts=reasons)
