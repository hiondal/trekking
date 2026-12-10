"""AI 추천 도메인 값 객체 · 엔티티. 표준 라이브러리만 사용하며 부부 식별은 가명 번호만 담음(NFR-C08)."""
from dataclasses import dataclass, field
from datetime import date, datetime

from app.domain.enums import Season, SentenceType, TemplateReason, WeatherBand

# 날씨 구간 · 계절 한글 라벨(ai-service-design.md 4.1 변수 정의표). LLM 재료와 조회문에만 씀
WEATHER_LABELS: dict[WeatherBand, str] = {
    WeatherBand.MILD: "선선한 날",
    WeatherBand.HOT: "더운 날",
    WeatherBand.COLD: "추운 날",
    WeatherBand.RAINY: "비 오는 날",
    WeatherBand.WINDY: "바람 부는 날",
}
SEASON_LABELS: dict[Season, str] = {
    Season.SPRING: "봄",
    Season.SUMMER: "여름",
    Season.AUTUMN: "가을",
    Season.WINTER: "겨울",
}


@dataclass(frozen=True)
class SentenceKey:
    """이유 문장 조합 키(코스 · 날씨 구간 · 추천 기준 단계 · 계절). 부부 정보 없음."""

    course_id: str
    weather_band: WeatherBand
    stage: int  # 약한 쪽 체력 단계 1 ~ 3. 조합을 나누는 열쇠로만 쓰고 LLM에 보내지 않음
    season: Season


@dataclass(frozen=True)
class InputVersion:
    """재계산 멱등 키를 이루는 입력 판 묶음(결정 ③). E-7 input_version과 같은 값임."""

    profile_version: int
    candidate_version: int
    weather_band_at: datetime
    history_version: int


@dataclass(frozen=True)
class CoupleInput:
    """부부 순위 입력. 이름 · 전화번호 · 위치 없이 가명 번호와 약한 쪽 단계만 담음."""

    pseudonym_id: str
    weaker_fitness_level: int  # 1 ~ 3(LOW 1 · MEDIUM 2 · HIGH 3)
    age_band: str
    region_code: str | None
    consent_version: int
    profile_version: int
    history_version: int = 0


@dataclass(frozen=True)
class CourseCandidate:
    """코스 서비스 안전 필터를 통과한 후보 코스(E-3) 재료."""

    course_id: str
    distance_km: float | None
    standard_walk_minutes: int | None
    ascent_level: str | None
    stair_level: str | None
    shelter_count: int
    average_shelter_interval_minutes: float | None
    max_shelter_interval_minutes: int | None
    last_checked_date: date | None
    facility_names: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class WalkRecord:
    """걷기 이력 한 건(E-5 마침 · E-6 좋아요). 좌표 없음."""

    outing_id: str
    pseudonym_id: str
    course_id: str
    completed_to_end: bool | None
    rest_count: int | None
    liked: bool


@dataclass(frozen=True)
class RankingInput:
    """순위 계산 입력. 꺼낸 시점의 현재 입력으로 만듦(작업에 판을 싣지 않음)."""

    couple: CoupleInput
    region_code: str
    candidates: list[CourseCandidate]
    weather_band: WeatherBand
    season: Season
    history: list[WalkRecord]
    input_version: InputVersion


@dataclass(frozen=True)
class ScoredCourse:
    """순위 구현이 매긴 코스 점수(0 ~ 1)."""

    course_id: str
    score: float


@dataclass(frozen=True)
class RankedCourse:
    """결과 안 순위 한 줄(E-7 rankings 원소)."""

    rank: int
    course_id: str
    score: float
    sentence_key: SentenceKey
    sentence_type: SentenceType


@dataclass(frozen=True)
class Recommendation:
    """부부 · 지역별 순위 결과."""

    pseudonym_id: str
    region_code: str
    rankings: list[RankedCourse]
    computed_at: datetime
    input_version: InputVersion
    weight_version: str


def _number_forms(value: float) -> set[str]:
    """수치 하나가 문장에 쓰일 수 있는 아라비아 숫자 표기(정수형이면 '3'과 '3.0' 모두)를 반환함."""
    forms = {f"{value:g}"}
    if float(value).is_integer():
        forms.add(str(int(value)))
        forms.add(f"{value:.1f}")
    else:
        forms.add(f"{value:.1f}")
        forms.add(f"{value:.2f}".rstrip("0"))
    return forms


@dataclass(frozen=True)
class SentenceMaterial:
    """LLM에 보내는 재료(허용 목록 8칸만). 부부 정보 · 단계 숫자 · 시설 고유 이름 칸이 없음(NFR-C08)."""

    distance_km: float | None
    standard_walk_minutes: int | None
    shelter_count: int
    average_shelter_interval_minutes: float | None
    last_checked_date: date | None
    weather_band: WeatherBand
    season: Season
    emphasis: list[str]

    def to_payload(self) -> dict[str, object]:
        """사용자 지시문 <material>에 채울 값. 없는 수치는 '미확인'으로 표시함."""
        def shown(value: object) -> object:
            return "미확인" if value is None else value

        return {
            "distance_km": shown(self.distance_km),
            "standard_walk_minutes": shown(self.standard_walk_minutes),
            "shelter_count": self.shelter_count,
            "average_shelter_interval_minutes": shown(self.average_shelter_interval_minutes),
            "last_checked_date": shown(self.last_checked_date.isoformat() if self.last_checked_date else None),
            "weather_band_label": WEATHER_LABELS[self.weather_band],
            "season_label": SEASON_LABELS[self.season],
            "emphasis": ", ".join(self.emphasis),
        }

    def numbers(self) -> set[str]:
        """문장에 써도 되는 숫자 표기 모음(재료 수치 + 확인 날짜의 연 · 월 · 일)."""
        allowed: set[str] = set()
        for value in (self.distance_km, self.standard_walk_minutes, self.average_shelter_interval_minutes):
            if value is not None:
                allowed |= _number_forms(float(value))
        allowed |= _number_forms(float(self.shelter_count))
        if self.last_checked_date is not None:
            checked = self.last_checked_date
            allowed |= {str(checked.year), str(checked.month), str(checked.day), f"{checked.month:02d}",
                        f"{checked.day:02d}"}
        return allowed


@dataclass
class ReasonSentence:
    """조합 키별 이유 문장 또는 문장 틀 표시. 버린 문장 본문은 담지 않음."""

    sentence_key: SentenceKey
    sentence: str | None
    sentence_type: SentenceType
    template_reason: TemplateReason | None
    input_fingerprint: str
    generated_at: datetime
    evidence_chunk_id: str | None = None
    evidence_quote: str | None = None
    evidence_source: str | None = None
    evidence_fingerprint: str | None = None
    rag_generation: str | None = None
    prompt_version: str | None = None


@dataclass(frozen=True)
class SentenceCheckResult:
    """출력 검사 결과. 탈락이면 첫 탈락 사유를 담음."""

    passed: bool
    reason: TemplateReason | None = None


@dataclass(frozen=True)
class RagQuery:
    """RAG 조회문. 역할 · 코스 번호는 서버가 넣은 값임(LLM · 문서 글에서 읽지 않음)."""

    course_id: str
    text: str
    role: str = "ai-worker"


@dataclass
class RetrievedChunk:
    """검색 결과 청크. Vector · BM25 · 융합이 같은 모양을 씀."""

    chunk_id: str
    text: str
    metadata: dict[str, str | int | float | bool]
    score: float
    rank: int = 0
    found_in: list[str] = field(default_factory=list)
    rag_generation: str = ""

    def source_label(self) -> str:
        """출처 표시(attribution + 수집일, NFR-D01). 200자 칸에 맞게 자름."""
        attribution = str(self.metadata.get("attribution") or self.metadata.get("source") or "")
        collected = str(self.metadata.get("collected_at") or "")
        label = f"{attribution} ({collected})" if collected else attribution
        return label[:200]
