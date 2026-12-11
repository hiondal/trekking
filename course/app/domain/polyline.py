"""경로 선 인코딩 규칙(Encoded Polyline, 소수 5자리). 저장 · 상세 응답의 route_polyline 형식."""

from __future__ import annotations

from app.domain.entities import GeoPoint

# 목적: 위경도를 정수로 바꿀 배율(소수 5자리 ≒ 1m). 인코딩 표준 정밀도라 바꾸면 해석이 깨짐.
PRECISION_FACTOR = 100_000


def _encode_value(value: int) -> str:
    shifted = ~(value << 1) if value < 0 else value << 1
    chunks = []
    while shifted >= 0x20:
        chunks.append(chr((0x20 | (shifted & 0x1F)) + 63))
        shifted >>= 5
    chunks.append(chr(shifted + 63))
    return "".join(chunks)


def encode_polyline(points: list[GeoPoint]) -> str:
    """점 목록을 인코딩 문자열로 바꿈(앞 점과의 차이를 5비트씩 나눠 문자로 씀)."""
    result, prev_lat, prev_lng = [], 0, 0
    for point in points:
        lat, lng = round(point.lat * PRECISION_FACTOR), round(point.lng * PRECISION_FACTOR)
        result.append(_encode_value(lat - prev_lat))
        result.append(_encode_value(lng - prev_lng))
        prev_lat, prev_lng = lat, lng
    return "".join(result)


def decode_polyline(text: str) -> list[GeoPoint]:
    """인코딩 문자열을 점 목록으로 되돌림. 예외: 형식이 깨졌으면 IndexError."""
    points: list[GeoPoint] = []
    index = lat = lng = 0
    while index < len(text):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(text[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lng += deltas[1]
        points.append(GeoPoint(lat / PRECISION_FACTOR, lng / PRECISION_FACTOR))
    return points
