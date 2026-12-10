"""사진 올리기 규칙."""


def can_issue_upload_key(registered_count: int, max_photos: int, size_bytes: int, max_bytes: int) -> bool:
    """최대 장수 미만이고 파일 크기가 한도 이하일 때만 올리기 열쇠 발급."""
    return registered_count < max_photos and 0 < size_bytes <= max_bytes


def photo_key(outing_id: str, photo_id: str) -> str:
    """사진 키 '{나들이 번호}/{사진 번호}'."""
    return f"{outing_id}/{photo_id}"
