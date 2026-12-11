"""RAG 원본 문서 로드 · 정제 · 가명처리(ai-service-design.md 6.1 인덱싱 파이프라인 로드 · 정제 단계).

로더: JSON은 지정 서술 칸만, Markdown · 텍스트는 그대로, PDF는 pdfplumber(MIT, OCR 없음).
정제: 반복 머리말 · 꼬리말, 쪽 번호 줄, 사진 캡션 · 사진 저작권 줄, 제어문자 · 연속 공백.
가명처리: 전화 · 이메일 · 확인자 이름 → 유형 토큰(관계 유지가 필요 없어 가명 ID는 쓰지 않음).
"""
import html
import json
import re
from collections import Counter
from pathlib import Path

import pdfplumber


class RagSourceError(Exception):
    """원본 문서를 색인할 수 없음(텍스트 없음 · OCR 필요 · 형식 오류). 인덱서가 색인 실패로 바꿈."""


_PAGE_NO = re.compile(r"^\s*(?:-\s*\d+\s*-|\d+\s*/\s*\d+|p\.\s*\d+|\d+)\s*$", re.IGNORECASE)
# 사진 캡션 · 사진 저작권 줄(S07 정책뉴스 사진은 연합뉴스 저작물이라 본문에서 뺌)
_CAPTION = re.compile(r"^\s*(?:\[?사진\]?\s*[:=\-]|\(?사진\s*=|ⓒ|©|사진\s*제공|<사진|※\s*사진)")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TAG = re.compile(r"<[^>]+>")
_PII: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[이메일]"),
    (re.compile(r"(?<!\d)0\d{1,2}[-.\s]?\d{3,4}[-.\s]?\d{4}(?!\d)"), "[전화번호]"),
]
# 운영 메모의 확인자 이름: '확인자: 홍길동' · '확인자 홍길동' 꼴의 이름 부분만 바꿈
_CHECKER = re.compile(r"(확인자|작성자|담당자)(\s*[:：]?\s*)[가-힣A-Za-z]{2,10}")


def load_pages(path: Path) -> list[tuple[int, str]]:
    """(쪽 번호, 본문) 목록. PDF는 쪽마다, 텍스트 · Markdown은 1쪽.

    예외: 읽을 수 없는 형식이거나 추출 텍스트가 전혀 없으면 RagSourceError(OCR 필요 포함).
    """
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with pdfplumber.open(path) as pdf:
            pages = [(number, page.extract_text() or "") for number, page in enumerate(pdf.pages, start=1)]
    elif suffix in (".md", ".txt"):
        pages = [(1, path.read_text(encoding="utf-8"))]
    else:
        raise RagSourceError(f"{path.name}: 지원하지 않는 형식({suffix})")
    if not any(text.strip() for _, text in pages):
        raise RagSourceError(f"{path.name}: 추출된 텍스트 없음(OCR 필요)")
    return pages


def load_json_fields(path: Path, fields: list[str]) -> list[tuple[str, str]]:
    """JSON 원문에서 지정 서술 칸만 (칸 이름, 글) 목록으로 꺼냄. HTML 태그 · 문자 참조는 글로 바꿈.

    예외: JSON이 아니거나 지정 칸에 글이 하나도 없으면 RagSourceError.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise RagSourceError(f"{path.name}: JSON 형식 오류") from error
    if not isinstance(data, dict):
        raise RagSourceError(f"{path.name}: JSON 객체가 아님")
    sections = []
    for name in fields:
        raw = data.get(name)
        if isinstance(raw, str) and raw.strip():
            text = html.unescape(_TAG.sub("\n", raw.replace("<br>", "\n").replace("<br/>", "\n")))
            sections.append((name, text))
    if not sections:
        raise RagSourceError(f"{path.name}: 서술 칸({', '.join(fields)})에 글이 없음")
    return sections


def clean_text(text: str) -> str:
    """제어문자 · 줄 끝 공백 · 3줄 이상 빈 줄 · 사진 캡션 줄을 정리함(제목 · 조항 · 문단 구분은 보존)."""
    text = _CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " "))
    lines = [re.sub(r"[  ]{2,}", " ", line).rstrip() for line in text.split("\n")]
    lines = [line for line in lines if not _CAPTION.match(line)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def remove_headers_footers(pages: list[tuple[int, str]], edge_lines: int = 2) -> list[tuple[int, str]]:
    """여러 쪽 맨 위 · 맨 아래 줄에 반복되는 문구(숫자는 무시하고 비교)와 쪽 번호 줄을 지움."""
    def shape(line: str) -> str:
        return re.sub(r"\d+", "#", line.strip())

    counts: Counter[str] = Counter()
    for _, text in pages:
        lines = [line for line in text.splitlines() if line.strip()]
        counts.update({shape(line) for line in lines[:edge_lines] + lines[-edge_lines:]})
    repeated = {key for key, count in counts.items() if len(pages) > 1 and count >= max(2, len(pages) * 0.6)}
    cleaned = []
    for number, text in pages:
        lines = text.splitlines()
        filled = [index for index, line in enumerate(lines) if line.strip()]
        edges = set(filled[:edge_lines] + filled[-edge_lines:])  # 지우는 곳은 쪽의 위 · 아래 가장자리 줄뿐
        kept = [line for index, line in enumerate(lines)
                if not (index in edges and (shape(line) in repeated or _PAGE_NO.match(line)))]
        cleaned.append((number, "\n".join(kept)))
    return cleaned


def pseudonymize(text: str) -> str:
    """이메일 · 전화번호 · 확인자 이름을 유형 토큰으로 바꿈."""
    for pattern, token in _PII:
        text = pattern.sub(token, text)
    return _CHECKER.sub(lambda match: f"{match.group(1)}{match.group(2)}[확인자]", text)
