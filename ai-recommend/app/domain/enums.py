"""AI 추천 도메인 열거형(날씨 구간 · 계절 · 문장 종류 · 틀 사유 · 문장 상태 · RAG 문서 유형)."""
from enum import StrEnum


class WeatherBand(StrEnum):
    """날씨 구간 코드. 코스 서비스 E-4 WeatherBand와 같은 값임."""

    MILD = "MILD"
    HOT = "HOT"
    COLD = "COLD"
    RAINY = "RAINY"
    WINDY = "WINDY"


class Season(StrEnum):
    """계절 코드(E-4)."""

    SPRING = "SPRING"
    SUMMER = "SUMMER"
    AUTUMN = "AUTUMN"
    WINTER = "WINTER"


class SentenceType(StrEnum):
    """카드 문장 종류. COMPARISON_TEMPLATE은 비교 묶음 부부용이라 문장 표에 저장하지 않음."""

    AI = "AI"
    TEMPLATE = "TEMPLATE"
    COMPARISON_TEMPLATE = "COMPARISON_TEMPLATE"


class TemplateReason(StrEnum):
    """문장 틀로 대체한 사유(NFR-COMM-080a). RAG 사유 2종(NO_EVIDENCE · CITATION_FAILED) 포함."""

    VALIDATION_LENGTH = "VALIDATION_LENGTH"
    VALIDATION_NUMBER = "VALIDATION_NUMBER"
    VALIDATION_FORBIDDEN_WORD = "VALIDATION_FORBIDDEN_WORD"
    VALIDATION_FACILITY_NAME = "VALIDATION_FACILITY_NAME"
    GENERATION_FAILED = "GENERATION_FAILED"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"
    COST_LIMIT = "COST_LIMIT"
    NO_EVIDENCE = "NO_EVIDENCE"
    CITATION_FAILED = "CITATION_FAILED"


class SentenceStatus(StrEnum):
    """조합 키의 저장 문장 상태."""

    AI_READY = "AI_READY"
    TEMPLATE_MARKED = "TEMPLATE_MARKED"
    MISSING = "MISSING"


class DocType(StrEnum):
    """RAG 원본 문서 유형(sources.yaml doc_type 값)."""

    COURSE_INTRO = "course_intro"
    ROUTE_INTRO = "route_intro"
    SAFETY_GUIDE = "safety_guide"
    OPERATOR_NOTE = "operator_note"
