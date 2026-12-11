"""RAG 권한 · 범위 · 라이선스 · 조회문 · 융합 · 인용 검증 규칙(RAG 참조 7.1 대응). 같은 입력이면 같은 결과."""
import hashlib

from app.domain.entities import SEASON_LABELS, WEATHER_LABELS, RagQuery, RetrievedChunk, SentenceMaterial
from app.domain.enums import DocType, Season, WeatherBand

COMMON_SCOPE = "common"  # 모든 코스가 함께 쓰는 공통 안전 안내 범위 키

# 역할별 열람 등급. ai-worker(이유 문장 작업자)는 공개 문서 + 운영자 메모(internal)까지 봄. 부부별 문서가 없어 소유자 필드 없음
ROLE_LEVELS: dict[str, frozenset[str]] = {"ai-worker": frozenset({"public", "internal"})}

# 색인 허용 라이선스: 공공누리 0 · 1유형 · AI유형 · 이용허락범위 제한 없음 · 자체 저작물(원천 검토 9절 4)
INDEXABLE_LICENSES: frozenset[str] = frozenset({
    "KOGL-Type0",
    "KOGL-Type1",
    "KOGL-Type1-text-only",
    "KOGL-AI",
    "KR-PUBLIC-DATA-UNRESTRICTED",
    "SELF-AUTHORED",
})

QUOTE_MIN_LENGTH = 20  # 인용문 최소 글자 수(지시문 규칙 9 · reason_sentence.evidence_quote CHECK)
QUOTE_MAX_LENGTH = 80  # 인용문 최대 글자 수


def is_license_indexable(license_code: str | None) -> bool:
    """허용 라이선스만 색인함. 3 · 4유형 · 미확인(None)은 재서술이 '변경'에 해당할 소지가 있어 제외."""
    return license_code is not None and license_code in INDEXABLE_LICENSES


def scope_key(doc_type: DocType, course_id: str | None, route_key: str | None) -> str:
    """문서의 범위 키: 코스 소개 · 운영 메모 = 코스 번호, 길 소개 = 'route:{길 키}', 안전 안내 = 'common'.

    예외: 코스 · 길 문서에 필요한 번호가 없으면 ValueError를 발생시킴(sources.yaml 기록 누락).
    """
    if doc_type is DocType.SAFETY_GUIDE:
        return COMMON_SCOPE
    if doc_type is DocType.ROUTE_INTRO:
        if not route_key:
            raise ValueError("route_intro 문서에 route_key가 없음")
        return f"route:{route_key}"
    if not course_id:
        raise ValueError(f"{doc_type.value} 문서에 course_id가 없음")
    return course_id


def scope_keys_for_course(course_id: str, route_keys: list[str]) -> list[str]:
    """한 코스가 볼 수 있는 범위 키 목록(자기 코스 + 속한 길 + 공통)."""
    keys = [course_id, *[f"route:{route}" for route in sorted(set(route_keys))], COMMON_SCOPE]
    return list(dict.fromkeys(keys))


def is_chunk_allowed(metadata: dict[str, str | int | float | bool], role: str, scope_keys: list[str]) -> bool:
    """열람 등급이 역할 안이고, 범위 키가 그 코스 범위 안인 청크만 허용함(Vector where · BM25 마스크 공용)."""
    level = metadata.get("access_level")
    if level not in ROLE_LEVELS.get(role, frozenset()):
        return False
    return metadata.get("scope_key") in scope_keys


def query_text(season: Season, weather_band: WeatherBand, emphasis: list[str]) -> str:
    """조회문 '{계절} {날씨 구간} 걷기 {앞세울 낱말} 쉬어 가기 좋은 길'(같은 입력이면 같은 글)."""
    words = " ".join(emphasis)
    text = f"{SEASON_LABELS[season]} {WEATHER_LABELS[weather_band]} 걷기 {words} 쉬어 가기 좋은 길"
    return " ".join(text.split())


def build_query(material: SentenceMaterial, course_id: str) -> RagQuery:
    """조합 재료로 조회문을 만듦. 단계 · 부부 정보는 넣지 않음."""
    return RagQuery(course_id=course_id, text=query_text(material.season, material.weather_band,
                                                         list(material.emphasis)))


def _normalize(hits: list[RetrievedChunk]) -> dict[str, float]:
    """검색별 최소-최대 정규화. 점수가 모두 같으면 1.0으로 봄."""
    if not hits:
        return {}
    scores = [hit.score for hit in hits]
    low, high = min(scores), max(scores)
    if high == low:
        return {hit.chunk_id: 1.0 for hit in hits}
    return {hit.chunk_id: (hit.score - low) / (high - low) for hit in hits}


def _merge(lists: dict[str, list[RetrievedChunk]]) -> dict[str, RetrievedChunk]:
    """여러 검색 결과를 청크 번호로 합치고, 어느 검색에서 나왔는지 기록함."""
    merged: dict[str, RetrievedChunk] = {}
    for source, hits in lists.items():
        for hit in hits:
            item = merged.setdefault(hit.chunk_id, RetrievedChunk(
                chunk_id=hit.chunk_id, text=hit.text, metadata=hit.metadata, score=0.0,
                rag_generation=hit.rag_generation))
            item.found_in.append(source)
    return merged


def fuse_weighted(vector_hits: list[RetrievedChunk], bm25_hits: list[RetrievedChunk], vector_weight: float,
                  bm25_weight: float) -> list[RetrievedChunk]:
    """검색별 0 ~ 1 정규화 뒤 가중합(기본 0.6 : 0.4). 한쪽에만 나온 청크는 없는 쪽을 0점으로 봄.

    반환값: 융합 점수 내림차순(같으면 청크 번호 순), rank는 1부터.
    """
    vector_norm, bm25_norm = _normalize(vector_hits), _normalize(bm25_hits)
    merged = _merge({"vector": vector_hits, "bm25": bm25_hits})
    scores = {cid: vector_weight * vector_norm.get(cid, 0.0) + bm25_weight * bm25_norm.get(cid, 0.0)
              for cid in merged}
    ordered = sorted(merged.values(), key=lambda item: (-scores[item.chunk_id], item.chunk_id))
    for rank, item in enumerate(ordered, start=1):
        item.score, item.rank = scores[item.chunk_id], rank
    return ordered


def compact_text(text: str) -> str:
    """공백 · 줄바꿈을 모두 지움. 줄바꿈 위치 차이로 인용 대조가 실패하지 않게 함."""
    return "".join(text.split())


def verify_citation(chunk_id: str, quote: str, evidence: dict[str, str]) -> list[str]:
    """문장 인용이 이번 근거 청크 본문에 글자 그대로 있는지 대조함.

    반환값: 실패 사유 목록. 빈 목록이면 통과임(LLM 재작성 피드백으로 그대로 씀).
    """
    cited = (chunk_id or "").strip()
    if not cited:
        return ["chunk_id가 비어 있음"]
    if cited not in evidence:
        return [f"chunk_id {cited}는 이번 근거에 없음"]
    stripped = (quote or "").strip()
    if not stripped:
        return ["인용문이 비어 있음"]
    failures = []
    if not QUOTE_MIN_LENGTH <= len(stripped) <= QUOTE_MAX_LENGTH:
        failures.append(f"인용문 길이 {len(stripped)}자(20 ~ 80자여야 함)")
    if compact_text(stripped) not in compact_text(evidence[cited]):
        failures.append(f"인용문이 청크 {cited} 본문에 그대로 없음")
    return failures


def is_course_scoped(chunk: RetrievedChunk) -> bool:
    """그 코스(코스 소개 · 운영 메모) 또는 그 길(길 소개) 근거인지. 공통 안전 안내(common)는 아님."""
    scope = chunk.metadata.get("scope_key")
    return bool(scope) and scope != COMMON_SCOPE


def prioritize_evidence(chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """출처 우선순위: 코스 · 길 근거를 앞에, 공통 안전 안내를 뒤에 둠(각 묶음 안은 검색 순위 그대로).

    까닭(ai-service-design.md 6장 서두 · 6.2 범위 필터): 이유 문장은 '그 코스'의 이유여야 하고, 공통 안내는
    모든 코스에 같은 글이라 그 코스를 고를 까닭이 되지 못함. 검색 Top-K 집합은 바꾸지 않음(recall 평가와 같은 집합).
    """
    return [chunk for chunk in chunks if is_course_scoped(chunk)] + [
        chunk for chunk in chunks if not is_course_scoped(chunk)]


def verify_course_citation(chunk_id: str, evidence: list[RetrievedChunk]) -> list[str]:
    """인용 검증 추가 규칙: 근거에 코스 · 길 청크가 있으면 그중 하나를 인용해야 함(공통 안내만 인용하면 실패).

    반환값: 실패 사유 목록(재작성 피드백으로 씀). 근거에 코스 청크가 없으면 이 규칙은 적용하지 않음.
    """
    course_ids = [chunk.chunk_id for chunk in evidence if is_course_scoped(chunk)]
    if not course_ids or (chunk_id or "").strip() in course_ids:
        return []
    return [f"공통 안내가 아닌 이 코스 근거 <chunk kind=\"코스\">를 인용해야 함(가능한 id: {', '.join(course_ids)})"]


def evidence_fingerprint(chunks: list[RetrievedChunk]) -> str:
    """근거 지문: 근거 청크 text_hash를 정렬해 SHA-256. 근거가 0건이어도 같은 규칙으로 계산함."""
    hashes = sorted(str(chunk.metadata.get("text_hash", "")) for chunk in chunks)
    return hashlib.sha256("\n".join(hashes).encode("utf-8")).hexdigest()
