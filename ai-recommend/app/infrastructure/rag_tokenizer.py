"""BM25 색인 · 조회문 공용 한국어 토큰화(Kiwi). 색인과 조회문은 반드시 같은 사전으로 만든 인스턴스를 씀."""
import re
from pathlib import Path

import yaml
from kiwipiepy import Kiwi

# 내용어 품사만 남김: 명사(일반 · 고유 · 의존 · 수사) · 외국어 · 숫자 · 한자 · 어근 · 동사 · 형용사 어간
_CONTENT_TAGS = frozenset({"NNG", "NNP", "NNB", "NR", "SL", "SN", "SH", "XR", "VV", "VA"})
# 숫자 + 단위(3.2km · 15분)는 통째로도 색인해 글자가 같은 낱말 찾기를 보완함
_WHOLE = re.compile(r"\d+(?:\.\d+)?(?:km|m|%|분|시간|곳|개|층|군데|미터|킬로미터|킬로)")


def _key(word: str) -> str:
    """공백을 지운 소문자 표기(사전 비교용)."""
    return "".join(word.split()).lower()


def load_dictionary(path: Path) -> list[str]:
    """사용자 사전(dictionary.yaml의 proper_nouns 목록)을 읽음. 파일이 없으면 빈 목록."""
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [str(word) for word in data.get("proper_nouns", []) if str(word).strip()]


class RagTokenizer:
    """표기 통일 → 형태소 분석(내용어만) → 숫자 + 단위 원형 추가.

    사용자 사전 고유명사(코스 · 길 · 산 · 숲길 · 시설 이름)는 띄어 쓴 원래 표기로 NNP 등록해
    붙여 쓴 표기도 같은 낱말로 잡히게 함(ai-service-design.md 6.1 BM25 사용자 사전). 별칭 사전은 쓰지 않음.
    """

    def __init__(self, proper_nouns: list[str] | None = None) -> None:
        self.proper_nouns = sorted({word.strip() for word in (proper_nouns or []) if word.strip()})
        self._kiwi = Kiwi()
        for word in self.proper_nouns:
            self._kiwi.add_user_word(self.normalize(word), "NNP")

    @staticmethod
    def normalize(text: str) -> str:
        """소문자 · 숫자 안 쉼표 제거 · 연속 공백 정리."""
        text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
        return re.sub(r"\s+", " ", text).strip()

    def tokenize(self, text: str) -> list[str]:
        """내용어 토큰 목록(공백 없는 소문자 표기). 빈 글이면 빈 목록."""
        normalized = self.normalize(text)
        if not normalized:
            return []
        tokens = [token.form for token in self._kiwi.tokenize(normalized)
                  if token.tag.split("-")[0] in _CONTENT_TAGS]
        tokens += _WHOLE.findall(normalized)
        return [_key(token) for token in tokens if _key(token)]
