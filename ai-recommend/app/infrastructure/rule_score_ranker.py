"""RankingPort 구현(규칙 점수 순위, LLM 사용 안 함)."""
from app.application.models import RankingWeights
from app.application.ports import RankingPort
from app.domain.entities import CourseCandidate, CoupleInput, RankingInput, ScoredCourse
from app.domain.enums import WeatherBand

# 가중치 사전의 특성 이름(설정 표 ranking.weights). 값이 없으면 0으로 봐 점수에 넣지 않음
_COMFORT_FEATURES = ("distance", "walk_minutes", "shelter_interval", "ascent", "stairs")
_CONTEXT_FEATURES = ("liked", "completed", "weather_shelter")


def _within_limit(value: float | None, limit: float) -> float:
    """값이 단계 한도의 2배에 가까울수록 0, 0에 가까울수록 1. 값 · 한도가 없으면 0."""
    if value is None or limit <= 0:
        return 0.0
    return max(0.0, 1.0 - float(value) / (2.0 * limit))


class RuleScoreRanker(RankingPort):
    """코스 서비스 안전 필터를 통과한 후보 안에서 순서만 정함.

    점수 = Σ(가중치 × 특성 0 ~ 1) / Σ 가중치, 소수 넷째 자리 반올림. 같은 점수면 코스 번호 순(결정적).
    특성: 약한 쪽 단계 한도 대비 거리 · 걷는 시간 · 쉼터 간격, 오르막 · 계단 정도, 좋아요 · 끝까지 걸은 이력,
    날씨가 선선하지 않을 때 쉼터 간격.
    """

    def __init__(self, version: str = "rule-score-v1") -> None:
        self.version = version

    def rank(self, ranking_input: RankingInput, weights: RankingWeights) -> list[ScoredCourse]:
        """후보마다 점수를 매겨 내림차순으로 반환함. 후보 0개면 빈 목록."""
        scored = []
        for candidate in ranking_input.candidates:
            comfort = self._comfort_score(candidate, ranking_input.couple, weights)
            context = self._context_score(candidate, ranking_input, weights)
            total_weight = sum(weights.weights.get(name, 0.0) for name in (*_COMFORT_FEATURES, *_CONTEXT_FEATURES))
            score = (comfort + context) / total_weight if total_weight > 0 else 0.0
            scored.append(ScoredCourse(course_id=candidate.course_id, score=round(min(1.0, max(0.0, score)), 4)))
        return sorted(scored, key=self._tie_break_key)

    def model_name(self) -> str:
        """순위 구현 이름 · 판."""
        return self.version

    def _comfort_score(self, candidate: CourseCandidate, couple: CoupleInput, weights: RankingWeights) -> float:
        """약한 쪽 단계 한도 대비 편안함 가중합(정규화 전)."""
        table = weights.weights
        stage = couple.weaker_fitness_level

        def limit(name: str) -> float:
            return table.get(f"limit.{stage}.{name}", 0.0)

        def slope(level: str | None) -> float:
            return table.get(f"slope.{level or 'UNCONFIRMED'}", 0.0)

        features = {
            "distance": _within_limit(candidate.distance_km, limit("distance_km")),
            "walk_minutes": _within_limit(candidate.standard_walk_minutes, limit("walk_minutes")),
            "shelter_interval": _within_limit(candidate.average_shelter_interval_minutes,
                                              limit("shelter_interval_minutes")),
            "ascent": slope(candidate.ascent_level),
            "stairs": slope(candidate.stair_level),
        }
        return sum(table.get(name, 0.0) * value for name, value in features.items())

    def _context_score(self, candidate: CourseCandidate, ranking_input: RankingInput,
                       weights: RankingWeights) -> float:
        """걷기 이력 · 날씨 가중합(정규화 전)."""
        table = weights.weights
        records = [record for record in ranking_input.history if record.course_id == candidate.course_id]
        liked = 1.0 if any(record.liked for record in records) else 0.0
        completed = 1.0 if any(record.completed_to_end for record in records) else 0.0
        weather = 0.0
        if ranking_input.weather_band is not WeatherBand.MILD:
            weather = _within_limit(candidate.average_shelter_interval_minutes,
                                    table.get(f"limit.{ranking_input.couple.weaker_fitness_level}"
                                              ".shelter_interval_minutes", 0.0))
        return (table.get("liked", 0.0) * liked + table.get("completed", 0.0) * completed
                + table.get("weather_shelter", 0.0) * weather)

    @staticmethod
    def _tie_break_key(item: ScoredCourse) -> tuple[float, str]:
        """점수 내림차순, 같으면 코스 번호 오름차순."""
        return (-item.score, item.course_id)
