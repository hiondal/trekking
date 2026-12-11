"""두루누비 오픈API 원문 수집 도구(서비스 밖 준비 도구, ai-service-design.md 6.1 '수집').

사용: python -m tools.durunubi_collect {courseList|routeList} [--rows 300] [--max-pages 3] [--out ../rag-source/durunubi/raw]
- 인증키는 환경변수 또는 루트 .env의 DATA_GO_KR_SERVICE_KEY(Decoding 키)에서 읽음. 키 값은 출력 · 저장하지 않음
- 응답 JSON 원문을 쪽마다 `{operation}-p{n}.json`으로 저장하고, 호출 수 · 결과 코드만 표준 출력에 씀
"""
import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:  # 사내 TLS 검사 장비 등 OS 인증서 저장소를 따라야 하는 환경
    import truststore

    _SSL = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
except ImportError:  # pragma: no cover
    _SSL = ssl.create_default_context()

BASE_URL = os.environ.get("DURUNUBI_BASE_URL", "https://apis.data.go.kr/B551011/Durunubi")
MOBILE_APP = os.environ.get("DATA_GO_KR_MOBILE_APP", "trekking")


def read_key() -> str:
    """환경변수 → 루트 .env 순서로 인증키를 찾음. 없으면 SystemExit."""
    key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if key:
        return key
    for candidate in (Path(__file__).resolve().parents[2] / ".env", Path(__file__).resolve().parents[1] / ".env"):
        if candidate.exists():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("DATA_GO_KR_SERVICE_KEY="):
                    value = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if value:
                        return value
    raise SystemExit("DATA_GO_KR_SERVICE_KEY 없음")


def fetch(operation: str, key: str, page: int, rows: int) -> dict:
    """한 쪽 호출. 반환: 응답 JSON. 예외: HTTP 오류 · JSON 아님 → RuntimeError(키 값 미포함)."""
    if "%" in key:  # 포털 'Encoding' 키를 넣었으면 한 번 풀어 이중 인코딩을 막음
        key = urllib.parse.unquote(key)
    query = urllib.parse.urlencode({"serviceKey": key, "numOfRows": rows, "pageNo": page, "MobileOS": "ETC",
                                    "MobileApp": MOBILE_APP, "_type": "json"})
    request = urllib.request.Request(f"{BASE_URL}/{operation}?{query}", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30, context=_SSL) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"HTTP {error.code}") from None
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise RuntimeError(f"JSON 아님(앞 80자): {body[:80]}") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="두루누비 원문 수집")
    parser.add_argument("operation", choices=["courseList", "routeList"])
    parser.add_argument("--rows", type=int, default=300)
    parser.add_argument("--max-pages", type=int, default=3)
    parser.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "rag-source" / "durunubi" / "raw"))
    args = parser.parse_args(argv)
    key = read_key()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    calls, page, total = 0, 1, None
    while page <= args.max_pages:
        data = fetch(args.operation, key, page, args.rows)
        calls += 1
        header = data.get("response", {}).get("header", {})
        body = data.get("response", {}).get("body", {})
        total = int(body.get("totalCount") or 0)
        (out / f"{args.operation}-p{page}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
        items = (body.get("items") or {}).get("item") or []
        print(json.dumps({"operation": args.operation, "page": page, "resultCode": header.get("resultCode"),
                          "resultMsg": header.get("resultMsg"), "totalCount": total, "items": len(items)},
                         ensure_ascii=False))
        if header.get("resultCode") != "0000" or page * args.rows >= total:
            break
        page += 1
        time.sleep(0.5)
    print(json.dumps({"calls": calls}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
