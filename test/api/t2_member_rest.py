"""회원 서비스: 기기 · 자녀 링크 · 내 정보 · 운영자 · 내부"""
import sys; sys.path.insert(0, "/Users/dreamondal/workspace/trekking/test/api")
from lib import *
S = "member"
p1, p2, p3, p4 = ptoken(1), ptoken(2), ptoken(3), ptoken(4)
K = child_keys()

# ---------- 기기
D = "/devices/disconnectable"
T(S, "GET", D, "부모님 토큰", 200, token=p1)
T(S, "GET", D, "토큰 없음", 401)
T(S, "GET", D, "변조 토큰", 401, token=tamper(p1))
T(S, "GET", D, "만료 토큰", 401, token=forge_human(p1, exp_delta=-60))
T(S, "GET", D, "다른 키로 서명한 토큰", 401, token=jwt.encode(jwt.decode(p1, options={"verify_signature": False}), __import__("cryptography.hazmat.primitives.asymmetric.ec", fromlist=["x"]).generate_private_key(__import__("cryptography.hazmat.primitives.asymmetric.ec", fromlist=["x"]).SECP256R1()), algorithm="ES256", headers={"kid": "member-local-1"}))
T(S, "GET", D, "alg=none 토큰", 401, token=alg_none(p1))
T(S, "GET", D, "Bearer 아닌 방식", 401, headers={"Authorization": "Basic " + p1})
T(S, "GET", D, "자녀 열쇠(기기 확인 전)", {401, 200}, token=K["key1"], headers={"X-Device-Marker": "qa-marker-x"}, note="자녀 열쇠도 허용 창구인지 확인")
dl = jb(call(S, "GET", D, token=p1)).get("devices", [])
print("  p1 devices:", [d["device_id"][-2:] for d in dl])
# 남의 부부 기기 끊기 시도(IDOR)
DC = "/devices/{device_id}/disconnect"
T(S, "POST", DC, "남의 부부 기기(부부2 기기3)를 부부1이 끊기 -> 403", 403, path=f"/devices/{dev(3)}/disconnect", token=p1)
T(S, "POST", DC, "없는 기기", 404, path=f"/devices/{uuid.uuid4()}/disconnect", token=p1)
T(S, "POST", DC, "토큰 없음", 401, path=f"/devices/{dev(2)}/disconnect")
T(S, "POST", DC, "기기 번호 형식 오류", {400, 404}, path="/devices/not-a-uuid/disconnect", token=p1)
# 남의 기기가 실제로 살아 있는지 확인
chk = call(S, "POST", "/auth/pin-login", json_body={"device_id": dev(3), "pin": PIN})
check("API-013", S, "/auth/pin-login", "POST", "IDOR 시도 뒤에도 남의 기기 3 로그인 가능(끊기지 않음)", chk, 200)
r = T(S, "POST", DC, "내 부부 기기(배우자 기기 2) 끊기", 200, path=f"/devices/{dev(2)}/disconnect", token=p1)
chk = call(S, "POST", "/auth/pin-login", json_body={"device_id": dev(2), "pin": PIN})
check("API-013", S, "/auth/pin-login", "POST", "끊은 기기는 이후 로그인 거부(401)", chk, 401)
# 끊긴 기기의 기존 접근 토큰은? (기기 묶음 토큰의 즉시 무효화 확인)
r = call(S, "GET", "/me/info", token=p2)
observe("API-027", S, "/me/info", "GET", "기기 끊은 뒤 그 기기의 기존 접근 토큰(최대 15분 유효)", r, "200이면 만료까지 살아 있음, 401이면 즉시 무효")
T(S, "POST", DC, "이미 끊긴 기기 재끊기(멱등)", {200, 404, 409}, path=f"/devices/{dev(2)}/disconnect", token=p1)

# ---------- 자녀 링크
CL = "/child-link"; DV = "/child-link/device-verification"
M1 = "qa-marker-" + uuid.uuid4().hex[:6]
F1 = "qa-first-" + uuid.uuid4().hex[:6]
T(S, "GET", CL, "처음 여는 기기는 확인 없이 통과(첫 기기 등록)", 200, token=K["key1"], headers={"X-Device-Marker": F1})
T(S, "GET", CL, "기기 표식 없음", {400, 401}, token=K["key1"])
n_before = len(sms_for("01000001001"))
T(S, "GET", CL, "첫 기기와 다른 휴대폰(확인 필요)", 401, token=K["key1"], headers={"X-Device-Marker": M1})
T(S, "GET", CL, "열쇠 없음", 401, headers={"X-Device-Marker": M1})
T(S, "GET", CL, "만료된 열쇠(자녀 2)", 401, token=K["key3"], headers={"X-Device-Marker": M1})
T(S, "GET", CL, "폐기된 열쇠(자녀 4)", 401, token=K["key4"], headers={"X-Device-Marker": M1})
T(S, "GET", CL, "부모님 토큰으로", 401, token=p1, headers={"X-Device-Marker": M1})
end = time.time() + 8
while len(sms_for("01000001001")) <= n_before and time.time() < end: time.sleep(0.3)
code = None
for x in reversed(sms_for("01000001001")):
    m = re.search(r"확인번호는 (\d{6})", x)
    if m: code = m.group(1); break
if len(sms_for("01000001001")) <= n_before: code = "864209"  # 시드 test-data.md 1.2: 유효 번호가 있으면 새 문자를 보내지 않음
T(S, "POST", DV, "표식 없음", {400, 401}, token=K["key1"], json_body={"verification_code": code or "000000"})
T(S, "POST", DV, "코드 형식 오류", 400, token=K["key1"], headers={"X-Device-Marker": M1}, json_body={"verification_code": "1"})
T(S, "POST", DV, "열쇠 없음", 401, headers={"X-Device-Marker": M1}, json_body={"verification_code": "123456"})
T(S, "POST", DV, "틀린 코드", 400 , token=K["key1"], headers={"X-Device-Marker": M1}, json_body={"verification_code": "000000" if code != "000000" else "111111"}, note="명세: 400 계열")
r = T(S, "POST", DV, "정상 기기 확인", 200, token=K["key1"], headers={"X-Device-Marker": M1}, json_body={"verification_code": code}, extra=lambda r: (jb(r).get("verified") is True, "verified!=true"))
T(S, "GET", CL, "기기 확인 뒤 정상", 200, token=K["key1"], headers={"X-Device-Marker": M1})
# 다른 표식으로는 다시 확인 필요 (표식이 열쇠에만 묶이지 않음)
T(S, "GET", CL, "다른 표식은 다시 확인 필요", 401, token=K["key1"], headers={"X-Device-Marker": "qa-other-marker"})
# 잠김: 자녀 7(key7)
M7 = "qa-marker7-" + uuid.uuid4().hex[:6]
call(S, "GET", CL, token=K["key7"], headers={"X-Device-Marker": "qa-first7-" + uuid.uuid4().hex[:5]})
call(S, "GET", CL, token=K["key7"], headers={"X-Device-Marker": M7}); time.sleep(1.5)
lk = None
for i in range(8):
    rr = call(S, "POST", DV, token=K["key7"], headers={"X-Device-Marker": M7}, json_body={"verification_code": "000001"})
    if rr.status_code == 423: lk = i + 1; break
check(api_id(S, "POST", DV), S, DV, "POST", f"틀린 기기 확인번호 반복 -> 423 ({lk}번째)", rr, 423)

# 자녀 1 열쇠는 이제 기기 확인됨: 연결 요청
CR = "/child-link/connection-requests"
hdr = {"X-Device-Marker": M1}
T(S, "GET", D, "자녀 열쇠로 끊을 수 있는 기기 목록", 200, token=K["key1"], headers=hdr)
T(S, "GET", CR, "정상 조회", 200, token=K["key1"], headers=hdr)
T(S, "GET", CR, "열쇠 없음", 401)
T(S, "POST", CR, "열쇠 없음", 401, json_body={"parent_ids": [person(3)], "child_name": "김", "child_appellation": "아들"})
T(S, "POST", CR, "필드 누락", 400, token=K["key1"], headers=hdr, json_body={"parent_ids": [person(3)]})
T(S, "POST", CR, "부모 목록 비어 있음", 400, token=K["key1"], headers=hdr, json_body={"parent_ids": [], "child_name": "김", "child_appellation": "아들"})
T(S, "POST", CR, "자녀 이름 21자", 400, token=K["key1"], headers=hdr, json_body={"parent_ids": [person(3)], "child_name": "가"*21, "child_appellation": "아들"})
T(S, "POST", CR, "없는 부모 번호", 404, token=K["key1"], headers=hdr, json_body={"parent_ids": [str(uuid.uuid4())], "child_name": "김", "child_appellation": "아들"})
T(S, "POST", CR, "부모 번호 형식 오류", {400, 404}, token=K["key1"], headers=hdr, json_body={"parent_ids": ["x"], "child_name": "김", "child_appellation": "아들"})
# IDOR: 자녀 1은 부부1(부모1·2)과만 관계. 부부8 부모 15에게 요청?
rr = T(S, "POST", CR, "관계 없는 부모(부부8 부모15)에게 연결 요청 -> 거부 기대", {403, 404}, token=K["key1"], headers=hdr, json_body={"parent_ids": [person(15)], "child_name": "김", "child_appellation": "아들"}, note="IDOR 점검: 201이면 임의 부모에게 요청 가능")
T(S, "POST", "/child-link/reissue", "정상(존재하는 자녀 번호)", 202, path="/child-link/reissue", json_body={"child_phone_number": "01000001002"})
r_unk = T(S, "POST", "/child-link/reissue", "모르는 번호도 같은 응답(번호 노출 방지)", 202, path="/child-link/reissue", json_body={"child_phone_number": new_phone(77)})
T(S, "POST", "/child-link/reissue", "번호 형식 오류", 400, path="/child-link/reissue", json_body={"child_phone_number": "x"})
got = None
for i in range(12):
    rr = call(S, "POST", "/child-link/reissue", json_body={"child_phone_number": "01000001005"})
    if rr.status_code == 429: got = i + 1; break
if got: check("API-021", S, "/child-link/reissue", "POST", f"재발급 반복 -> 429 ({got}번째)", rr, 429)
else: observe(api_id(S, "POST", "/child-link/reissue"), S, "/child-link/reissue", "POST", "재발급 12회 반복", rr, "429 미발생: 요청 제한 구현 없음(스팸 문자 발송 가능성, 게이트웨이 확인 필요)")

# ---------- 내 연결 요청 (부모3: 대기 2건)
MC = "/me/connection-requests"
r = T(S, "GET", MC, "정상(부모3 앞 대기 1건)", 200, token=p3, extra=lambda r: (len(jb(r).get("requests", [])) == 1, f"건수 {len(jb(r).get('requests', []))}"))
req4 = jb(call(S, "GET", MC, token=p4)).get("requests", [])
reqs = jb(r).get("requests", [])
T(S, "GET", MC, "토큰 없음", 401)
rid = reqs[0]["request_id"] if reqs else str(uuid.uuid4())
RS = "/me/connection-requests/{request_id}/response"
T(S, "POST", RS, "남의 요청(부모4)이 부모3 앞으로 온 요청에 응답 -> 거부", {403, 404, 409}, path=f"/me/connection-requests/{rid}/response", token=p4, json_body={"accept": True}, note="IDOR: 요청 수신자는 부모3 하나")
T(S, "POST", RS, "다른 부부(부모1)가 응답", {403, 404, 409}, path=f"/me/connection-requests/{rid}/response", token=p1, json_body={"accept": True})
still = [x["request_id"] for x in jb(call(S, "GET", MC, token=p3)).get("requests", [])]
rec(S, "POST", RS, "남의 응답 시도 뒤에도 요청이 대기 상태 그대로", rid in still, "상태가 바뀜(IDOR)")
T(S, "POST", RS, "필드 누락", 400, path=f"/me/connection-requests/{rid}/response", token=p3, json_body={})
T(S, "POST", RS, "accept 숫자 2", 400, path=f"/me/connection-requests/{rid}/response", token=p3, json_body={"accept": 2})
T(S, "POST", RS, "accept null", 400, path=f"/me/connection-requests/{rid}/response", token=p3, json_body={"accept": None})
if req4:
    T(S, "POST", RS, "accept 문자열 'no'(엄격 검증 기대)", 400, path=f"/me/connection-requests/{req4[0]['request_id']}/response", token=p4, json_body={"accept": "no"}, note="불리언 칸에 문자열이 통과하면 느슨한 형변환")
T(S, "POST", RS, "없는 요청", 404, path=f"/me/connection-requests/{uuid.uuid4()}/response", token=p3, json_body={"accept": True})
T(S, "POST", RS, "토큰 없음", 401, path=f"/me/connection-requests/{rid}/response", json_body={"accept": True})
T(S, "POST", RS, "수락", 200, path=f"/me/connection-requests/{rid}/response", token=p3, json_body={"accept": True}, extra=lambda r: (jb(r).get("status") == "ACCEPTED", "상태"))
T(S, "POST", RS, "이미 응답함 재호출 409", 409, path=f"/me/connection-requests/{rid}/response", token=p3, json_body={"accept": True})
if req4:
    chk4 = call(S, "GET", MC, token=p4)
    if jb(chk4).get("requests"):
        T(S, "POST", RS, "거절(부모4)", 200, path=f"/me/connection-requests/{req4[0]['request_id']}/response", token=p4, json_body={"accept": False}, extra=lambda r: (jb(r).get("status") == "REJECTED", "상태"))

# ---------- 공개 범위
VS = "/me/visibility-settings"
r = T(S, "GET", VS, "정상", 200, token=p1)
ch = jb(r).get("children", [])
T(S, "GET", VS, "토큰 없음", 401)
if ch:
    cid = ch[0]["child_id"]
    T(S, "PATCH", VS, "항목 끄기", 200, token=p1, json_body={"child_id": cid, "item": "REST_COUNT", "enabled": False}, extra=lambda r: (any(i["item"] == "REST_COUNT" and i["enabled"] is False for i in jb(r).get("items", [])), "반영 안 됨"))
    r2 = jb(call(S, "GET", VS, token=p1)).get("children", [])
    ok = any(c["child_id"] == cid and any(i["item"] == "REST_COUNT" and not i["enabled"] for i in c["items"]) for c in r2)
    rec(S, "GET", VS, "끈 값이 다시 읽을 때 유지됨", ok, "저장 안 됨")
    T(S, "PATCH", VS, "항목 enum 오류", 400, token=p1, json_body={"child_id": cid, "item": "LOCATION", "enabled": True})
    T(S, "PATCH", VS, "enabled 문자열", 400, token=p1, json_body={"child_id": cid, "item": "REST_COUNT", "enabled": "no"})
    T(S, "PATCH", VS, "토큰 없음", 401, json_body={"child_id": cid, "item": "REST_COUNT", "enabled": True})
    T(S, "PATCH", VS, "관계 없는 자녀(자녀7)", {404, 409, 403}, token=p1, json_body={"child_id": "d0000000-0000-4000-8000-000000000007", "item": "REST_COUNT", "enabled": True}, note="IDOR: 연결 안 된 자녀 설정 변경 불가 기대(명세 400/401/409)")
    T(S, "PATCH", VS, "원복", 200, token=p1, json_body={"child_id": cid, "item": "REST_COUNT", "enabled": True})

# ---------- 지역 · 내 정보 · 권리 요청
RG = "/couples/me/region"
T(S, "PUT", RG, "정상", 200, token=p1, json_body={"region_code": "SEOUL-SOUTH"})
T(S, "PUT", RG, "형식 오류(소문자)", 400, token=p1, json_body={"region_code": "seoul"})
T(S, "PUT", RG, "목록에 없는 지역(SEOUL 단독, 형식은 맞음)", {400, 200}, token=p1, json_body={"region_code": "SEOUL"}, note="명세 pattern만 통과하면 허용. 지역 목록 대조 여부 관찰")
call(S, "PUT", RG, token=p1, json_body={"region_code": "SEOUL-NORTH"})
T(S, "PUT", RG, "필드 누락", 400, token=p1, json_body={})
T(S, "PUT", RG, "토큰 없음", 401, json_body={"region_code": "SEOUL-NORTH"})
T(S, "PUT", RG, "같은 값 다시(버전 증가 여부 관찰)", 200, token=p1, json_body={"region_code": "SEOUL-NORTH"})
T(S, "GET", "/me/info", "정상", 200, token=p1); T(S, "GET", "/me/info", "토큰 없음", 401)
T(S, "GET", "/me/info", "자녀 열쇠로 부모 창구 -> 거부", 401, token=K["key1"], headers=hdr)
RR = "/me/rights-requests"
T(S, "POST", RR, "정상(위치 이용 내역)", 201, token=p1, json_body={"request_type": "LOCATION_USAGE_HISTORY", "memo": "열람 요청"})
T(S, "POST", RR, "종류 enum 오류", 400, token=p1, json_body={"request_type": "HACK"})
T(S, "POST", RR, "메모 201자", 400, token=p1, json_body={"request_type": "CORRECTION", "memo": "가"*201})
T(S, "POST", RR, "토큰 없음", 401, json_body={"request_type": "CORRECTION"})
T(S, "POST", RR, "메모에 스크립트", 201, token=p1, json_body={"request_type": "CORRECTION", "memo": "<img src=x onerror=alert(1)>"})

# ---------- 운영자
OL = "/admin/auth/local-login"
T(S, "POST", OL, "정상 ops-course", 200, json_body={"operator_id": "ops-course", "access_code": ops_pw("ops-course")})
T(S, "POST", OL, "정상 ops-rights", 200, json_body={"operator_id": "ops-rights", "access_code": ops_pw("ops-rights")})
T(S, "POST", OL, "필드 누락", 400, json_body={"operator_id": "ops-course"})
T(S, "POST", OL, "출입번호 7자(최소 8자 위반)", 400, json_body={"operator_id": "ops-course", "access_code": "1234567"})
T(S, "POST", OL, "없는 운영자(번호 노출 방지로 401 기대)", 401, json_body={"operator_id": "nobody", "access_code": "abcdefgh1234"})
T(S, "POST", OL, "틀린 출입번호", 401, json_body={"operator_id": "ops-course", "access_code": "wrongcode1234"})
T(S, "POST", OL, "SQL 문자열 운영자 아이디", {401, 404, 400}, json_body={"operator_id": "' OR '1'='1", "access_code": "' OR '1'='1' --"})
fake = "qa-op-" + uuid.uuid4().hex[:5]; lk = None
for i in range(8):
    rr = call(S, "POST", OL, json_body={"operator_id": fake, "access_code": "wrongcode1234"})
    if rr.status_code == 429: lk = i + 1; break
check(api_id(S, "POST", OL), S, OL, "POST", f"틀린 출입번호 반복 -> 잠김(429) {lk}번째", rr, 429)
T(S, "POST", OL, "다른 운영자는 영향 없음(ops-rights 정상 로그인)", 200, json_body={"operator_id": "ops-rights", "access_code": ops_pw("ops-rights")})
oc, orr = ops_login("ops-course"), ops_login("ops-rights")
AR = "/admin/rights-requests"
r = T(S, "GET", AR, "권리 담당 정상", 200, token=orr, extra=lambda r: (len(jb(r).get("requests", [])) >= 45, f"건수 {len(jb(r).get('requests', []))}(시드 45건 + 시험 중 접수)"))
allreq = jb(r).get("requests", [])
T(S, "GET", AR, "상태 필터 RECEIVED", 200, token=orr, params={"status": "RECEIVED"}, extra=lambda r: (all(x["status"] == "RECEIVED" for x in jb(r).get("requests", [])), "필터 불일치"))
T(S, "GET", AR, "상태 필터 enum 오류", 400, token=orr, params={"status": "ZZZ"})
T(S, "GET", AR, "코스 담당 역할로 -> 403", 403, token=oc)
T(S, "GET", AR, "부모님 토큰으로 -> 401/403", {401, 403}, token=p1)
T(S, "GET", AR, "토큰 없음", 401)
recv = [x for x in allreq if x["status"] == "RECEIVED"]
RESOL = "/admin/rights-requests/{request_id}/resolution"
if recv:
    q = recv[-1]
    base = f"/admin/rights-requests/{q['request_id']}/resolution"
    T(S, "POST", RESOL, "코스 담당 역할 -> 403", 403, path=base, token=oc, json_body={"identity_verified": True, "resolution_note": "x"})
    T(S, "POST", RESOL, "토큰 없음", 401, path=base, json_body={"identity_verified": True, "resolution_note": "x"})
    T(S, "POST", RESOL, "필드 누락", 400, path=base, token=orr, json_body={"resolution_note": "x"})
    T(S, "POST", RESOL, "처리 메모 501자", 400, path=base, token=orr, json_body={"identity_verified": True, "resolution_note": "가"*501})
    T(S, "POST", RESOL, "없는 요청", 404, path=f"/admin/rights-requests/{uuid.uuid4()}/resolution", token=orr, json_body={"identity_verified": True, "resolution_note": "x"})
    T(S, "POST", RESOL, "본인 확인 안 됨(false)", {400, 409, 422}, path=base, token=orr, json_body={"identity_verified": False, "resolution_note": "x"}, note="명세 확인: 본인 확인 없이 처리 가능한지")
    # false 가 200이면 이후 409 시험이 어긋나므로 상태 재조회
    r = T(S, "POST", RESOL, "정상 처리", {200, 409}, path=base, token=orr, json_body={"identity_verified": True, "resolution_note": "QA 처리"})
    T(S, "POST", RESOL, "이미 처리됨 -> 409", 409, path=base, token=orr, json_body={"identity_verified": True, "resolution_note": "QA 재처리"})

# ---------- 내부 창구
WC = "/internal/couples/{couple_id}/walking-conditions"; NT = "/internal/couples/{couple_id}/notification-targets"
st_c = service_token("course-service", "member"); st_o = service_token("outing-service", "member")
for tmpl in (WC, NT):
    nm = "걷기 조건" if tmpl == WC else "알림 대상"
    pth = lambda c: tmpl.replace("{couple_id}", c)
    T(S, "GET", tmpl, f"{nm}: 코스 서비스 토큰 정상", 200, path=pth(couple(1)), token=st_c)
    T(S, "GET", tmpl, f"{nm}: 나들이 서비스 토큰 정상", 200, path=pth(couple(1)), token=st_o)
    T(S, "GET", tmpl, f"{nm}: 토큰 없음", 401, path=pth(couple(1)))
    T(S, "GET", tmpl, f"{nm}: 사람(부모님) 토큰 거부", 401, path=pth(couple(1)), token=p1)
    T(S, "GET", tmpl, f"{nm}: 운영자 토큰 거부", 401, path=pth(couple(1)), token=oc)
    T(S, "GET", tmpl, f"{nm}: 변조 서비스 토큰", 401, path=pth(couple(1)), token=tamper(st_c))
    T(S, "GET", tmpl, f"{nm}: 만료 서비스 토큰", 401, path=pth(couple(1)), token=service_token("course-service", "member", ttl=-30))
    T(S, "GET", tmpl, f"{nm}: 받는 쪽(aud) 다른 토큰", 401, path=pth(couple(1)), token=service_token("course-service", "course"))
    T(S, "GET", tmpl, f"{nm}: 허용 목록에 없는 호출자", {401, 403}, path=pth(couple(1)), token=service_token("hacker-service", "member"))
    T(S, "GET", tmpl, f"{nm}: 없는 부부", 404, path=pth(couple(99)), token=st_c)
    T(S, "GET", tmpl, f"{nm}: 부부 번호 형식 오류", {400, 404}, path=pth("zzz"), token=st_c)
for cn, exp in [(1, "BOTH"), (3, "ONE"), (4, "NONE")]:
    r = call(S, "GET", WC.replace("{couple_id}", couple(cn)), token=st_c)
    check("API-034", S, WC, "GET", f"동의 상태 부부{cn} = {exp}", r, 200, extra=lambda r, e=exp: (jb(r).get("consent_status") == e, f"consent_status={jb(r).get('consent_status')}"))
r = call(S, "GET", WC.replace("{couple_id}", couple(1)), token=st_c)
check("API-034", S, WC, "GET", "부부1 약한 쪽 체력 = LOW(가장 낮은 쪽)", r, 200, extra=lambda r: (jb(r).get("weaker_fitness_level") == "LOW", str(jb(r).get("weaker_fitness_level"))))
save()
