"""나들이 서비스 32개"""
import sys; sys.path.insert(0, "/Users/dreamondal/workspace/trekking/test/api")
from lib import *
S = "outing"
p1, p2, p3, p4, p5 = ptoken(1), ptoken(2), ptoken(3), ptoken(4), ptoken(5)
p11, p12, p13, p15 = ptoken(11), ptoken(12), ptoken(13), ptoken(15)
p16 = forge_parent(16, 8, 16); p14 = forge_parent(14, 7, 14)
oc, orr = ops_login("ops-course"), ops_login("ops-rights")
K = child_keys()
T(S, "GET", "/health", "정상", 200); T(S, "GET", "/ready", "정상", 200)
GOOD_CV = "2026.12-v1"
def start_body(c=1, bv=1, req=None, pace=12, ack=None):
    b = {"course_id": course(c), "bundle_version": bv, "start_request_id": req or str(uuid.uuid4()), "pacesetter_person_id": person(pace)}
    if ack is not None: b["weather_warning_acknowledged"] = ack
    return b

LC = "/outings/{outing_id}/locations"
base_t = datetime.datetime.now(datetime.timezone.utc)
def pts(n, start=1, acc=15.0, lat=37.6, lng=127.0):
    return {"points": [{"seq": start + i, "recorded_at": iso(base_t, -300 + i * 5), "lat": lat + i * 0.0001, "lng": lng + i * 0.0001, "accuracy_meters": acc, "active": True} for i in range(n)]}
# ================= 시작 =================
OS = "/outings"
T(S, "POST", OS, "토큰 없음", 401, json_body=start_body())
T(S, "POST", OS, "변조 토큰", 401, token=tamper(p11), json_body=start_body())
T(S, "POST", OS, "만료 토큰", 401, token=forge_human(p11, exp_delta=-5), json_body=start_body())
T(S, "POST", OS, "필드 누락", 400, token=p11, json_body={"course_id": course(1)})
T(S, "POST", OS, "코스 번호 형식 오류", 400, token=p11, json_body=dict(start_body(), course_id="x"))
T(S, "POST", OS, "bundle_version 문자", 400, token=p11, json_body=dict(start_body(), bundle_version="a"))
T(S, "POST", OS, "start_request_id 형식 오류", 400, token=p11, json_body=dict(start_body(), start_request_id="1"))
def must_reject(label, body, tok, expect, note=""):
    """거절돼야 하는 시작 요청. 만약 나들이가 실제로 만들어졌다면 결함으로 기록하고 시드를 되돌림"""
    rr = call(S, "POST", OS, token=tok, json_body=body)
    made = rr.status_code in (200, 201) and bool(jb(rr).get("outing_id"))
    check(api_id(S, "POST", OS), S, OS, "POST", label, rr, expect, schema_path=False, note=note, extra=(lambda r: (not made, "거절돼야 하는데 나들이가 만들어짐")))
    if made: reload_data()
must_reject("다른 부부 사람을 판정 기준으로(부모1)", start_body(pace=1), p11, {400, 403, 404, 409}, "IDOR: 남의 부부 사람 번호")
must_reject("없는 코스", dict(start_body(), course_id=str(uuid.uuid4())), p11, {400, 404, 409})
must_reject("통제 코스(5) -> 시작 불가", start_body(c=5, bv=1), p11, {400, 409})
must_reject("73시간 지난 통제 정보(6) -> 시작 불가", start_body(c=6, bv=1), p11, {400, 409})
def observe_start(label, body, tok, note):
    rr = call(S, "POST", OS, token=tok, json_body=body)
    made = rr.status_code in (200, 201) and bool(jb(rr).get("outing_id"))
    observe(api_id(S, "POST", OS), S, OS, "POST", label, rr, note + (" -> 나들이가 만들어짐(서버는 막지 않음)" if made else " -> 거절됨"))
    if made: reload_data()
observe_start("길 정보(묶음) 없는 코스 4로 시작", start_body(c=4, bv=1), p11, "TC-16 '걷기 시작 불가'는 화면 몫인지 확인")
observe_start("서버에 없는 묶음 번호 99", start_body(c=1, bv=99), p11, "명세에 묶음 번호 대조 규정 없음")
observe_start("묶음 번호 0", start_body(bv=0), p11, "명세에 최소값 규정 없음")
observe_start("묶음 번호 음수(-3)", start_body(bv=-3), p11, "코스 서비스 확인이 실패해 departure_check=UNVERIFIED로 만들어질 수 있음")
# 특보(남부 호우) : 부부3 = 부모5
sr = str(uuid.uuid4())
r = T(S, "POST", OS, "호우 특보 + 확인 안 함 -> 만들지 않고 확인 요구", {200, 201}, token=p5, json_body=start_body(c=22, req=sr, pace=5), schema_path=OS,
      extra=lambda r: (jb(r).get("result") == "WEATHER_WARNING_CONFIRM_REQUIRED" and jb(r).get("outing_id") in (None, ""), f"result={jb(r).get('result')} outing_id={jb(r).get('outing_id')}"))
chk = call(S, "GET", "/outings/invitations", token=p5)
r = T(S, "POST", OS, "같은 요청 번호 + 그래도 시작(true)", {201, 200}, token=p5, json_body=start_body(c=22, req=sr, pace=5, ack=True), extra=lambda r: (jb(r).get("result") in ("CREATED", "JOINED_EXISTING") and jb(r).get("weather_warning") is True and bool(jb(r).get("outing_id")), f"{r.text[:150]}"))
o5 = jb(r).get("outing_id")

# 정상 시작: 부부6
sid = str(uuid.uuid4())
r = T(S, "POST", OS, "정상 시작(부모11, 판정 기준 부모12)", 201, token=p11, json_body=start_body(req=sid, pace=12), extra=lambda r: (jb(r).get("result") == "CREATED" and jb(r).get("departure_check") == "CONFIRMED" and jb(r).get("status") == "WAITING_PARTNER", r.text[:200]))
O = jb(r).get("outing_id")
r = T(S, "POST", OS, "같은 시작 요청 번호 반복(멱등)", {200, 201}, token=p11, json_body=start_body(req=sid, pace=12), extra=lambda r: (jb(r).get("outing_id") == O, f"새 나들이 생김? {r.text[:120]}"))
r = T(S, "POST", OS, "다른 요청 번호로 또 시작 -> 기존 나들이로 안내(두 개 생김 0건)", {200, 201}, token=p11, json_body=start_body(pace=12), extra=lambda r: (jb(r).get("outing_id") == O, "새 나들이가 만들어짐"))
rec(S, "POST", OS, "이미 있는 나들이로 안내할 때 result=JOINED_EXISTING(명세)", jb(r).get("result") == "JOINED_EXISTING", f"result={jb(r).get('result')} status={r.status_code}")
IV = "/outings/invitations"
r = T(S, "GET", IV, "배우자(부모12)에게 초대 보임", 200, token=p12, extra=lambda r: (any(i["outing_id"] == O for i in jb(r).get("invitations", [])), "초대 없음"))
r = T(S, "POST", OS, "배우자(부모12)가 시작 시도 -> 기존 나들이로 안내", {200, 201}, token=p12, json_body=start_body(pace=12), extra=lambda r: (jb(r).get("outing_id") == O, r.text[:150]))
# 나쁜 입력: 서버 5xx 금지 점검
for lab, b in [("course_id SQL 문자열", dict(start_body(), course_id="1' OR '1'='1")), ("본문 배열", [1, 2]), ("start_request_id 1000자", dict(start_body(), start_request_id="x" * 1000))]:
    rr = call(S, "POST", OS, token=p11, json_body=b)
    check(api_id(S, "POST", OS), S, OS, "POST", f"{lab}: 5xx 아님", rr, {400, 422, 409, 200, 201}, schema_path=False)

IV = "/outings/invitations"
r = T(S, "GET", IV, "시작한 본인(부모11)은 초대 목록에 없음", 200, token=p11, extra=lambda r: (all(i["outing_id"] != O for i in jb(r).get("invitations", [])), "본인에게 초대 노출"))
r = T(S, "GET", IV, "남의 부부(부모1)에게 내 초대 안 보임(IDOR)", 200, token=p1, extra=lambda r: (all(i["outing_id"] != O for i in jb(r).get("invitations", [])), "남의 초대 노출"))
T(S, "GET", IV, "토큰 없음", 401)
T(S, "GET", IV, "시드: 부모14에게 초대(120) 보임", 200, token=p14, extra=lambda r: (any(i["outing_id"] == outing(120) for i in jb(r).get("invitations", [])), r.text[:120]))

OD = "/outings/{outing_id}"
T(S, "GET", OD, "시작한 부모11 조회", 200, path=f"/outings/{O}", token=p11)
T(S, "GET", OD, "배우자 조회", 200, path=f"/outings/{O}", token=p12)
T(S, "GET", OD, "남의 부부(부모1) 조회 -> 404(IDOR)", 404, path=f"/outings/{O}", token=p1)
T(S, "GET", OD, "남의 부부(부모3) 진행 중 나들이를 부모11이 조회 -> 404", 404, path=f"/outings/{outing(110)}", token=p11)
T(S, "GET", OD, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}", token=p11)
T(S, "GET", OD, "번호 형식 오류", {404, 400}, path="/outings/zzz", token=p11)
T(S, "GET", OD, "토큰 없음", 401, path=f"/outings/{O}")
T(S, "GET", OD, "자녀 열쇠로 부모 창구 -> 거부", 401, path=f"/outings/{outing(1)}", token=K["key1"])
# 상대 위치가 응답에 나오는 경우 동의 숨김 확인(진행 중 110)
r = call(S, "GET", f"/outings/{outing(110)}", token=p3)
rec(S, "GET", OD, "진행 중 응답에 내 정보와 상대 정보 구분(relation ME/PARTNER) 존재", {x["relation"] for x in jb(r).get("participants", [])} == {"ME", "PARTNER"}, "relation 구분 없음")

# ================= 준비 =================
RD = "/outings/{outing_id}/readiness"
rdy = {"location_consent_version": GOOD_CV, "permissions_granted": True, "location_visible_to_partner": True}
T(S, "POST", RD, "토큰 없음", 401, path=f"/outings/{O}/readiness", json_body=rdy)
T(S, "POST", RD, "필드 누락", 400, path=f"/outings/{O}/readiness", token=p12, json_body={"permissions_granted": True})
r = call(S, "POST", f"/outings/{O}/readiness", token=p12, json_body=dict(rdy, location_consent_version="1999.01-v0"))
observe(api_id(S, "POST", RD), S, RD, "POST", "위치 동의 판이 현재와 다른 값(1999.01-v0)", r, f"{r.status_code}: 서버가 동의 판을 대조하지 않으면 확인자료에 임의 값이 남음" if r.status_code == 200 else f"{r.status_code} 거절")
T(S, "POST", RD, "version 이 숫자", 400, path=f"/outings/{O}/readiness", token=p12, json_body=dict(rdy, location_consent_version=5))
T(S, "POST", RD, "permissions_granted 문자열 'yes'(엄격 검증 기대)", 400, path=f"/outings/{O}/readiness", token=p12, json_body=dict(rdy, permissions_granted="yes"))
T(S, "POST", RD, "남의 부부(부모1)가 준비 시도", {403, 404}, path=f"/outings/{O}/readiness", token=p1, json_body=rdy)
T(S, "POST", RD, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/readiness", token=p12, json_body=rdy)
# 권한 허용 안 함 -> 상대가 준비해도 시작되면 안 됨
r = call(S, "POST", f"/outings/{O}/readiness", token=p12, json_body=dict(rdy, permissions_granted=False))
rec(S, "POST", RD, "휴대폰 위치 권한을 허용 안 한 사람(permissions_granted=false)은 준비 완료로 안 침", r.status_code in (400, 409, 403) or jb(r).get("status") in ("WAITING_PARTNER", "WAITING_READY"), f"{r.status_code} {r.text[:120]}")
r = call(S, "POST", f"/outings/{O}/readiness", token=p11, json_body=rdy)
rec(S, "POST", RD, "한 분 권한 거부 상태에서 상대가 준비해도 나들이가 시작 안 됨", jb(r).get("status") != "IN_PROGRESS", f"status={jb(r).get('status')} (권한 없이 걷기 시작)")
rd16 = call(S, "POST", f"/outings/{outing(130)}/readiness", token=p15, json_body=rdy)
r = call(S, "POST", f"/outings/{outing(130)}/readiness", token=p16, json_body=rdy)
observe(api_id(S, "POST", RD), S, RD, "POST", "위치 동의 철회한 부모16이 준비(시드 130)", r, f"{r.status_code} status={jb(r).get('status')}: 서버는 동의 철회를 대조하지 않음(철회 뒤 점은 작업자가 버림)")
p16pts = call(S, "POST", f"/outings/{outing(130)}/locations", token=p16, json_body=pts(3, 1, ))
time.sleep(6)
n16 = sql("outing_db", f"select count(*) from location_point where outing_id='{outing(130)}' and person_id='{person(16)}'")
rec(S, "POST", LC if False else "/outings/{outing_id}/locations", "위치 동의 철회한 부모16의 위치 점은 저장 안 됨(NFR-C03)", n16 == "0", f"저장된 점 {n16}개")
r = T(S, "POST", RD, "배우자 권한 허용으로 다시 준비 -> 진행 중", 200, path=f"/outings/{O}/readiness", token=p12, json_body=rdy, extra=lambda r: (jb(r).get("status") == "IN_PROGRESS", r.text[:120]))

T(S, "POST", RD, "진행 중 다시 준비 호출(멱등/거절)", {200, 409}, path=f"/outings/{O}/readiness", token=p11, json_body=rdy)

# ================= 위치 =================
LC = "/outings/{outing_id}/locations"
base_t = datetime.datetime.now(datetime.timezone.utc)
def pts(n, start=1, acc=15.0, lat=37.6, lng=127.0):
    return {"points": [{"seq": start + i, "recorded_at": iso(base_t, -300 + i * 5), "lat": lat + i * 0.0001, "lng": lng + i * 0.0001, "accuracy_meters": acc, "active": True} for i in range(n)]}
lc = f"/outings/{O}/locations"
T(S, "POST", LC, "정상 5점", 202, path=lc, token=p11, json_body=pts(5))
T(S, "POST", LC, "같은 점 다시(멱등)", 202, path=lc, token=p11, json_body=pts(5))
T(S, "POST", LC, "토큰 없음", 401, path=lc, json_body=pts(1))
T(S, "POST", LC, "빈 목록", 400, path=lc, token=p11, json_body={"points": []})
T(S, "POST", LC, "위도 91", 400, path=lc, token=p11, json_body=pts(1, 50, lat=91.0))
T(S, "POST", LC, "경도 -181", 400, path=lc, token=p11, json_body=pts(1, 51, lng=-181.0))
T(S, "POST", LC, "정확도 음수", 400, path=lc, token=p11, json_body=pts(1, 52, acc=-1))
T(S, "POST", LC, "시각 형식 오류", 400, path=lc, token=p11, json_body={"points": [{"seq": 60, "recorded_at": "방금", "lat": 37.6, "lng": 127.0, "accuracy_meters": 10}]})
T(S, "POST", LC, "seq 문자", 400, path=lc, token=p11, json_body={"points": [{"seq": "a", "recorded_at": iso(), "lat": 37.6, "lng": 127.0, "accuracy_meters": 10}]})
T(S, "POST", LC, "점 1000개(과다)", {202, 400, 413, 429}, path=lc, token=p11, json_body=pts(1000, 100), note="상한 정책 관찰")
T(S, "POST", LC, "배우자 위치 올리기", 202, path=lc, token=p12, json_body=pts(2, 1))
T(S, "POST", LC, "남의 부부(부모1)가 내 나들이에 위치 올리기(입구는 202, 저장 단계에서 버려야 함)", {202, 403, 404}, path=lc, token=p1, json_body=pts(1, 900))
T(S, "POST", LC, "없는 나들이(입구는 202)", {202, 404}, path=f"/outings/{uuid.uuid4()}/locations", token=p11, json_body=pts(1))
T(S, "POST", LC, "시작 전 나들이에 위치(입구는 202)", {202, 409, 404, 400, 403}, path=f"/outings/{outing(120)}/locations", token=p13, json_body=pts(1), note="준비 안 된 나들이")
lim = None
for i in range(60):
    rr = call(S, "POST", LC, token=p11, json_body=pts(1, 2000 + i))
    if rr.status_code == 429: lim = i + 1; break
if lim: check(api_id(S, "POST", LC), S, LC, "POST", f"위치 폭주 -> 요청 제한(429) {lim}번째", rr, 429)
else: observe(api_id(S, "POST", LC), S, LC, "POST", "위치 60회 연속 전송", rr, "429 미발생(서버 요청 제한 없음 또는 한도 높음)")
LP = "/outings/{outing_id}/location-pause"
lp = f"/outings/{O}/location-pause"
T(S, "POST", LP, "일시 정지", 200, path=lp, token=p11, json_body={"action": "PAUSE", "pressed_at": iso()}, extra=lambda r: (jb(r).get("paused") is True, "paused"))
T(S, "POST", LP, "다시 시작", 200, path=lp, token=p11, json_body={"action": "RESUME", "pressed_at": iso()}, extra=lambda r: (jb(r).get("paused") is False, "paused"))
T(S, "POST", LP, "action enum 오류", 400, path=lp, token=p11, json_body={"action": "STOP", "pressed_at": iso()})
T(S, "POST", LP, "시각 누락", 400, path=lp, token=p11, json_body={"action": "PAUSE"})
T(S, "POST", LP, "남의 부부", 404, path=lp, token=p1, json_body={"action": "PAUSE", "pressed_at": iso()})
T(S, "POST", LP, "토큰 없음", 401, path=lp, json_body={"action": "PAUSE", "pressed_at": iso()})

# ================= 쉬어가자 =================
RA = "/outings/{outing_id}/rest-alerts"
aid = "alt_qa_" + uuid.uuid4().hex[:6]
ra = f"/outings/{O}/rest-alerts"
bodyra = {"alert_id": aid, "rest_stop_id": "s1", "decided_at": iso(), "target": "STRONGER_FIRST"}
r = T(S, "POST", RA, "정상 알림", 202, path=ra, token=p11, json_body=bodyra)
T(S, "POST", RA, "같은 알림 반복 -> duplicate", 200, path=ra, token=p11, json_body=bodyra, extra=lambda r: (jb(r).get("duplicate") is True, r.text[:100]))
T(S, "POST", RA, "target enum 오류", 400, path=ra, token=p11, json_body=dict(bodyra, alert_id="alt_x2", target="NOBODY"))
T(S, "POST", RA, "알림 번호 누락", 400, path=ra, token=p11, json_body={k: v for k, v in bodyra.items() if k != "alert_id"})
T(S, "POST", RA, "남의 부부", 404, path=ra, token=p1, json_body=dict(bodyra, alert_id="alt_x3"))
T(S, "POST", RA, "토큰 없음", 401, path=ra, json_body=bodyra)
AK = "/outings/{outing_id}/rest-alerts/{alert_id}/ack"
T(S, "POST", AK, "정상 확인", 200, path=f"{ra}/{aid}/ack", token=p12, json_body={"acknowledged_at": iso()}, extra=lambda r: (jb(r).get("status") == "ACKNOWLEDGED", r.text[:100]))
T(S, "POST", AK, "같은 확인 반복(멱등)", 200, path=f"{ra}/{aid}/ack", token=p12, json_body={"acknowledged_at": iso()})
T(S, "POST", AK, "없는 알림", 404, path=f"{ra}/alt_none/ack", token=p12, json_body={"acknowledged_at": iso()})
T(S, "POST", AK, "시각 누락", 400, path=f"{ra}/{aid}/ack", token=p12, json_body={})
T(S, "POST", AK, "남의 부부", 404, path=f"{ra}/{aid}/ack", token=p1, json_body={"acknowledged_at": iso()})
T(S, "POST", AK, "토큰 없음", 401, path=f"{ra}/{aid}/ack", json_body={"acknowledged_at": iso()})
RS = "/outings/{outing_id}/rest-signals"
sg = str(uuid.uuid4()); rs = f"/outings/{O}/rest-signals"
r = T(S, "POST", RS, "우리 쉼 신호", 202, path=rs, token=p12, json_body={"signal_id": sg, "pressed_at": iso(), "distance_to_rest_meters": 120})
T(S, "POST", RS, "같은 신호 반복 -> DUPLICATE", 200, path=rs, token=p12, json_body={"signal_id": sg, "pressed_at": iso()}, extra=lambda r: (jb(r).get("result") == "DUPLICATE", r.text[:100]))
T(S, "POST", RS, "거리 음수", 400, path=rs, token=p12, json_body={"signal_id": str(uuid.uuid4()), "pressed_at": iso(), "distance_to_rest_meters": -5})
T(S, "POST", RS, "신호 번호 누락", 400, path=rs, token=p12, json_body={"pressed_at": iso()})
T(S, "POST", RS, "남의 부부", {403, 404}, path=rs, token=p1, json_body={"signal_id": str(uuid.uuid4()), "pressed_at": iso()})
T(S, "POST", RS, "토큰 없음", 401, path=rs, json_body={"signal_id": str(uuid.uuid4()), "pressed_at": iso()})
RT = "/outings/{outing_id}/rests"
rid = str(uuid.uuid4()); rt = f"/outings/{O}/rests"
T(S, "POST", RT, "쉼 시작 기록", 202, path=rt, token=p11, json_body={"rest_id": rid, "rest_stop_id": "s1", "started_at": iso()})
T(S, "POST", RT, "같은 쉼 반복 -> duplicate", 202, path=rt, token=p11, json_body={"rest_id": rid, "rest_stop_id": "s1", "started_at": iso()}, extra=lambda r: (jb(r).get("duplicate") is True, r.text[:100]))
T(S, "POST", RT, "필드 누락", 400, path=rt, token=p11, json_body={"rest_id": str(uuid.uuid4())})
T(S, "POST", RT, "남의 부부", 404, path=rt, token=p1, json_body={"rest_id": str(uuid.uuid4()), "rest_stop_id": "s1", "started_at": iso()})
T(S, "POST", RT, "토큰 없음", 401, path=rt, json_body={"rest_id": str(uuid.uuid4()), "rest_stop_id": "s1", "started_at": iso()})
# 전파 끊김 뒤 몰아 보내기(시드 110: 걷는 중). started_at 이후 시각의 점을 늦게 보내도 저장돼야 함
d110 = jb(call(S, "GET", f"/outings/{outing(110)}", token=p3))
st = datetime.datetime.fromisoformat(d110["started_at"].replace("Z", "+00:00"))
late = {"points": [{"seq": 880000 + i, "recorded_at": iso(st, 600 + i * 30), "lat": 37.64 + i * 0.0001, "lng": 127.08, "accuracy_meters": 12, "active": True} for i in range(4)]}
T(S, "POST", LC, "전파 끊김 뒤 늦게 도착한 점(걷는 중 시각, 몰아 보내기)", 202, path=f"/outings/{outing(110)}/locations", token=p3, json_body=late)
time.sleep(6)
nl = sql("outing_db", f"select count(*) from location_point where outing_id='{outing(110)}' and seq>=880000")
rec(S, "POST", LC, "늦게 도착한 점 4개가 저장됨(전파 끊김 복구)", nl == "4", f"저장 {nl}개")
T(S, "POST", LC, "같은 몰아 보내기 재전송(멱등) 202", 202, path=f"/outings/{outing(110)}/locations", token=p3, json_body=late)
time.sleep(5)
nl2 = sql("outing_db", f"select count(*) from location_point where outing_id='{outing(110)}' and seq>=880000")
rec(S, "POST", LC, "재전송해도 중복 저장 안 됨", nl2 == "4", f"저장 {nl2}개")
# 알림 조회 / 수신 확인
NF = "/outings/{outing_id}/notifications"
r = T(S, "GET", NF, "배우자(부모12) 알림 조회", 200, path=f"/outings/{O}/notifications", token=p12)
items = jb(r).get("items", []); print("  알림 종류:", [i["notification_type"] for i in items])
rec(S, "GET", NF, "우리 쉼 신호 알림이 상대(부모11)에게 감(REST_SIGNAL)", any(i["notification_type"] == "REST_SIGNAL" for i in jb(call(S, "GET", f"/outings/{O}/notifications", token=p11)).get("items", [])), "신호 알림 없음(걷는 중 안전 안내)")
T(S, "GET", NF, "limit 0", 400, path=f"/outings/{O}/notifications", token=p12, params={"limit": 0})
T(S, "GET", NF, "limit 51(최대 50 초과)", 400, path=f"/outings/{O}/notifications", token=p12, params={"limit": 51})
T(S, "GET", NF, "limit 문자", 400, path=f"/outings/{O}/notifications", token=p12, params={"limit": "x"})
T(S, "GET", NF, "after 형식 오류", {400, 200}, path=f"/outings/{O}/notifications", token=p12, params={"after": "###"})
T(S, "GET", NF, "limit 1 + 다음 쪽", 200, path=f"/outings/{O}/notifications", token=p12, params={"limit": 1})
T(S, "GET", NF, "남의 부부", 404, path=f"/outings/{O}/notifications", token=p1)
T(S, "GET", NF, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/notifications", token=p12)
T(S, "GET", NF, "토큰 없음", 401, path=f"/outings/{O}/notifications")
NR = "/notifications/{notification_id}/receipt"
nid = items[0]["notification_id"] if items else str(uuid.uuid4())
T(S, "POST", NR, "수신 확인", 200, path=f"/notifications/{nid}/receipt", token=p12, json_body={"received_at": iso()})
T(S, "POST", NR, "같은 확인 반복", 200, path=f"/notifications/{nid}/receipt", token=p12, json_body={"received_at": iso()})
T(S, "POST", NR, "시각 누락", 400, path=f"/notifications/{nid}/receipt", token=p12, json_body={})
T(S, "POST", NR, "없는 알림(recorded=false 또는 4xx)", {200, 404}, path=f"/notifications/{uuid.uuid4()}/receipt", token=p12, json_body={"received_at": iso()})
T(S, "POST", NR, "남의 알림(부모1이 부모12 알림 수신 확인) -> 기록 안 됨(recorded=false 또는 4xx)", {403, 404, 200}, path=f"/notifications/{nid}/receipt", token=p1, json_body={"received_at": iso()}, extra=lambda r: (r.status_code != 200 or jb(r).get("recorded") is False, "남의 알림 수신이 기록됨(IDOR)"))
T(S, "POST", NR, "토큰 없음", 401, path=f"/notifications/{nid}/receipt", json_body={"received_at": iso()})
SW = "/outings/{outing_id}/still-walking"
T(S, "POST", SW, "시드: 확인 중(CHECKING)인 부모4가 계속 걷는 중", 200, path=f"/outings/{outing(110)}/still-walking", token=p4, extra=lambda r: (jb(r).get("participant_status") == "WALKING", r.text[:100]))
T(S, "POST", SW, "이미 걷는 중이어도 안전하게 200(멱등)", 200, path=f"/outings/{O}/still-walking", token=p11)
T(S, "POST", SW, "남의 부부", 404, path=f"/outings/{O}/still-walking", token=p1)
T(S, "POST", SW, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/still-walking", token=p11)
T(S, "POST", SW, "토큰 없음", 401, path=f"/outings/{O}/still-walking")

# ================= 마침 =================
FN = "/outings/{outing_id}/finish"
fr = str(uuid.uuid4()); fn = f"/outings/{O}/finish"
fb = {"finish_request_id": fr, "finish_type": "ARRIVAL", "finished_at": iso(), "measured": {"walked_minutes": 85, "distance_meters": 4200, "rest_count": 2}}
T(S, "POST", FN, "토큰 없음", 401, path=fn, json_body=fb)
T(S, "POST", FN, "finish_type enum 오류", 400, path=fn, token=p11, json_body=dict(fb, finish_type="QUIT"))
T(S, "POST", FN, "요청 번호 누락", 400, path=fn, token=p11, json_body={k: v for k, v in fb.items() if k != "finish_request_id"})
T(S, "POST", FN, "걸은 시간 음수", 400, path=fn, token=p11, json_body=dict(fb, finish_request_id=str(uuid.uuid4()), measured={"walked_minutes": -1}))
T(S, "POST", FN, "남의 부부", 404, path=fn, token=p1, json_body=dict(fb, finish_request_id=str(uuid.uuid4())))
T(S, "POST", FN, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/finish", token=p11, json_body=fb)
r = T(S, "POST", FN, "한 분 마침 -> 나들이는 아직 열림", 200, path=fn, token=p11, json_body=fb, extra=lambda r: (jb(r).get("outing_closed") is False and jb(r).get("participant_status") == "FINISHED", r.text[:150]))
T(S, "POST", FN, "같은 마침 요청 반복(멱등)", 200, path=fn, token=p11, json_body=fb)
r = T(S, "POST", FN, "배우자도 마침 -> 나들이 닫힘", 200, path=fn, token=p12, json_body=dict(fb, finish_request_id=str(uuid.uuid4()), measured={"walked_minutes": 85, "distance_meters": 4200, "rest_count": 2}), extra=lambda r: (jb(r).get("outing_closed") is True and jb(r).get("outing_status") == "ENDED", r.text[:150]))
r = T(S, "POST", LC, "닫힌 나들이에 위치 전송(입구는 202, 작업자가 버림)", {202, 409, 404, 400, 403}, path=lc, token=p11, json_body={"points": [{"seq": 777001, "recorded_at": iso(), "lat": 37.7, "lng": 127.1, "accuracy_meters": 5, "active": True}]})
time.sleep(5)
nclosed = sql("outing_db", f"select count(*) from location_point where outing_id='{O}' and seq=777001")
rec(S, "POST", "/outings/{outing_id}/locations", "종료된 나들이 뒤 도착한 위치 점은 저장 안 됨(NFR-C03)", nclosed == "0", f"저장 {nclosed}개")
nother = sql("outing_db", f"select count(*) from location_point where outing_id='{O}' and person_id='{person(1)}'")
rec(S, "POST", "/outings/{outing_id}/locations", "남의 부부(부모1)가 올린 점이 내 나들이에 저장되지 않음(IDOR)", nother == "0", f"부모1 이름으로 {nother}개 저장")
r = T(S, "POST", RA, "닫힌 나들이에 쉬어가자 알림", {409, 404, 400, 202, 200}, path=ra, token=p11, json_body=dict(bodyra, alert_id="alt_after_close"), note="종료 뒤 동작 관찰")
r = T(S, "POST", RS, "닫힌 나들이에 우리 쉼 신호 -> OUTING_CLOSED", {200, 202, 404, 409}, path=rs, token=p12, json_body={"signal_id": str(uuid.uuid4()), "pressed_at": iso()}, extra=lambda r: (jb(r).get("result") in ("OUTING_CLOSED", None), r.text[:100]))

# ================= 결과 · 위치 안내 =================
RE = "/outings/{outing_id}/result"
r = T(S, "GET", RE, "결과(정상 200 또는 저장 중 202)", {200, 202}, path=f"/outings/{O}/result", token=p11)
if r.status_code == 202: time.sleep(2); T(S, "GET", RE, "저장 끝난 뒤 결과", 200, path=f"/outings/{O}/result", token=p11)
T(S, "GET", RE, "남의 부부 -> 404", 404, path=f"/outings/{O}/result", token=p1)
T(S, "GET", RE, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/result", token=p11)
T(S, "GET", RE, "토큰 없음", 401, path=f"/outings/{O}/result")
T(S, "GET", RE, "시드 끝난 나들이(부부1) 결과", {200, 202}, path=f"/outings/{outing(1)}/result", token=p1)
T(S, "GET", RE, "진행 중 나들이 결과", {200, 202, 404, 409}, path=f"/outings/{outing(110)}/result", token=p3)
LN = "/outings/location-notices"
T(S, "GET", LN, "정상", 200, token=p1); T(S, "GET", LN, "토큰 없음", 401)
LS = "/outings/{outing_id}/location-notice/seen"
T(S, "POST", LS, "정상(안내 확인)", 200, path=f"/outings/{outing(1)}/location-notice/seen", token=p1)
T(S, "POST", LS, "남의 부부 나들이", 404, path=f"/outings/{outing(1)}/location-notice/seen", token=p3)
T(S, "POST", LS, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/location-notice/seen", token=p1)
T(S, "POST", LS, "토큰 없음", 401, path=f"/outings/{outing(1)}/location-notice/seen")
MM = "/outings/{outing_id}/memory-map"
T(S, "POST", MM, "추억 지도 남기기(보관 연장)", 200, path=f"/outings/{O}/memory-map", token=p11)
T(S, "POST", MM, "남의 부부", 404, path=f"/outings/{O}/memory-map", token=p1)
T(S, "POST", MM, "아직 안 끝난 나들이(110)", {409, 404}, path=f"/outings/{outing(110)}/memory-map", token=p3)
T(S, "POST", MM, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/memory-map", token=p11)
T(S, "POST", MM, "토큰 없음", 401, path=f"/outings/{O}/memory-map")

# ================= 후기 · 사진 · 설문 =================
RV = "/outings/{outing_id}/reviews/me"
rv = f"/outings/{O}/reviews/me"; rqid = str(uuid.uuid4())
T(S, "PUT", RV, "정상 후기(처음)", 201, path=rv, token=p11, json_body={"request_id": rqid, "message": "좋은 길이었어요", "rating": 5}, extra=lambda r: (jb(r).get("created") is True, r.text[:100]))
T(S, "PUT", RV, "같은 사람 다시 쓰기(수정)", 200, path=rv, token=p11, json_body={"request_id": str(uuid.uuid4()), "message": "다시 써요", "rating": 4}, extra=lambda r: (jb(r).get("created") is False, r.text[:100]))
T(S, "PUT", RV, "같은 요청 번호 반복(멱등)", {200, 201}, path=rv, token=p11, json_body={"request_id": rqid, "message": "다시 써요", "rating": 4})
T(S, "PUT", RV, "메시지 101자", 400, path=rv, token=p11, json_body={"request_id": str(uuid.uuid4()), "message": "가" * 101, "rating": 3})
T(S, "PUT", RV, "메시지 비어 있음", 400, path=rv, token=p11, json_body={"request_id": str(uuid.uuid4()), "message": "", "rating": 3})
T(S, "PUT", RV, "평점 6", 400, path=rv, token=p11, json_body={"request_id": str(uuid.uuid4()), "message": "ok", "rating": 6})
T(S, "PUT", RV, "평점 0", 400, path=rv, token=p11, json_body={"request_id": str(uuid.uuid4()), "message": "ok", "rating": 0})
T(S, "PUT", RV, "평점 null 허용", {200, 201}, path=rv, token=p11, json_body={"request_id": str(uuid.uuid4()), "message": "ok", "rating": None})
T(S, "PUT", RV, "스크립트 문자열", {200, 201}, path=rv, token=p11, json_body={"request_id": str(uuid.uuid4()), "message": "<script>alert(1)</script>", "rating": 3})
T(S, "PUT", RV, "남의 부부", 404, path=rv, token=p1, json_body={"request_id": str(uuid.uuid4()), "message": "x", "rating": 3})
T(S, "PUT", RV, "토큰 없음", 401, path=rv, json_body={"request_id": str(uuid.uuid4()), "message": "x"})
T(S, "PUT", RV, "아직 끝나지 않은 나들이(110)에 후기", {404, 409, 400}, path=f"/outings/{outing(110)}/reviews/me", token=p3, json_body={"request_id": str(uuid.uuid4()), "message": "x", "rating": 3}, note="명세 상태 규정 확인")
PU = "/outings/{outing_id}/photos/upload-keys"; PH = "/outings/{outing_id}/photos"
pid = str(uuid.uuid4()); pu = f"/outings/{O}/photos/upload-keys"
r = T(S, "POST", PU, "정상 올리기 열쇠", 200, path=pu, token=p11, json_body={"photo_id": pid, "file_size_bytes": 5000, "content_type": "image/jpeg"})
pkey = jb(r).get("photo_key")
T(S, "POST", PU, "1MB 초과(명세: 한도 넘으면 409/400)", {400, 409}, path=pu, token=p11, json_body={"photo_id": str(uuid.uuid4()), "file_size_bytes": 1048577, "content_type": "image/jpeg"})
T(S, "POST", PU, "크기 0", 400, path=pu, token=p11, json_body={"photo_id": str(uuid.uuid4()), "file_size_bytes": 0, "content_type": "image/jpeg"})
T(S, "POST", PU, "png 형식(허용 목록 밖)", 400, path=pu, token=p11, json_body={"photo_id": str(uuid.uuid4()), "file_size_bytes": 100, "content_type": "image/png"})
T(S, "POST", PU, "exe 형식", 400, path=pu, token=p11, json_body={"photo_id": str(uuid.uuid4()), "file_size_bytes": 100, "content_type": "application/x-msdownload"})
T(S, "POST", PU, "남의 부부", 404, path=pu, token=p1, json_body={"photo_id": str(uuid.uuid4()), "file_size_bytes": 100, "content_type": "image/jpeg"})
T(S, "POST", PU, "토큰 없음", 401, path=pu, json_body={"photo_id": str(uuid.uuid4()), "file_size_bytes": 100, "content_type": "image/jpeg"})
T(S, "POST", PU, "진행 중 나들이(110)에 사진", {404, 409, 400}, path=f"/outings/{outing(110)}/photos/upload-keys", token=p3, json_body={"photo_id": str(uuid.uuid4()), "file_size_bytes": 100, "content_type": "image/jpeg"})
phr = None
if jb(r).get("upload_url"):
    phr = client.put(jb(r)["upload_url"], content=b"\xff\xd8\xff\xe0" + b"Q" * 100, headers={"Content-Type": "image/jpeg"})
    rec(S, "POST", PU, "받은 주소로 사진 올리기", phr.status_code in (200, 204), f"{phr.status_code}")
T(S, "POST", PH, "정상 등록", 201, path=f"/outings/{O}/photos", token=p11, json_body={"photo_id": pid, "photo_key": pkey or "x"})
T(S, "POST", PH, "같은 사진 번호 반복", {201, 200, 409}, path=f"/outings/{O}/photos", token=p11, json_body={"photo_id": pid, "photo_key": pkey or "x"})
T(S, "POST", PH, "받지 않은 키 등록", {400, 404, 409}, path=f"/outings/{O}/photos", token=p11, json_body={"photo_id": str(uuid.uuid4()), "photo_key": "outing/does-not-exist.jpg"})
r = T(S, "POST", PH, "남의 부부 사진 키 훔쳐 등록(IDOR) -> 거부", {400, 403, 404, 409}, path=f"/outings/{O}/photos", token=p12, json_body={"photo_id": str(uuid.uuid4()), "photo_key": "outing/" + outing(1)[:8] + "/x.jpg"}, note="남의 나들이 사진 키를 내 나들이에 붙이기 시도")
# 부모12가 다른 부부(시드1)의 사진 키로 등록 시도
sk = call(S, "GET", f"/memories/{outing(1)}", token=p1)
T(S, "POST", PH, "사진 5장 한도 이후 등록 관찰", {201, 400, 409}, path=f"/outings/{O}/photos", token=p11, json_body={"photo_id": str(uuid.uuid4()), "photo_key": pkey or "x"})
T(S, "POST", PH, "남의 부부", 404, path=f"/outings/{O}/photos", token=p1, json_body={"photo_id": pid, "photo_key": pkey or "x"})
cnt = None
for i in range(25):
    pid2 = str(uuid.uuid4())
    ru = call(S, "POST", PU, token=p11, path=None, json_body=None) if False else call(S, "POST", f"/outings/{O}/photos/upload-keys", token=p11, json_body={"photo_id": pid2, "file_size_bytes": 100, "content_type": "image/jpeg"})
    if ru.status_code != 200: cnt = (i, "키", ru.status_code); break
    client.put(jb(ru)["upload_url"], content=b"\xff\xd8\xff\xe0" + b"x" * 50, headers={"Content-Type": "image/jpeg"})
    rr2 = call(S, "POST", f"/outings/{O}/photos", token=p11, json_body={"photo_id": pid2, "photo_key": jb(ru)["photo_key"]})
    if rr2.status_code != 201: cnt = (i, "등록", rr2.status_code); break
rec(S, "POST", PU, f"나들이당 사진 20장 한도 -> 409 (실제 {cnt})", cnt is not None and cnt[2] == 409 and 18 <= cnt[0] + 2 <= 21, f"{cnt}")
T(S, "POST", PH, "토큰 없음", 401, path=f"/outings/{O}/photos", json_body={"photo_id": pid, "photo_key": "x"})
SV = "/outings/{outing_id}/survey-answers"
sv = f"/outings/{O}/survey-answers"
T(S, "POST", SV, "정상 답", 201, path=sv, token=p11, json_body={"skipped": False, "walked_together_to_end": True, "held_back": True, "held_back_reason": "COULD_NOT_SAY", "satisfaction": 4})
T(S, "POST", SV, "같은 사람 다시 답 -> 첫 답 유지", 201, path=sv, token=p11, json_body={"skipped": False, "walked_together_to_end": False, "held_back": False, "held_back_reason": None, "satisfaction": 1}, extra=lambda r: (jb(r).get("first_answer_kept") is True, r.text[:100]))
T(S, "POST", SV, "건너뛰기", 201, path=sv, token=p12, json_body={"skipped": True})
T(S, "POST", SV, "만족도 6", 400, path=sv, token=p12, json_body={"skipped": False, "satisfaction": 6})
T(S, "POST", SV, "이유 enum 오류", 400, path=sv, token=p12, json_body={"skipped": False, "held_back_reason": "BORED"})
T(S, "POST", SV, "skipped 누락", 400, path=sv, token=p12, json_body={"satisfaction": 3})
T(S, "POST", SV, "남의 부부", 404, path=sv, token=p1, json_body={"skipped": True})
T(S, "POST", SV, "토큰 없음", 401, path=sv, json_body={"skipped": True})

# ================= 추억 =================
ML = "/memories"
T(S, "GET", ML, "정상(부부1)", 200, token=p1, extra=lambda r: (len(jb(r).get("outings", [])) <= 20 and jb(r).get("total_points") == 1240, f"total_points={jb(r).get('total_points')} 건수 {len(jb(r).get('outings', []))}"))
T(S, "GET", ML, "limit 5", 200, token=p1, params={"limit": 5}, extra=lambda r: (len(jb(r).get("outings", [])) == 5, f"{len(jb(r).get('outings', []))}"))
T(S, "GET", ML, "limit 0", 400, token=p1, params={"limit": 0})
T(S, "GET", ML, "limit 1000", 400, token=p1, params={"limit": 1000})
T(S, "GET", ML, "limit 음수", 400, token=p1, params={"limit": -1})
T(S, "GET", ML, "빈 상태 부부6(시험 후 1건)", 200, token=ptoken(12))
T(S, "GET", ML, "토큰 없음", 401)
ids1 = [o["outing_id"] for o in jb(call(S, "GET", ML, token=p1, params={"limit": 50})).get("outings", [])]
rec(S, "GET", ML, "내 추억 목록에 남의 부부 나들이가 안 섞임", O not in ids1 and outing(110) not in ids1, "다른 부부 나들이 노출")
MD = "/memories/{outing_id}"; MR = "/memories/{outing_id}/route"
r = T(S, "GET", MD, "정상(부부1 나들이1)", 200, path=f"/memories/{outing(1)}", token=p1)
T(S, "GET", MD, "방금 끝낸 나들이(후기·사진 포함)", 200, path=f"/memories/{O}", token=p11)
T(S, "GET", MD, "남의 부부(부모3)가 부부1 추억 조회 -> 404(IDOR)", 404, path=f"/memories/{outing(1)}", token=p3)
T(S, "GET", MD, "없는 나들이", 404, path=f"/memories/{uuid.uuid4()}", token=p1)
T(S, "GET", MD, "토큰 없음", 401, path=f"/memories/{outing(1)}")
T(S, "GET", MD, "자녀 열쇠로 추억 조회 -> 거부", 401, path=f"/memories/{outing(1)}", token=K["key1"])
T(S, "GET", MR, "경로(정상)", 200, path=f"/memories/{outing(1)}/route", token=p1)
T(S, "GET", MR, "남의 부부 경로 -> 404", 404, path=f"/memories/{outing(1)}/route", token=p3)
T(S, "GET", MR, "토큰 없음", 401, path=f"/memories/{outing(1)}/route")
T(S, "GET", MR, "없는 나들이", 404, path=f"/memories/{uuid.uuid4()}/route", token=p1)
T(S, "GET", MR, "자녀 열쇠로 경로(위치 정보) 조회 -> 거부", 401, path=f"/memories/{outing(1)}/route", token=K["key1"])
LK = "/outings/{outing_id}/likes"
T(S, "POST", LK, "좋아요(처음)", {201}, path=f"/outings/{O}/likes", token=p11, extra=lambda r: (jb(r).get("created") is True, r.text[:80]))
T(S, "POST", LK, "좋아요 반복 -> 200 created=false", 200, path=f"/outings/{O}/likes", token=p11, extra=lambda r: (jb(r).get("created") is False, r.text[:80]))
T(S, "POST", LK, "남의 부부", 404, path=f"/outings/{O}/likes", token=p1)
T(S, "POST", LK, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/likes", token=p11)
T(S, "POST", LK, "토큰 없음", 401, path=f"/outings/{O}/likes")
CH = "/outings/{outing_id}/rests/{rest_id}/cheers"
T(S, "GET", CH, "응원 조회(쉼 없음/있음)", 200, path=f"/outings/{O}/rests/{rid}/cheers", token=p11)
T(S, "GET", CH, "남의 부부", 404, path=f"/outings/{O}/rests/{rid}/cheers", token=p1)
T(S, "GET", CH, "없는 나들이", 404, path=f"/outings/{uuid.uuid4()}/rests/{rid}/cheers", token=p11)
T(S, "GET", CH, "토큰 없음", 401, path=f"/outings/{O}/rests/{rid}/cheers")
PT = "/points/history"
T(S, "GET", PT, "정상 1쪽(부부1)", 200, token=p1, params={"page": 1, "size": 20}, extra=lambda r: (len(jb(r).get("items", [])) == 20 and jb(r).get("has_next") is True, f"건수 {len(jb(r).get('items', []))} next={jb(r).get('has_next')}"))
T(S, "GET", PT, "마지막 쪽(9쪽)", 200, token=p1, params={"page": 9, "size": 20}, extra=lambda r: (jb(r).get("has_next") is False, f"next={jb(r).get('has_next')}"))
T(S, "GET", PT, "쪽 0(명세에 최소값 규정 없음, 관찰)", {200, 400}, token=p1, params={"page": 0})
T(S, "GET", PT, "쪽 문자", 400, token=p1, params={"page": "a"})
T(S, "GET", PT, "size 51", 400, token=p1, params={"size": 51})
T(S, "GET", PT, "size 0", 400, token=p1, params={"size": 0})
T(S, "GET", PT, "범위 밖 쪽(9999)", 200, token=p1, params={"page": 9999}, extra=lambda r: (jb(r).get("items") == [], "빈 목록 기대"))
T(S, "GET", PT, "빈 상태", 200, token=ptoken(11))
T(S, "GET", PT, "토큰 없음", 401)

# ================= 자녀 응원 =================
CC = "/child-link/cheers"
ck = K["key6"]
cb = {"request_id": str(uuid.uuid4()), "recipient_parent_id": person(11), "preset_phrase_id": None, "message": "화이팅 엄마", "sender_title": "딸"}
T(S, "POST", CC, "열쇠 없음", 401, json_body=cb)
T(S, "POST", CC, "변조 열쇠", 401, token=tamper(ck), json_body=cb)
T(S, "POST", CC, "부모님 토큰으로 자녀 창구 -> 거부", {401, 403}, token=p1, json_body=cb)
T(S, "POST", CC, "메시지 61자", 400, token=ck, json_body=dict(cb, request_id=str(uuid.uuid4()), message="가" * 61))
T(S, "POST", CC, "보내는 호칭 11자", 400, token=ck, json_body=dict(cb, request_id=str(uuid.uuid4()), sender_title="가" * 11))
T(S, "POST", CC, "요청 번호 누락", 400, token=ck, json_body={k: v for k, v in cb.items() if k != "request_id"})
T(S, "POST", CC, "받는 부모 번호 형식 오류", {400, 403}, token=ck, json_body=dict(cb, request_id=str(uuid.uuid4()), recipient_parent_id="x"))
T(S, "POST", CC, "수락하지 않은 부모(부모5)에게 -> 403", 403, token=ck, json_body=dict(cb, request_id=str(uuid.uuid4()), recipient_parent_id=person(5)))
T(S, "POST", CC, "남의 부부 부모1에게 -> 403", 403, token=ck, json_body=dict(cb, request_id=str(uuid.uuid4()), recipient_parent_id=person(1)))
T(S, "POST", CC, "메시지·문구 둘 다 없음", {400, 201}, token=ck, json_body=dict(cb, request_id=str(uuid.uuid4()), message=None, preset_phrase_id=None), note="명세 확인: 빈 응원 허용 여부")
T(S, "POST", CC, "정상 응원(부모2 수신)", {201, 200}, token=ck, json_body=cb)
T(S, "POST", CC, "같은 요청 번호 반복(멱등, 200)", 200, token=ck, json_body=cb)
for i in range(4):
    rr = call(S, "POST", CC, token=ck, json_body=dict(cb, request_id=str(uuid.uuid4()), message=f"응원 {i}"))
    if rr.status_code == 409: break
check(api_id(S, "POST", CC), S, CC, "POST", f"대기 응원 한도 초과 -> 409 ({i+1}번째)", rr, 409)
T(S, "POST", CC, "만료(자녀2)·폐기(자녀4) 열쇠 거부 -> 401", 401, token=K["key3"], json_body=dict(cb, request_id=str(uuid.uuid4()), recipient_parent_id=person(2)), note="명세: 열쇠 검증은 게이트웨이, 로컬은 서비스가 서명만 확인")
T(S, "POST", CC, "폐기된 열쇠(자녀4) -> 401", 401, token=K["key4"], json_body=dict(cb, request_id=str(uuid.uuid4()), recipient_parent_id=person(5)))
# 응원 메시지 가림(XSS) / 금칙어
T(S, "POST", CC, "스크립트 문자열 메시지", {201, 200, 400, 409}, token=ck, json_body=dict(cb, request_id=str(uuid.uuid4()), message="<script>alert(1)</script>"))

# ================= 운영자 위치 요청 =================
AL = "/admin/location-requests"
alb = {"request_type": "DELETE_LOCATION_HISTORY", "person_id": person(11), "outing_id": None, "base_date": None, "rights_request_id": str(uuid.uuid4())}
T(S, "POST", AL, "토큰 없음", 401, json_body=alb)
T(S, "POST", AL, "권리 담당 정상(위치 기록 삭제)", 200, token=orr, json_body=alb, note="rights_request_id 는 회원 서비스 요청 번호(없는 번호 허용 여부 관찰)")
T(S, "POST", AL, "코스 담당 역할 -> 403", 403, token=oc, json_body=alb)
T(S, "POST", AL, "부모님 토큰 -> 거부", {401, 403}, token=p1, json_body=alb)
T(S, "POST", AL, "종류 enum 오류", 400, token=orr, json_body=dict(alb, request_type="DROP_TABLE"))
T(S, "POST", AL, "권리 요청 번호 누락", 400, token=orr, json_body={k: v for k, v in alb.items() if k != "rights_request_id"})
T(S, "POST", AL, "삭제 대상 사람·나들이 모두 없음", {400, 200}, token=orr, json_body=dict(alb, person_id=None))
T(S, "POST", AL, "동의 철회(부모11)", 200, token=orr, json_body=dict(alb, request_type="WITHDRAW_LOCATION_CONSENT"))
T(S, "POST", AL, "추억 지도 끄기(부모11, 나들이 지정)", 200, token=orr, json_body=dict(alb, request_type="DISABLE_MEMORY_MAP", outing_id=O))
T(S, "POST", AL, "추억 지도 끄기(나들이 번호 없음)", 400, token=orr, json_body=dict(alb, request_type="DISABLE_MEMORY_MAP"))
T(S, "POST", AL, "만료분 일괄 삭제(base_date 있음)", 200, token=orr, json_body={"request_type": "BULK_DELETE_EXPIRED", "base_date": datetime.date.today().isoformat(), "rights_request_id": str(uuid.uuid4())})
T(S, "POST", AL, "만료분 일괄 삭제(base_date 없음)", {400, 200}, token=orr, json_body={"request_type": "BULK_DELETE_EXPIRED", "rights_request_id": str(uuid.uuid4())})
# 철회 뒤 위치 접근
r = call(S, "GET", f"/memories/{O}/route", token=p11)
rec(S, "GET", MR, "위치 동의 철회·추억 지도 끈 뒤 경로 접근 -> available=false 또는 4xx", r.status_code in (404, 403, 410) or (r.status_code == 200 and jb(r).get("available") is False and not jb(r).get("route")), f"{r.status_code} {r.text[:150]}")
r = call(S, "POST", LC, token=p11, json_body=pts(1, 9000))
rec(S, "POST", LC, "위치 동의 철회한 사람의 위치 전송 거부(나들이 이미 종료라 4xx)", r.status_code >= 400, f"{r.status_code}")
save()
