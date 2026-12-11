"""4개 서비스 시드가 함께 쓰는 등장인물 · 코스 목록(docs/develop/test-data.md 2장과 같은 값)."""
from __future__ import annotations

from .common import child_id, couple_id, course_id, person_id, pseudonym

PIN = "135790"  # 연결된 모든 부모님 기기 공통 로컬 전용 핀

# 지역 코드: course/seed/config_entries.json > regions
N, NE, S, GN = "SEOUL-NORTH", "SEOUL-NORTHEAST", "SEOUL-SOUTH", "GYEONGGI-NORTH"
GS, IW = "GYEONGGI-SOUTH", "INCHEON-GYEONGGI-WEST"   # 6개 권역(I-09): 경기 남부 · 인천 · 경기 서부

# (번호, 부부 별명, 지역, 상태, 프로필 판, 동의 판, 등록한 자녀)
COUPLES = {
    1: ("솔바람 부부", N, "ACTIVE", 3, 2, 1),    # 맞춰 걷기: 아버지 BRISK · 어머니 GENTLE
    2: ("산들 부부", NE, "ACTIVE", 2, 2, 3),     # 입문: 두 분 STEADY, 나들이 진행 중
    3: ("한 분 부부", S, "ACTIVE", 1, 1, 4),     # 한 분만 동의
    4: ("대기6일 부부", None, "PROXY_REGISTERED", 0, 0, 5),   # 대리 등록만, 6일째
    5: ("대기7일 부부", None, "PROXY_REGISTERED", 0, 0, 5),   # 대리 등록만, 7일 경과(삭제 대상)
    6: ("빈화면 부부", S, "ACTIVE", 2, 2, 6),     # 빈 상태 계정(나들이 · 담기 없음)
    7: ("호수 부부", GN, "ACTIVE", 2, 2, 7),      # 두 분 GENTLE, 짝 기다리는 나들이
    8: ("오솔길 부부", S, "ACTIVE", 2, 2, 7),     # 준비 중 나들이, 위치 동의 철회 시험
}

# (번호, 부부, 호칭, 걸음 빠르기, 연령대, 상태, 연결 기기 번호)
PERSONS = {
    1: (1, "아버지", "BRISK", "SIXTIES_EARLY", "CONSENTED"),
    2: (1, "어머니", "GENTLE", "SIXTIES_MID", "CONSENTED"),
    3: (2, "아버지", "STEADY", "FIFTIES_LATE", "CONSENTED"),
    4: (2, "어머니", "STEADY", "FIFTIES_LATE", "CONSENTED"),
    5: (3, "아버지", "BRISK", "SIXTIES_EARLY", "CONSENTED"),
    6: (3, "어머니", None, None, "SMS_CONFIRMED"),
    7: (4, "아버지", "STEADY", "SIXTIES_EARLY", "PROXY_REGISTERED"),
    8: (4, "어머니", "GENTLE", "SIXTIES_EARLY", "PROXY_REGISTERED"),
    9: (5, "아버지", "STEADY", "SIXTIES_MID", "PROXY_REGISTERED"),
    10: (5, "어머니", "STEADY", "SIXTIES_MID", "PROXY_REGISTERED"),
    11: (6, "아버지", "STEADY", "FIFTIES_MID", "CONSENTED"),
    12: (6, "어머니", "GENTLE", "FIFTIES_MID", "CONSENTED"),
    13: (7, "아버지", "GENTLE", "SIXTIES_LATE", "CONSENTED"),
    14: (7, "어머니", "GENTLE", "SIXTIES_LATE", "CONSENTED"),
    15: (8, "아버지", "STEADY", "FIFTIES_EARLY", "CONSENTED"),
    16: (8, "어머니", "BRISK", "FIFTIES_EARLY", "CONSENTED"),
    17: (None, "아버지", "STEADY", "SIXTIES_EARLY", "AWAITING_SMS_CONFIRM"),   # 문자 확인 대기(번호 유효)
    18: (None, "어머니", "GENTLE", "SIXTIES_EARLY", "AWAITING_SMS_CONFIRM"),   # 확인번호 3회 틀려 잠김
}
PERSON_REG_CHILD = {1: 1, 2: 1, 3: 3, 4: 3, 5: 4, 6: 4, 7: 5, 8: 5, 9: 5, 10: 5, 11: 6, 12: 6, 13: 7, 14: 7, 15: 7, 16: 7, 17: 5, 18: 5}

# (번호, 이름(가상), 호칭)
CHILDREN = {
    1: ("한소담", "딸"), 2: ("한도현", "아들"), 3: ("서지후", "아들"), 4: ("윤하린", "딸"),
    5: ("오서윤", "딸"), 6: ("임건우", "아들"), 7: ("배나리", "딸"),
}


def phone_of_person(n: int) -> str:
    return f"0100000{2000 + n}"


def phone_of_child(n: int) -> str:
    return f"0100000{1000 + n}"


def level_of(pace: str | None) -> int:
    return {"GENTLE": 1, "STEADY": 2, "BRISK": 3}[pace] if pace else 1


# 연결된 기기: 기기 번호 -> (사람, 상태, 플랫폼)
DEVICES = {
    1: (1, "CONNECTED", "ANDROID"), 2: (2, "CONNECTED", "IOS"), 3: (3, "CONNECTED", "ANDROID"),
    4: (4, "CONNECTED", "IOS"), 5: (5, "CONNECTED", "ANDROID"), 11: (11, "CONNECTED", "ANDROID"),
    12: (12, "CONNECTED", "IOS"), 13: (13, "CONNECTED", "ANDROID"), 14: (14, "CONNECTED", "IOS"),   # 14번 기기는 핀 5회 틀려 잠김
    15: (15, "CONNECTED", "ANDROID"), 16: (16, "CONNECTED", "IOS"),
    17: (1, "DISCONNECTED", "ANDROID"),   # 아버지가 예전에 쓰던 끊긴 휴대폰
    19: (9, "AWAITING_CONSENT", "ANDROID"),
    20: (10, "AWAITING_PIN", "IOS"),
}

# 코스: 번호 -> dict. shelters = (종류, 이름, 앞 지점에서 걷는 분, 이용 가능, 확인 상태, 마지막 확인 며칠 전)
T, B, SH, TH = "TOILET", "BENCH", "SHADE", "TEAHOUSE"
AV, UN, UC = "AVAILABLE", "UNAVAILABLE", "UNCONFIRMED"
CF, RK, RD = "CONFIRMED", "RECHECKING", "RECHECKED"


def _sh(seq):
    return seq


COURSES = {
    1: dict(name="솔숲 둘레길 1코스", dn="우이령 입구", region=N, km=4.2, asc="LOW", stair="LOW", likes=12, ctl="NOT_CONTROLLED",
            base=(37.6603, 127.0105), park=True, photos=["pine"], shelters=[
                (T, "들머리 화장실", 0, AV, CF, 9), (B, "솔숲 벤치 쉼터", 18, AV, CF, 9), (SH, "전망 그늘막", 22, AV, CF, 13),
                (TH, "우이령 찻집", 20, AV, CF, 11), (T, "도착점 공원 화장실", 25, AV, CF, 9)]),
    2: dict(name="물소리 계곡 데크길", dn=None, region=N, km=3.1, asc="MEDIUM", stair="LOW", likes=8, ctl="NOT_CONTROLLED",
            base=(37.6702, 127.0231), park=True, photos=["valley"], shelters=[
                (T, "계곡 입구 화장실", 0, AV, CF, 20), (B, "데크 벤치", 15, AV, CF, 20), (SH, "물소리 쉼터", 20, AV, CF, 20),
                (B, "징검다리 벤치", 18, UC, RK, None), (T, "출구 화장실", 17, AV, CF, 20)]),
    3: dict(name="호숫가 산책길", dn=None, region=N, km=2.6, asc="LOW", stair="LOW", likes=15, ctl="NOT_CONTROLLED",
            base=(37.6411, 127.0302), park=True, photos=["lake"], shelters=[
                (T, "호수 입구 화장실", 0, AV, CF, 5), (B, "호숫가 벤치 1", 10, AV, CF, 5), (SH, "전망 데크 그늘막", 12, AV, CF, 5),
                (B, "호숫가 벤치 2", 10, AV, CF, 6), (TH, "수변 찻집", 12, AV, CF, 6), (T, "도착점 화장실", 12, AV, CF, 5)]),
    4: dict(name="단풍 능선길", dn=None, region=N, km=5.0, asc="HIGH", stair="MEDIUM", likes=5, ctl="NOT_CONTROLLED",
            base=(37.6815, 127.0150), park=True, photos=["ridge"], shelters=[
                (T, "능선 들머리 화장실", 0, AV, CF, 30), (SH, "단풍 전망대 그늘막", 35, AV, CF, 30), (B, "능선 끝 벤치", 40, UN, RK, 30)]),
    5: dict(name="우이령 옛길 구간", dn="통제 구간", region=N, km=3.8, asc="MEDIUM", stair="LOW", likes=3, ctl="CONTROLLED",
            base=(37.6650, 127.0160), park=True, photos=[], shelters=[
                (T, "옛길 입구 화장실", 0, AV, CF, 14), (B, "옛길 벤치", 20, AV, CF, 14), (SH, "옛길 그늘막", 20, AV, CF, 14), (T, "옛길 끝 화장실", 18, AV, CF, 14)]),
    6: dict(name="도봉 계곡 쉼터길", dn=None, region=N, km=3.4, asc="LOW", stair="LOW", likes=4, ctl="UNVERIFIABLE",
            base=(37.6890, 127.0450), park=True, photos=[], shelters=[
                (T, "계곡 쉼터 화장실", 0, AV, CF, 12), (B, "계곡 벤치", 15, AV, CF, 12), (SH, "계곡 그늘막", 18, AV, CF, 12), (B, "계곡 끝 벤치", 16, AV, CF, 12)]),
    7: dict(name="도봉 숲속 산책길", dn=None, region=N, km=3.0, asc="LOW", stair="LOW", likes=6, ctl="NOT_CONTROLLED",
            base=(37.6910, 127.0480), park=True, photos=[], shelters=[
                (T, "숲속 입구 화장실", 0, AV, CF, 12), (B, "숲속 벤치", 14, AV, CF, 12), (SH, "숲속 정자", 16, AV, CF, 12), (T, "숲속 끝 화장실", 15, AV, CF, 12)]),
    10: dict(name="불암산 둘레 산책길", dn=None, region=NE, km=3.4, asc="LOW", stair="LOW", likes=9, ctl="NOT_CONTROLLED",
             base=(37.6370, 127.0990), park=False, photos=["pine"], shelters=[
                 (T, "둘레길 입구 화장실", 0, AV, CF, 7), (B, "둘레길 벤치", 14, AV, CF, 7), (SH, "둘레길 그늘막", 16, AV, CF, 8), (T, "둘레길 끝 화장실", 15, AV, CF, 7)]),
    11: dict(name="수락산 계곡길", dn=None, region=NE, km=4.4, asc="MEDIUM", stair="MEDIUM", likes=7, ctl="NOT_CONTROLLED",
             base=(37.6720, 127.0780), park=False, photos=["valley"], shelters=[
                 (T, "계곡길 입구 화장실", 0, AV, CF, 10), (B, "계곡 바위 벤치", 20, AV, CF, 10), (SH, "계곡 그늘막", 22, AV, CF, 10), (B, "계곡 끝 벤치", 20, AV, CF, 10)]),
    12: dict(name="중랑천 걷는길", dn=None, region=NE, km=3.8, asc="LOW", stair="LOW", likes=11, ctl="NOT_CONTROLLED",
             base=(37.6100, 127.0750), park=False, photos=["lake"], shelters=[
                 (T, "천변 입구 화장실", 0, AV, CF, 4), (B, "천변 벤치 1", 12, AV, CF, 4), (SH, "천변 그늘막", 14, AV, CF, 4),
                 (B, "천변 벤치 2", 12, AV, CF, 4), (T, "천변 끝 화장실", 14, AV, CF, 4)]),
    20: dict(name="관악산 숲길", dn=None, region=S, km=5.2, asc="MEDIUM", stair="MEDIUM", likes=10, ctl="NOT_CONTROLLED",
             base=(37.4560, 126.9510), park=False, photos=["ridge"], shelters=[
                 (T, "숲길 입구 화장실", 0, AV, CF, 15), (B, "숲길 벤치", 22, AV, CF, 15), (SH, "숲길 그늘막", 25, AV, CF, 15), (T, "숲길 끝 화장실", 22, AV, CF, 15)]),
    21: dict(name="청계산 옛길", dn=None, region=S, km=6.4, asc="HIGH", stair="HIGH", likes=6, ctl="NOT_CONTROLLED",
             base=(37.4200, 127.0450), park=False, photos=["ridge"], shelters=[
                 (T, "옛길 들머리 화장실", 0, AV, CF, 21), (SH, "옛길 중간 그늘막", 38, AV, CF, 21), (B, "옛길 정상 벤치", 40, AV, CF, 21)]),
    22: dict(name="양재천 산책로", dn=None, region=S, km=3.0, asc="LOW", stair="LOW", likes=13, ctl="NOT_CONTROLLED",
             base=(37.4770, 127.0420), park=False, photos=["lake"], shelters=[
                 (T, "산책로 입구 화장실", 0, AV, CF, 6), (B, "산책로 벤치 1", 10, AV, CF, 6), (SH, "산책로 그늘막", 12, AV, CF, 6),
                 (B, "산책로 벤치 2", 10, AV, CF, 6), (T, "산책로 끝 화장실", 12, AV, CF, 6)]),
    30: dict(name="고양 호수공원 둘레길", dn=None, region=GN, km=4.8, asc="LOW", stair="LOW", likes=14, ctl="NOT_CONTROLLED",
             base=(37.6580, 126.7690), park=False, photos=["lake"], shelters=[
                 (T, "공원 입구 화장실", 0, AV, CF, 8), (B, "호수 벤치 1", 16, AV, CF, 8), (SH, "호수 그늘막", 16, AV, CF, 8),
                 (B, "호수 벤치 2", 16, AV, CF, 8), (T, "공원 끝 화장실", 16, AV, CF, 8)]),
    31: dict(name="심학산 둘레길", dn=None, region=GN, km=None, asc="MEDIUM", stair="UNCONFIRMED", likes=2, ctl="NOT_CONTROLLED",
             base=(37.7040, 126.6890), park=False, photos=[], shelters=[
                 (T, "둘레길 입구 화장실", 0, AV, CF, 18), (B, "둘레길 벤치", 20, AV, CF, 18), (SH, "둘레길 정자", None, UC, RK, 18), (T, "둘레길 끝 화장실", 18, AV, CF, 18)]),
    # 경기 남부 · 인천 · 경기 서부 대표 코스(실제 산 이름, 쉼터 · 표준시간 · 확인 정보는 가상)
    40: dict(name="광교산 저수지 둘레길", dn=None, region=GS, km=3.6, asc="LOW", stair="LOW", likes=5, ctl="NOT_CONTROLLED",
             base=(37.2960, 127.0340), park=False, photos=["lake"], shelters=[
                 (T, "저수지 입구 화장실", 0, AV, CF, 6), (B, "수변 데크 벤치", 14, AV, CF, 6), (SH, "저수지 그늘막", 16, AV, CF, 6),
                 (T, "둘레길 끝 화장실", 15, AV, CF, 6)]),
    50: dict(name="계양산 둘레길", dn=None, region=IW, km=4.0, asc="LOW", stair="MEDIUM", likes=4, ctl="NOT_CONTROLLED",
             base=(37.5440, 126.7300), park=False, photos=["pine"], shelters=[
                 (T, "둘레길 입구 화장실", 0, AV, CF, 10), (B, "솔숲 벤치", 16, AV, CF, 10), (SH, "전망 정자", 18, AV, CF, 10),
                 (T, "둘레길 끝 화장실", 17, AV, CF, 10)]),
    90: dict(name="확인 기한 점검용 코스", dn=None, region=GN, km=1.5, asc="LOW", stair="LOW", likes=0, ctl="UNVERIFIABLE",
             base=(37.6600, 126.7700), park=False, photos=[], shelters=[]),   # 쉼터 47곳은 course_seed가 만듦
}
RAG_COURSES = [1, 2, 3, 4, 10, 11, 12, 20, 21, 22, 30, 31]

# 부부별 메인 추천 사본 순서(AI 서비스 · 코스 서비스 사본이 같은 값)
VIEW_ORDER = {1: [1, 3, 2], 2: [10, 12, 11], 3: [22]}
