"""회원 서비스: 대리가입 -> 첫 연결 -> 동의 -> 핀 -> 로그인 흐름 + 오류"""
import sys; sys.path.insert(0, "/Users/dreamondal/workspace/trekking/test/api")
from lib import *
S = "member"
T(S, "GET", "/health", "정상", 200); T(S, "GET", "/ready", "정상", 200)

# ---- 대리가입 (등록 A: 정상 흐름 · 등록 B: 잠김 · 거절 시험)
pa1, pa2, pb1, pb2, ca, cb = [new_phone(i) for i in range(6)]
reg = {"parents": [{"phone_number": pa1, "appellation": "아버지"}, {"phone_number": pa2, "appellation": "어머니"}],
       "child_phone_number": ca, "child_phone_consent": True, "parents_notified": True}
R = "/signup/registrations"
r = T(S, "POST", R, "정상 등록 A", 201, json_body=reg)
keyA = jb(r).get("child_link_key")
r = T(S, "POST", R, "같은 번호 재등록(멱등/중복)", {201, 200, 409}, json_body=reg)
keyA_old = keyA
keyA = jb(r).get("child_link_key") or keyA
rold = call(S, "GET", "/signup/nickname-suggestion", token=keyA_old)
check(api_id(S, "GET", "/signup/nickname-suggestion"), S, "/signup/nickname-suggestion", "GET", "재등록 뒤 옛 열쇠는 무효(401)", rold, 401)
regb = dict(reg, parents=[{"phone_number": pb1, "appellation": "아빠"}, {"phone_number": pb2, "appellation": "엄마"}], child_phone_number=cb)
keyB = jb(T(S, "POST", R, "정상 등록 B", 201, json_body=regb)).get("child_link_key")
bad = [("전화번호 형식 오류(하이픈)", dict(reg, parents=[{"phone_number": "010-1234-5678", "appellation": "아버지"}])),
       ("전화번호 형식 오류(10자리)", dict(reg, parents=[{"phone_number": "0101234567", "appellation": "아버지"}])),
       ("호칭 비어 있음", dict(reg, parents=[{"phone_number": new_phone(20), "appellation": ""}])),
       ("호칭 11자", dict(reg, parents=[{"phone_number": new_phone(21), "appellation": "가"*11}])),
       ("부모 0명", dict(reg, parents=[])),
       ("부모 3명", dict(reg, parents=reg["parents"] + [{"phone_number": new_phone(22), "appellation": "삼촌"}])),
       ("자녀 번호 형식 오류", dict(reg, child_phone_number="abc")),
       ("자녀 번호 동의 false", dict(reg, child_phone_consent=False)),
       ("부모 알림 확인 false", dict(reg, parents_notified=False)),
       ("필드 누락", {"parents": reg["parents"]}),
       ("부모 번호 2명 같음", dict(reg, parents=[{"phone_number": pa1, "appellation": "아버지"}]*2)),
       ("호칭에 스크립트 문자열", dict(reg, parents=[{"phone_number": new_phone(23), "appellation": "<script>alert(1)</script>"}]))]
for lab, b in bad:
    T(S, "POST", R, lab, {400, 201} if "스크립트" in lab else 400, json_body=b,
      note="XSS 문자열은 저장 허용 여부 확인용" if "스크립트" in lab else "")
T(S, "POST", R, "본문이 JSON 아님", 400, content=b"not-json", headers={"Content-Type": "application/json"})
T(S, "POST", R, "본문 없음", 400, headers={"Content-Type": "application/json"})
T(S, "POST", R, "자녀 번호 SQL 문자열", 400, json_body=dict(reg, child_phone_number="010' OR '1'='1"))

# ---- 문자 재발송 / 확인
V = "/signup/verifications/resend"; C = "/signup/verifications/confirm"
time.sleep(2)
T(S, "POST", V, "정상 재발송", 202, token=keyA, json_body={"phone_number": pa2})
T(S, "POST", V, "번호 형식 오류", 400, token=keyA, json_body={"phone_number": "12345"})
T(S, "POST", V, "열쇠 없음", 401, json_body={"phone_number": pa1})
T(S, "POST", V, "열쇠 변조", 401, token=tamper(keyA), json_body={"phone_number": pa1})
T(S, "POST", V, "내 등록이 아닌 번호", 404, token=keyA, json_body={"phone_number": new_phone(30)})
T(S, "POST", V, "남의 등록(B) 번호를 A 열쇠로", 404, token=keyA, json_body={"phone_number": pb1})
# 하루 재발송 한도: 429 도달 확인(최대 10회)
got429 = None
for i in range(10):
    rr = call(S, "POST", V, token=keyA, json_body={"phone_number": pa2})
    if rr.status_code == 429: got429 = i + 1; break
check(api_id(S, "POST", V), S, V, "POST", f"재발송 반복 -> 한도(429) {got429}번째", rr, 429)

time.sleep(3); code_a1 = last_code(pa1)
T(S, "POST", C, "열쇠 없음", 401, json_body={"phone_number": pa1, "verification_code": "000000"})
T(S, "POST", C, "코드 형식 오류", 400, token=keyA, json_body={"phone_number": pa1, "verification_code": "12"})
T(S, "POST", C, "내 등록이 아닌 번호", 404, token=keyA, json_body={"phone_number": new_phone(31), "verification_code": "123456"})
T(S, "POST", C, "틀린 코드", {400, 401}, token=keyA, json_body={"phone_number": pa1, "verification_code": "000000" if code_a1 != "000000" else "111111"})
r = T(S, "POST", C, "정상 확인 부모1", 200, token=keyA, json_body={"phone_number": pa1, "verification_code": code_a1})
print("  next:", jb(r))
r = T(S, "POST", C, "정상 확인 부모2(최신 코드)", 200, token=keyA, json_body={"phone_number": pa2, "verification_code": last_code(pa2)})
print("  next:", jb(r))
# 잠김: B의 부모1에 틀린 코드 반복
lk = None
for i in range(8):
    rr = call(S, "POST", C, token=keyB, json_body={"phone_number": pb1, "verification_code": "000001"})
    if rr.status_code == 423: lk = i + 1; break
check(api_id(S, "POST", C), S, C, "POST", f"틀린 코드 반복 -> 잠김(423) {lk}번째", rr, 423)
r2 = call(S, "POST", C, token=keyB, json_body={"phone_number": pb1, "verification_code": last_code(pb1) or "000000"})
check(api_id(S, "POST", C), S, C, "POST", "잠김 뒤 올바른 코드도 거부", r2, {423, 429})
# B 부모2는 정상 확인 가능해야 함(잠김 범위 = 번호 단위)
print("  B2 code", last_code(pb2), sms_for(pb2)[-2:])
T(S, "POST", C, "B 부모2 정상 확인(잠김이 번호 단위인지)", 200, token=keyB, json_body={"phone_number": pb2, "verification_code": last_code(pb2)})

N = "/signup/nickname-suggestion"
T(S, "GET", N, "정상", 200, token=keyA); T(S, "GET", N, "열쇠 없음", 401)
T(S, "GET", N, "부모 접근 토큰으로", 401, token=ptoken(1))

# ---- 부부 프로필
P = "/signup/couple-profile"
prof = {"couple_nickname": "시험부부", "parents": [{"phone_number": pa1, "age_band": "SIXTIES_EARLY", "walking_pace": "BRISK"},
                                                    {"phone_number": pa2, "age_band": "FIFTIES_LATE", "walking_pace": "GENTLE"}], "region_code": "SEOUL-SOUTH"}
T(S, "POST", P, "열쇠 없음", 401, json_body=prof)
T(S, "POST", P, "별명 11자", 400, token=keyA, json_body=dict(prof, couple_nickname="가"*11))
T(S, "POST", P, "별명 특수문자", 400, token=keyA, json_body=dict(prof, couple_nickname="a b!"))
T(S, "POST", P, "나이대 enum 오류", 400, token=keyA, json_body=dict(prof, parents=[dict(prof["parents"][0], age_band="TWENTIES"), prof["parents"][1]]))
T(S, "POST", P, "걷는 속도 enum 오류", 400, token=keyA, json_body=dict(prof, parents=[dict(prof["parents"][0], walking_pace="FAST"), prof["parents"][1]]))
T(S, "POST", P, "지역 코드 소문자", 400, token=keyA, json_body=dict(prof, region_code="seoul"))
T(S, "POST", P, "내 등록에 없는 번호", {400, 409, 422}, token=keyA, json_body=dict(prof, parents=[dict(prof["parents"][0], phone_number=new_phone(40)), prof["parents"][1]]))
T(S, "POST", P, "B: 확인 안 된 부모1 포함 -> 처리 불가(409/422)", {409, 422}, token=keyB,
  json_body=dict(prof, parents=[dict(prof["parents"][0], phone_number=pb1), dict(prof["parents"][1], phone_number=pb2)]))
T(S, "POST", P, "정상 등록 A", 201, token=keyA, json_body=prof)
T(S, "POST", P, "이미 프로필 있음(409)", 409, token=keyA, json_body=prof)

SM = "/signup/start-messages"; SR = "/signup/start-messages/resend"
r = T(S, "GET", SM, "정상 A", 200, token=keyA); print("  start-messages:", jb(r))
T(S, "GET", SM, "열쇠 없음", 401)
T(S, "GET", SM, "프로필 없는 B 열쇠", 404, token=keyB)
T(S, "POST", SR, "정상 재발송", 202, token=keyA, json_body={"phone_number": pa1})
T(S, "POST", SR, "번호 형식 오류", 400, token=keyA, json_body={"phone_number": "x"})
T(S, "POST", SR, "열쇠 없음", 401, json_body={"phone_number": pa1})
T(S, "POST", SR, "내 등록 아닌 번호", 404, token=keyA, json_body={"phone_number": new_phone(41)})
got = None
for i in range(10):
    rr = call(S, "POST", SR, token=keyA, json_body={"phone_number": pa2})
    if rr.status_code == 429: got = i + 1; break
check(api_id(S, "POST", SR), S, SR, "POST", f"시작 문자 재발송 반복 -> 429 ({got}번째)", rr, 429)


# ================= 부모님 첫 연결 · 동의 · 핀 =================
def start_code(phone, wait=6.0):
    end = time.time() + wait
    while time.time() < end:
        for x in reversed(sms_for(phone)):
            m = re.search(r"시작번호:\s*(\d{6,8})", x)
            if m: return m.group(1)
        time.sleep(0.4)
FC = "/auth/first-connection"
RUNID = uuid.uuid4().hex[:8]
dv = {"platform": "ANDROID", "model": "QA-폰", "app_version": "1.0.0", "push_token": "qa-push-" + RUNID + "-1"}
sc1 = start_code(pa1)
print("  start code present:", bool(sc1))
T(S, "POST", FC, "필드 누락", 400, json_body={"phone_number": pa1})
T(S, "POST", FC, "시작번호 형식 오류", 400, json_body={"phone_number": pa1, "start_code": "12", "device": dv})
T(S, "POST", FC, "플랫폼 enum 오류", 400, json_body={"phone_number": pa1, "start_code": sc1, "device": dict(dv, platform="WINDOWS")})
T(S, "POST", FC, "기한 지난 시작번호(시드 부모 9)", 410, json_body={"phone_number": "01000002009", "start_code": "759310", "device": dv})
T(S, "POST", FC, "틀린 시작번호", {400, 401}, json_body={"phone_number": pa1, "start_code": "000000" if sc1 != "000000" else "111111", "device": dv})
r = T(S, "POST", FC, "정상 첫 연결 부모1", 200, json_body={"phone_number": pa1, "start_code": sc1, "device": dv})
setup1 = jb(r).get("setup_token"); dev1 = jb(r).get("device_id"); print("  next_step:", jb(r).get("next_step"))
rdup = call(S, "POST", FC, json_body={"phone_number": new_phone(90), "start_code": "123456", "device": dv})
observe(api_id(S, "POST", FC), S, FC, "POST", "다른 번호가 같은 푸시 토큰을 쓰는 경우(관찰)", rdup, "응답 코드만 기록")
T(S, "POST", FC, "소진된 시작번호 재사용", {400, 401, 409, 410}, json_body={"phone_number": pa1, "start_code": sc1, "device": dv})
sc2 = start_code(pa2)
r = T(S, "POST", FC, "정상 첫 연결 부모2", 200, json_body={"phone_number": pa2, "start_code": sc2, "device": dict(dv, push_token="qa-push-" + RUNID + "-2")});  setup2 = jb(r).get("setup_token"); dev2 = jb(r).get("device_id")
# 잠김: B 쪽 부모 확인 안 되었으니 시드 부모 8(482916)로 3회 이상 틀림
lk = None
for i in range(8):
    rr = call(S, "POST", FC, json_body={"phone_number": "01000002008", "start_code": "000002", "device": dv})
    if rr.status_code in (423, 429): lk = (i + 1, rr.status_code); break
check(api_id(S, "POST", FC), S, FC, "POST", f"틀린 시작번호 반복 -> 잠김 {lk}", rr, {423, 429})
rr = call(S, "POST", FC, json_body={"phone_number": "01000002008", "start_code": "482916", "device": dv})
check(api_id(S, "POST", FC), S, FC, "POST", "잠긴 뒤 올바른 시작번호도 거부", rr, {423, 429})

CF = "/consents/form"
T(S, "GET", CF, "정상(설정 토큰)", 200, token=setup1)
T(S, "GET", CF, "토큰 없음", 401)
T(S, "GET", CF, "로그인(접근) 토큰으로는 설정 단계 접근 불가", 401, token=ptoken(1))
T(S, "GET", CF, "토큰 변조", 401, token=tamper(setup1))
CD = "/consent-documents/{consent_type}"
for ct in ["PERSONAL_INFO", "FITNESS_INFO", "OPTIONAL", "LOCATION"]:
    T(S, "GET", CD, f"정상 {ct}", 200, path=f"/consent-documents/{ct}", token=ptoken(1))
T(S, "GET", CD, "없는 종류", {404, 400}, path="/consent-documents/NOPE", token=ptoken(1), note="명세는 404")
T(S, "GET", CD, "토큰 없음", 401, path="/consent-documents/LOCATION")
T(S, "GET", CD, "소문자 종류", {404, 400}, path="/consent-documents/location", token=ptoken(1))
form = jb(call(S, "GET", CF, token=setup1))
docs = form.get("consent_documents", [])
agree = [{"consent_type": d["consent_type"], "version": d["version"], "agreed": True} for d in docs]
CO = "/consents"
T(S, "POST", CO, "토큰 없음", 401, json_body={"decision": "AGREE", "consents": agree, "profile_confirmation": "CONFIRMED"})
T(S, "POST", CO, "decision enum 오류", 400, token=setup1, json_body={"decision": "MAYBE"})
T(S, "POST", CO, "필수 동의 빠짐(개인정보 없음)", 400, token=setup1, json_body={"decision": "AGREE", "consents": [a for a in agree if a["consent_type"] != "PERSONAL_INFO"], "profile_confirmation": "CONFIRMED"})
T(S, "POST", CO, "필수 동의 false", 400, token=setup1, json_body={"decision": "AGREE", "consents": [dict(a, agreed=False) if a["consent_type"] == "PERSONAL_INFO" else a for a in agree], "profile_confirmation": "CONFIRMED"})
T(S, "POST", CO, "약관 판 불일치", {400, 409}, token=setup1, json_body={"decision": "AGREE", "consents": [dict(a, version="1999.01-v0") for a in agree], "profile_confirmation": "CONFIRMED"})
T(S, "POST", CO, "프로필 정정 값 enum 오류", 400, token=setup1, json_body={"decision": "AGREE", "consents": agree, "profile_confirmation": "CORRECT", "corrections": {"walking_pace": "FAST"}})
r = T(S, "POST", CO, "정상 동의(부모1)", 200, token=setup1, json_body={"decision": "AGREE", "consents": agree, "profile_confirmation": "CONFIRMED"})
print("  next:", jb(r))
T(S, "POST", CO, "이미 동의함(재호출 409)", 409, token=setup1, json_body={"decision": "AGREE", "consents": agree, "profile_confirmation": "CONFIRMED"})
# 부모2: 거절 -> DELETED
r = T(S, "POST", CO, "동의 거절(부모2) -> 삭제", 200, token=setup2, json_body={"decision": "DECLINE"}, extra=lambda r: (jb(r).get("result") == "DELETED", f"result={jb(r).get('result')}"))
r = call(S, "POST", "/auth/pin", token=setup2, json_body={"pin": "135790"})
check(api_id(S, "POST", "/auth/pin"), S, "/auth/pin", "POST", "동의 거절·삭제 뒤 핀 설정 시도 거부", r, {401, 409, 404, 403})

PN = "/auth/pin"
T(S, "POST", PN, "토큰 없음", 401, json_body={"pin": "135790"})
T(S, "POST", PN, "핀 5자리", 400, token=setup1, json_body={"pin": "12345"})
T(S, "POST", PN, "핀 문자 포함", 400, token=setup1, json_body={"pin": "12345a"})
T(S, "POST", PN, "핀 7자리", 400, token=setup1, json_body={"pin": "1234567"})
r = T(S, "POST", PN, "정상 핀 설정(111111: 쉬운 핀도 허용되는지 관찰)", 200, token=setup1, json_body={"pin": "111111"}, note="명세에 쉬운 핀 금지 규정 없음 -> 허용. 보안 제안으로만 기록")
T(S, "POST", PN, "이미 핀 있음 재설정 409", 409, token=setup1, json_body={"pin": "111111"})
T(S, "POST", PN, "로그인 토큰으로 핀 설정 시도", 401, token=ptoken(1), json_body={"pin": "111111"})

PL = "/auth/pin-login"
r = T(S, "POST", PL, "정상 로그인(신규 기기)", 200, json_body={"device_id": dev1, "pin": "111111"}); tok1 = jb(r)
T(S, "POST", PL, "필드 누락", 400, json_body={"device_id": dev1})
T(S, "POST", PL, "핀 형식 오류", 400, json_body={"device_id": dev1, "pin": "abc"})
T(S, "POST", PL, "device_id 형식 오류", {400, 401}, json_body={"device_id": "not-a-uuid", "pin": "111111"})
T(S, "POST", PL, "틀린 핀(명세: 400 CodeMismatch + 남은 횟수)", 400, json_body={"device_id": dev(1), "pin": "000000"}, note="시드 기기1 핀 틀림 1회")
T(S, "POST", PL, "없는 기기", 401, json_body={"device_id": str(uuid.uuid4()), "pin": "135790"})
T(S, "POST", PL, "잠긴 기기(시드 14, 적재 직후에만 유효)", {423, 200}, json_body={"device_id": dev(14), "pin": "135790"})
T(S, "POST", PL, "끊긴 기기(시드 17)", 401, json_body={"device_id": dev(17), "pin": "135790"})
T(S, "POST", PL, "핀 대기 기기(시드 20)", {401, 409}, json_body={"device_id": dev(20), "pin": "135790"})
# 반복 오입력 -> 잠김/요청 제한 (신규 기기 dev2는 삭제됐으니 dev1 대신 시드 기기 12를 사용; 12는 선택 철회 부모)
lk = None
for i in range(8):
    rr = call(S, "POST", PL, json_body={"device_id": dev(12), "pin": "000000"})
    if rr.status_code in (423, 429): lk = (i + 1, rr.status_code); break
check(api_id(S, "POST", PL), S, PL, "POST", f"틀린 핀 반복 -> 잠김/제한 {lk}", rr, {423, 429})
rr = call(S, "POST", PL, json_body={"device_id": dev(12), "pin": PIN})
check(api_id(S, "POST", PL), S, PL, "POST", "잠긴 뒤 올바른 핀도 거부", rr, {423, 429})

RF = "/auth/token/refresh"
old_rt = tok1["refresh_token"]
r = T(S, "POST", RF, "정상 갱신", 200, json_body={"device_id": dev1, "refresh_token": old_rt}); new = jb(r)
r = T(S, "POST", RF, "교체된 옛 갱신 토큰 재사용(탈취 의심)", 401, json_body={"device_id": dev1, "refresh_token": old_rt})
r = T(S, "POST", RF, "재사용 감지 뒤 새 갱신 토큰도 폐기되는지", {200, 401}, json_body={"device_id": dev1, "refresh_token": new.get("refresh_token")}, note="재사용 감지 정책 확인(폐기 시 401)")
T(S, "POST", RF, "필드 누락", 400, json_body={"device_id": dev1})
T(S, "POST", RF, "엉터리 토큰", 401, json_body={"device_id": dev1, "refresh_token": "garbage"})
T(S, "POST", RF, "다른 기기 번호와 짝지음", 401, json_body={"device_id": dev(2), "refresh_token": tok1["refresh_token"]})
lk = None
for i in range(40):
    rr = call(S, "POST", RF, json_body={"device_id": dev1, "refresh_token": "garbage"})
    if rr.status_code == 429: lk = i + 1; break
if lk: check(api_id(S, "POST", RF), S, RF, "POST", f"잘못된 갱신 반복 -> 요청 제한(429) {lk}번째", rr, 429)
else: observe(api_id(S, "POST", RF), S, RF, "POST", "잘못된 갱신 40회 반복", rr, "429 미발생: 요청 제한은 앱에 구현 없음(API Gateway 몫으로 추정)")

import json as _j
(ROOT / ".temp/api-state.json").write_text(_j.dumps({"dev1": dev1, "pin1": "111111", "pa1": pa1, "keyA_set": True}))
save()
