"""문자 문구 규칙: 설정 틀에 값을 채움. 광고 문구 · 위치 · 경로 · 체력 문구는 틀에 두지 않음."""
from string import Formatter


def render(template: str, values: dict[str, str]) -> str:
    """문구 틀의 {이름} 자리에 값을 채움. 틀에 있는 이름이 값에 없으면 KeyError를 냄."""
    names = {name for _, name, _, _ in Formatter().parse(template) if name}
    missing = names - values.keys()
    if missing:
        raise KeyError(f"문구 틀 값 누락: {sorted(missing)}")
    return template.format_map(values)


def join_appellations(appellations: list[str], separator: str) -> str:
    """호칭 목록을 문구용으로 이어 붙임."""
    return separator.join(appellations)
