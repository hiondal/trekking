"""구분자 우선순위 청킹(ai-service-design.md 6.1 청킹 결정값).

1순위 경계(코스 서술 칸 · 길 문단 · 안전 조항 · 운영 확인 항목)는 넘지 않고, 그 안에서
문단 → 줄 → 문장(다. ) → 공백 순으로 토큰 크기(cl100k_base 근사) · 중첩에 맞춰 나눔.
"""
import bisect
import hashlib
import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass(frozen=True)
class Section:
    """1순위 경계로 자른 구간(제목 · 시작 쪽 · 끝 쪽 · 글)."""

    title: str
    page: int
    page_end: int
    text: str


def build_splitter(chunk_size: int, overlap: int) -> RecursiveCharacterTextSplitter:
    """2순위 이하 구분자 분할기. 크기 · 중첩은 토큰 단위."""
    return RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        encoding_name="cl100k_base", chunk_size=chunk_size, chunk_overlap=overlap,
        separators=["\n\n", "\n", "다. ", ". ", " ", ""], add_start_index=True)


def split_sections(pages: list[tuple[int, str]], hard_boundary: str) -> list[Section]:
    """쪽 글을 이어 붙인 뒤 hard_boundary 정규식이 시작하는 줄마다 구간을 끊음. 쪽 번호는 위치로 계산함."""
    text, page_starts, page_numbers = "", [], []
    for number, page_text in pages:
        page_starts.append(len(text))
        page_numbers.append(number)
        text += page_text.strip() + "\n\n"

    def page_at(offset: int) -> int:
        return page_numbers[max(0, bisect.bisect_right(page_starts, offset) - 1)]

    starts = sorted({0, *[match.start() for match in re.finditer(hard_boundary, text, re.MULTILINE)]})
    sections = []
    for start, end in zip(starts, [*starts[1:], len(text)], strict=True):
        body = text[start:end].strip()
        if not body:
            continue
        title = body.splitlines()[0].strip()[:80]
        sections.append(Section(title=title, page=page_at(start), page_end=page_at(max(start, end - 1)), text=body))
    return sections


def chunk_sections(doc_key: str, sections: list[Section], base_metadata: dict[str, str | int | float | bool],
                   splitter: RecursiveCharacterTextSplitter) -> list[dict[str, object]]:
    """구간마다 크기 · 중첩으로 나눠 청크 목록을 만듦.

    청크 ID = '{문서 키}:{구간 번호 3자리}:{본문 해시 앞 8자}'(재실행해도 같은 값).
    메타데이터 = 문서 공통값 상속 + section · page · page_end · text_hash 계산값.
    """
    chunks: list[dict[str, object]] = []
    for section_no, section in enumerate(sections, start=1):
        for piece in splitter.create_documents([section.text]):
            body = piece.page_content.strip()
            if not body:
                continue
            text_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()
            chunks.append({
                "chunk_id": f"{doc_key}:{section_no:03d}:{text_hash[:8]}",
                "text": body,
                "metadata": {**base_metadata, "section": section.title, "page": section.page,
                             "page_end": section.page_end, "text_hash": text_hash},
            })
    return chunks
