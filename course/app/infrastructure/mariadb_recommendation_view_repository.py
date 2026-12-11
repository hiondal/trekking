"""AI 추천 결과 사본 · 이유 문장 사본 저장소(recommendation_view · recommendation_view_entry · reason_sentence 표)."""

from __future__ import annotations

from datetime import datetime

from app.application.ports import RecommendationViewPort
from app.domain.entities import RankedEntry, ReasonSentence, RecommendationView, SentenceKey
from app.domain.enums import Season, SentenceType, TemplateReason, WeatherBand
from app.infrastructure.database import SqlRepository, from_db_required, to_db


class MariaDbRecommendationViewRepository(SqlRepository, RecommendationViewPort):
    """RecommendationViewPort 구현. 늦게 온 옛 결과가 새 결과를 덮지 않도록 시각 비교를 행 잠금 안에서 함."""

    def get_view(self, pseudonym_id: str, region_code: str) -> RecommendationView | None:
        """가명 번호 · 지역의 추천 사본. 없으면 None."""
        head = self._row(
            "SELECT computed_at, candidate_version, weight_version FROM recommendation_view "
            "WHERE pseudonym_id = :p AND region_code = :r",
            {"p": pseudonym_id, "r": region_code},
        )
        if head is None:
            return None
        rows = self._rows(
            "SELECT rank_no, course_id, score, sentence_weather_band, sentence_stage, sentence_season, sentence_type "
            "FROM recommendation_view_entry WHERE pseudonym_id = :p AND region_code = :r ORDER BY rank_no",
            {"p": pseudonym_id, "r": region_code},
        )
        entries = [
            RankedEntry(
                rank=r["rank_no"],
                course_id=r["course_id"],
                score=float(r["score"]),
                sentence_key=SentenceKey(
                    r["course_id"],
                    WeatherBand(r["sentence_weather_band"]),
                    r["sentence_stage"],
                    Season(r["sentence_season"]),
                ),
                sentence_type=SentenceType(r["sentence_type"]),
            )
            for r in rows
        ]
        return RecommendationView(
            pseudonym_id,
            region_code,
            from_db_required(head["computed_at"]),
            int(head["candidate_version"]),
            head["weight_version"],
            entries,
        )

    def upsert_view_if_newer(self, view: RecommendationView) -> bool:
        """computed_at이 더 늦을 때만 사본을 교체함. 반환값: 교체했으면 True."""
        key = {"p": view.pseudonym_id, "r": view.region_code}
        current = self._row(
            "SELECT computed_at FROM recommendation_view WHERE pseudonym_id = :p AND region_code = :r FOR UPDATE", key
        )
        if current is not None and from_db_required(current["computed_at"]) >= view.computed_at:
            return False
        params = {**key, "c": to_db(view.computed_at), "v": view.candidate_version, "w": view.weight_version}
        if current is None:
            self._exec(
                "INSERT INTO recommendation_view (pseudonym_id, region_code, computed_at, candidate_version, "
                "weight_version) VALUES (:p, :r, :c, :v, :w)",
                params,
            )
        else:
            self._exec(
                "UPDATE recommendation_view SET computed_at = :c, candidate_version = :v, weight_version = :w "
                "WHERE pseudonym_id = :p AND region_code = :r",
                params,
            )
            self._exec("DELETE FROM recommendation_view_entry WHERE pseudonym_id = :p AND region_code = :r", key)
        for e in view.entries:
            self._exec(
                "INSERT INTO recommendation_view_entry (pseudonym_id, region_code, rank_no, course_id, score, "
                "sentence_weather_band, sentence_stage, sentence_season, sentence_type) "
                "VALUES (:p, :r, :rank, :c, :s, :b, :st, :se, :t)",
                {
                    **key,
                    "rank": e.rank,
                    "c": e.course_id,
                    "s": e.score,
                    "b": e.sentence_key.weather_band.value,
                    "st": e.sentence_key.stage,
                    "se": e.sentence_key.season.value,
                    "t": e.sentence_type.value,
                },
            )
        return True

    def delete_views(self, pseudonym_id: str, computed_before: datetime | None = None) -> int:
        """가명 번호의 추천 사본을 지움(순위 줄은 외래 키로 함께 지워짐). 반환값: 지운 사본 수."""
        sql = "DELETE FROM recommendation_view WHERE pseudonym_id = :p"
        params: dict[str, object] = {"p": pseudonym_id}
        if computed_before is not None:
            sql += " AND computed_at < :t"
            params["t"] = to_db(computed_before)
        return int(self._exec(sql, params).rowcount)

    def get_sentences(self, keys: list[SentenceKey]) -> dict[SentenceKey, ReasonSentence]:
        """조합 키별 이유 문장 사본. 없는 키는 빠짐."""
        found: dict[SentenceKey, ReasonSentence] = {}
        for key in dict.fromkeys(keys):
            r = self._row(
                "SELECT sentence, sentence_type, template_reason, generated_at FROM reason_sentence "
                "WHERE course_id = :c AND weather_band = :b AND stage = :st AND season = :se",
                {"c": key.course_id, "b": key.weather_band.value, "st": key.stage, "se": key.season.value},
            )
            if r is not None:
                found[key] = ReasonSentence(
                    key,
                    r["sentence"],
                    SentenceType(r["sentence_type"]),
                    TemplateReason(r["template_reason"]) if r["template_reason"] else None,
                    from_db_required(r["generated_at"]),
                )
        return found

    def upsert_sentence_if_newer(self, sentence: ReasonSentence) -> bool:
        """generated_at이 더 늦을 때만 문장을 덮어씀. 반환값: 바꿨으면 True."""
        k = sentence.key
        params = {"c": k.course_id, "b": k.weather_band.value, "st": k.stage, "se": k.season.value}
        current = self._row(
            "SELECT generated_at FROM reason_sentence WHERE course_id = :c AND weather_band = :b AND stage = :st "
            "AND season = :se FOR UPDATE",
            params,
        )
        if current is not None and from_db_required(current["generated_at"]) >= sentence.generated_at:
            return False
        values = {
            **params,
            "s": sentence.sentence,
            "t": sentence.sentence_type.value,
            "r": sentence.template_reason.value if sentence.template_reason else None,
            "g": to_db(sentence.generated_at),
        }
        if current is None:
            self._exec(
                "INSERT INTO reason_sentence (course_id, weather_band, stage, season, sentence, sentence_type, "
                "template_reason, generated_at) VALUES (:c, :b, :st, :se, :s, :t, :r, :g)",
                values,
            )
        else:
            self._exec(
                "UPDATE reason_sentence SET sentence = :s, sentence_type = :t, template_reason = :r, generated_at = :g "
                "WHERE course_id = :c AND weather_band = :b AND stage = :st AND season = :se",
                values,
            )
        return True
