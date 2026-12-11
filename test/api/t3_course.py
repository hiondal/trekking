"""코스 서비스 18개"""
import sys, hashlib; sys.path.insert(0, "/Users/dreamondal/workspace/trekking/test/api")
from lib import *
S = "course"
p1, p3, p6, p5 = ptoken(1), ptoken(3), ptoken(11), ptoken(5)
oc, orr = ops_login("ops-course"), ops_login("ops-rights")
K = child_keys()
T(S, "GET", "/health", "정상", 200); T(S, "GET", "/ready", "정상", 200)

# ---------- 추천
RC = "/courses/recommendations"
r = T(S, "GET", RC, "부부1 정상", 200, token=p1)
b = jb(r); print("  cards:", [c["course_name"] for c in b.get("cards", [])], b.get("order_source"), b.get("fallback_reason"))
ids = [c["course_id"] for c in b.get("cards", [])]
rec(S, "GET", RC, "체력 한도 초과 코스(단풍 능선길 4)가 부부1(약한 쪽 LOW) 추천에서 제외됨", course(4) not in ids, "제외 안 됨")
rec(S, "GET", RC, "통제 코스(5) 추천 제외", course(5) not in ids, "통제 코스가 추천에 노출")
rec(S, "GET", RC, "73시간 지난 통제 정보 코스(6) 추천 제외(확인 불가)", course(6) not in ids, "확인 불가 코스 노출")
T(S, "GET", RC, "토큰 없음", 401)
T(S, "GET", RC, "변조 토큰", 401, token=tamper(p1))
T(S, "GET", RC, "만료 토큰", 401, token=forge_human(p1, exp_delta=-5))
T(S, "GET", RC, "자녀 열쇠로 부모 창구 -> 거부(결함 시 200)", 401, token=K["key1"])
T(S, "GET", RC, "운영자 토큰으로 부모 창구 -> 거부", {401, 403}, token=oc)
T(S, "GET", RC, "서비스 토큰으로 부모 창구 -> 거부", {401, 403}, token=service_token("outing-service", "course"))
r = T(S, "GET", RC, "부부3(남부) 호우 특보 띠", 200, token=p5, extra=lambda r: (True, ""))
print("  couple3 weather:", jb(r).get("weather", {}).get("has_severe_warning"), jb(r).get("weather", {}).get("warning_types"))
rec(S, "GET", RC, "부부3 남부 호우 특보가 응답에 표시됨", jb(r).get("weather", {}).get("has_severe_warning") is True, "특보 표시 누락(걷는 중 안전 안내)")
r = T(S, "GET", RC, "부부6(빈 상태) 정상", 200, token=p6)
T(S, "GET", RC, "부부2 정상", 200, token=p3)

# ---------- 담은 코스 / 상세 / 담기
SV = "/courses/saved"
T(S, "GET", SV, "정상", 200, token=p1, extra=lambda r: (len(jb(r).get("items", [])) == 3, f"건수 {len(jb(r).get('items', []))}(시드 3)"))
T(S, "GET", SV, "토큰 없음", 401)
CD = "/courses/{course_id}"
T(S, "GET", CD, "정상 코스1", 200, path=f"/courses/{course(1)}", token=p1)
T(S, "GET", CD, "통제 코스5 상세(조회는 가능, 통제 표시)", {200, 404}, path=f"/courses/{course(5)}", token=p1)
T(S, "GET", CD, "거리 미확인 코스31(UNCONFIRMED 표시 허용)", 200, path=f"/courses/{course(31)}", token=p1)
r = T(S, "GET", CD, "없는 코스", 404, path=f"/courses/{uuid.uuid4()}", token=p1)
T(S, "GET", CD, "코스 번호 형식 오류", 400, path="/courses/not-a-uuid", token=p1)
T(S, "GET", CD, "토큰 없음", 401, path=f"/courses/{course(1)}")
T(S, "GET", CD, "SQL 문자열 코스 번호", {400, 404}, path="/courses/1'%20OR%20'1'='1", token=p1)
PS = "/courses/{course_id}/saved"
T(S, "PUT", PS, "정상(날짜 있음)", 200, path=f"/courses/{course(2)}/saved", token=p1, json_body={"planned_date": "2026-12-20"})
T(S, "PUT", PS, "같은 요청 반복(멱등)", 200, path=f"/courses/{course(2)}/saved", token=p1, json_body={"planned_date": "2026-12-20"})
chk = jb(call(S, "GET", SV, token=p1)).get("items", [])
rec(S, "PUT", PS, "담기 반복해도 목록에 한 번만", sum(1 for i in chk if i["course_id"] == course(2)) == 1, "중복 담김")
T(S, "PUT", PS, "날짜 null", 200, path=f"/courses/{course(3)}/saved", token=p1, json_body={"planned_date": None})
T(S, "PUT", PS, "날짜 형식 오류", 400, path=f"/courses/{course(3)}/saved", token=p1, json_body={"planned_date": "내일"})
T(S, "PUT", PS, "날짜 13월", 400, path=f"/courses/{course(3)}/saved", token=p1, json_body={"planned_date": "2026-13-40"})
T(S, "PUT", PS, "없는 코스", 404, path=f"/courses/{uuid.uuid4()}/saved", token=p1, json_body={"planned_date": None})
T(S, "PUT", PS, "코스 번호 형식 오류", 400, path="/courses/zzz/saved", token=p1, json_body={})
T(S, "PUT", PS, "토큰 없음", 401, path=f"/courses/{course(2)}/saved", json_body={})
# 부부 간 분리: 부부2가 담은 것이 부부1 목록에 안 보임
T(S, "PUT", PS, "부부2가 코스 담기", 200, path=f"/courses/{course(11)}/saved", token=p3, json_body={"planned_date": None})
s1 = [i["course_id"] for i in jb(call(S, "GET", SV, token=p1)).get("items", [])]
rec(S, "GET", SV, "남의 부부가 담은 코스가 내 목록에 안 섞임(IDOR)", course(11) not in s1, "다른 부부 담기가 노출")

IT = "/courses/interests"
T(S, "POST", IT, "정상", 200, token=p1, json_body={"feature_code": "WEEKLY_PICK"})
T(S, "POST", IT, "설정에 없는 기능 코드(형식은 맞음)", 400, token=p1, json_body={"feature_code": "NOTIFY_ME"})
T(S, "POST", IT, "소문자 코드", 400, token=p1, json_body={"feature_code": "notify"})
T(S, "POST", IT, "1글자", 400, token=p1, json_body={"feature_code": "A"})
T(S, "POST", IT, "51자", 400, token=p1, json_body={"feature_code": "A" + "B" * 50})
T(S, "POST", IT, "필드 누락", 400, token=p1, json_body={})
T(S, "POST", IT, "토큰 없음", 401, json_body={"feature_code": "WEEKLY_PICK"})
T(S, "POST", IT, "같은 요청 반복", 200, token=p1, json_body={"feature_code": "WEEKLY_PICK"})

# ---------- 쉼터 제보
RP = "/courses/{course_id}/shelters/{shelter_id}/reports"
rp = lambda c, s: f"/courses/{course(c)}/shelters/{shelter(c, s)}/reports"
rid = str(uuid.uuid4())
r = T(S, "POST", RP, "정상 제보(잠김)", 201, path=rp(1, 1), token=p1, json_body={"report_type": "LOCKED", "report_id": rid})
r = T(S, "POST", RP, "같은 제보 번호 반복(멱등)", {201, 200, 409}, path=rp(1, 1), token=p1, json_body={"report_type": "LOCKED", "report_id": rid})
T(S, "POST", RP, "종류 enum 오류", 400, path=rp(1, 1), token=p1, json_body={"report_type": "BROKEN", "report_id": str(uuid.uuid4())})
T(S, "POST", RP, "제보 번호 누락", 400, path=rp(1, 1), token=p1, json_body={"report_type": "GONE"})
T(S, "POST", RP, "다른 코스의 쉼터 번호", 404, path=f"/courses/{course(1)}/shelters/{shelter(2, 1)}/reports", token=p1, json_body={"report_type": "GONE", "report_id": str(uuid.uuid4())})
T(S, "POST", RP, "없는 쉼터", 404, path=f"/courses/{course(1)}/shelters/{uuid.uuid4()}/reports", token=p1, json_body={"report_type": "GONE", "report_id": str(uuid.uuid4())})
T(S, "POST", RP, "토큰 없음", 401, path=rp(1, 1), json_body={"report_type": "GONE", "report_id": str(uuid.uuid4())})
T(S, "POST", RP, "코스 번호 형식 오류", 400, path="/courses/x/shelters/y/reports", token=p1, json_body={"report_type": "GONE", "report_id": str(uuid.uuid4())})

# ---------- 길 정보 묶음 (공개)
MF = "/bundles/manifest.json"
r = T(S, "GET", MF, "공개 호출", 200)
man = jb(r)
live = [c for c in man.get("courses", []) if c["course_id"] == course(1)]
rec(S, "GET", MF, "대표 코스1 묶음이 목록에 있음", bool(live), "없음")
BC = "/bundles/courses/{course_id}/{bundle_version}.json"
if live:
    v = live[0]["version"]
    r = T(S, "GET", BC, "코스1 묶음", 200, path=f"/bundles/courses/{course(1)}/{v}.json")
    body = r.content
    rec(S, "GET", BC, "받은 파일의 sha256 == manifest 값(무결성)", hashlib.sha256(body).hexdigest() == live[0]["sha256"], "해시 불일치")
    rec(S, "GET", BC, "받은 파일 크기 == manifest size_bytes", len(body) == live[0]["size_bytes"], f"{len(body)} != {live[0]['size_bytes']}")
T(S, "GET", BC, "없는 버전", 404, path=f"/bundles/courses/{course(1)}/999.json")
T(S, "GET", BC, "묶음 없는 코스(4)", 404, path=f"/bundles/courses/{course(4)}/1.json")
T(S, "GET", BC, "버전 문자", {404, 400}, path=f"/bundles/courses/{course(1)}/abc.json")
T(S, "GET", BC, "경로 이동 시도", {404, 400}, path=f"/bundles/courses/..%2F..%2F.env/1.json")
cv = man.get("config", {}).get("version", 1)
BF = "/bundles/config/{config_version}.json"
r = T(S, "GET", BF, "설정 묶음", 200, path=f"/bundles/config/{cv}.json")
rec(S, "GET", BF, "설정 묶음 sha256 일치", hashlib.sha256(r.content).hexdigest() == man["config"]["sha256"], "해시 불일치")
T(S, "GET", BF, "없는 설정 판", 404, path="/bundles/config/9999.json")
sec = ["secret", "password", "private", "api_key", "SECRET"]
rec(S, "GET", BF, "설정 묶음에 비밀 값 없음", not any(x in r.text for x in sec), "비밀 단어 포함")

# ---------- 운영자
AP = "/admin/photos/upload-keys"
T(S, "POST", AP, "정상", 200, token=oc, json_body={"file_count": 2, "content_type": "image/jpeg"}, extra=lambda r: (len(jb(r).get("keys", [])) == 2, "키 수"))
T(S, "POST", AP, "21장", 400, token=oc, json_body={"file_count": 21, "content_type": "image/jpeg"})
T(S, "POST", AP, "0장", 400, token=oc, json_body={"file_count": 0, "content_type": "image/jpeg"})
T(S, "POST", AP, "gif 형식", 400, token=oc, json_body={"file_count": 1, "content_type": "image/gif"})
T(S, "POST", AP, "토큰 없음", 401, json_body={"file_count": 1, "content_type": "image/jpeg"})
T(S, "POST", AP, "권리 담당 역할 -> 403", 403, token=orr, json_body={"file_count": 1, "content_type": "image/jpeg"})
T(S, "POST", AP, "부모님 토큰 -> 거부", {401, 403}, token=p1, json_body={"file_count": 1, "content_type": "image/jpeg"})
pk = jb(call(S, "POST", AP, token=oc, json_body={"file_count": 1, "content_type": "image/jpeg"})).get("keys", [{}])[0]
up = None
if pk.get("upload_url"):
    up = client.put(pk["upload_url"], content=b"\xff\xd8\xff\xe0QA", headers={"Content-Type": "image/jpeg"})
    rec(S, "POST", AP, "받은 올리기 주소로 실제 업로드", up.status_code in (200, 204), f"업로드 {up.status_code}")

CS = "/admin/control-status"
T(S, "GET", CS, "정상", 200, token=oc)
T(S, "GET", CS, "토큰 없음", 401); T(S, "GET", CS, "권리 담당 -> 403", 403, token=orr); T(S, "GET", CS, "부모님 토큰 -> 거부", {401, 403}, token=p1)
CC = "/admin/courses/{course_id}/control-checks"
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
cc = lambda c: f"/admin/courses/{course(c)}/control-checks"
good = {"source_type": "FOREST_FIRE_RESTRICTION", "is_controlled": True, "checked_at": now, "official_notice_url": "https://example.com/notice"}
r = T(S, "POST", CC, "산불 통제 입력(코스3)", 200, path=cc(3), token=oc, json_body=good, extra=lambda r: (jb(r).get("control_status") == "CONTROLLED", f"status={jb(r).get('control_status')}"))
# 안전 핵심: 통제 입력 즉시 걷기 시작 차단 + 추천 제외
stt = service_token("outing-service", "course")
d = call(S, "GET", f"/internal/courses/{course(3)}/departure-check", token=stt, params={"bundle_version": 1})
rec(S, "GET", "/internal/courses/{course_id}/departure-check", "통제 입력 직후 출발 확인이 즉시 차단(CONTROLLED)", jb(d).get("departure_allowed") is False and jb(d).get("block_reason") == "CONTROLLED", f"{d.text[:120]}")
rc = jb(call(S, "GET", RC, token=p1)).get("cards", [])
rec(S, "GET", RC, "통제 입력 직후 추천에서 코스3 제외", course(3) not in [c["course_id"] for c in rc], "통제 코스가 추천에 남음")
r = T(S, "POST", CC, "통제 해제 입력(복원)", 200, path=cc(3), token=oc, json_body=dict(good, is_controlled=False), extra=lambda r: (jb(r).get("control_status") == "NOT_CONTROLLED", f"status={jb(r).get('control_status')}"))
T(S, "POST", CC, "같은 입력 반복(status_changed=false)", 200, path=cc(3), token=oc, json_body=dict(good, is_controlled=False), extra=lambda r: (jb(r).get("status_changed") is False, f"changed={jb(r).get('status_changed')}"))
T(S, "POST", CC, "출처 enum 오류", 400, path=cc(3), token=oc, json_body=dict(good, source_type="RUMOR"))
T(S, "POST", CC, "확인 시각 형식 오류", 400, path=cc(3), token=oc, json_body=dict(good, checked_at="어제"))
T(S, "POST", CC, "공고 주소 누락", 400, path=cc(3), token=oc, json_body={k: v for k, v in good.items() if k != "official_notice_url"})
T(S, "POST", CC, "미래 확인 시각(내일)", {400, 200}, path=cc(3), token=oc, json_body=dict(good, is_controlled=False, checked_at=(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")), note="미래 시각 허용 여부 관찰")
T(S, "POST", CC, "없는 코스", 404, path=f"/admin/courses/{uuid.uuid4()}/control-checks", token=oc, json_body=good)
T(S, "POST", CC, "토큰 없음", 401, path=cc(3), json_body=good)
T(S, "POST", CC, "권리 담당 -> 403", 403, path=cc(3), token=orr, json_body=good)
T(S, "POST", CC, "부모님 토큰 -> 거부", {401, 403}, path=cc(3), token=p1, json_body=good)
T(S, "POST", CC, "공고 주소 javascript 스킴", {400, 200}, path=cc(3), token=oc, json_body=dict(good, is_controlled=False, official_notice_url="javascript:alert(1)"), note="주소 형식 검증 여부 관찰")

RL = "/admin/shelters/recheck-list"
r = T(S, "GET", RL, "정상", 200, token=oc)
T(S, "GET", RL, "토큰 없음", 401); T(S, "GET", RL, "권리 담당 -> 403", 403, token=orr)
items = jb(r).get("items", [])
RK = "/admin/shelters/{shelter_id}/rechecks"
rk = lambda c, s: f"/admin/shelters/{shelter(c, s)}/rechecks"
today = datetime.date.today().isoformat()
body = {"checked_date": today, "availability": "AVAILABLE", "photo_keys": [pk.get("photo_key", "course/x.jpg")], "resolved_report_group_ids": []}
T(S, "POST", RK, "정상 재확인(코스2 쉼터3)", 200, path=rk(2, 3), token=oc, json_body=body)
T(S, "POST", RK, "같은 요청 반복", 200, path=rk(2, 3), token=oc, json_body=body)
T(S, "POST", RK, "availability enum 오류", 400, path=rk(2, 3), token=oc, json_body=dict(body, availability="MAYBE"))
T(S, "POST", RK, "날짜 형식 오류", 400, path=rk(2, 3), token=oc, json_body=dict(body, checked_date="오늘"))
T(S, "POST", RK, "없는 쉼터", 404, path=f"/admin/shelters/{uuid.uuid4()}/rechecks", token=oc, json_body=body)
T(S, "POST", RK, "사진 없이(photo_keys 비어 있음) -> 400", 400, path=rk(2, 3), token=oc, json_body=dict(body, photo_keys=[]))
T(S, "POST", RK, "처리 대상 제보 묶음 번호가 없는 값", {422, 400, 404}, path=rk(2, 3), token=oc, json_body=dict(body, resolved_report_group_ids=[str(uuid.uuid4())]))
T(S, "POST", RK, "토큰 없음", 401, path=rk(2, 3), json_body=body)
T(S, "POST", RK, "권리 담당 -> 403", 403, path=rk(2, 3), token=orr, json_body=body)
T(S, "POST", RK, "미래 날짜", {422, 400}, path=rk(2, 3), token=oc, json_body=dict(body, checked_date=(datetime.date.today() + datetime.timedelta(days=30)).isoformat()), note="명세 422: 미래 확인일은 막아야 함")

# ---------- 코스 등록 (multipart)
AC = "/admin/courses"
gpx = '<?xml version="1.0"?><gpx version="1.1" creator="qa"><trk><trkseg>' + "".join(f'<trkpt lat="{37.60 + i*0.001}" lon="{127.01 + i*0.001}"><ele>100</ele></trkpt>' for i in range(10)) + "</trkseg></trk></gpx>"
nm = "QA시험길" + uuid.uuid4().hex[:4]
def payload(**kw):
    p = {"course_name": nm, "region_code": "SEOUL-NORTH",
         "segments": [{"order": 1, "from_point_ref": "START", "to_point_ref": "s1", "standard_minutes": 20, "measured_by": "QA", "measured_date": today},
                      {"order": 2, "from_point_ref": "s1", "to_point_ref": "END", "standard_minutes": 25, "measured_by": "QA", "measured_date": today}],
         "shelters": [{"client_ref": "s1", "shelter_type": "BENCH", "name": "QA벤치", "location": {"lat": 37.605, "lng": 127.015}, "is_off_course": False, "availability": "AVAILABLE", "photo_keys": [], "checked_by": "QA", "checked_date": today}],
         "photo_keys": [pk.get("photo_key", "course/x.jpg")], "checked_by": "QA", "checked_date": today, "measured_season": "WINTER",
         "control_sources": [{"source_type": "FOREST_FIRE_RESTRICTION", "source_ref": None, "official_site_url": None}]}
    p.update(kw); return p
def reg(pl, g=gpx, tok=None):
    files = {"gpx_file": ("route.gpx", g.encode() if isinstance(g, str) else g, "application/gpx+xml")}
    data = {"payload": json.dumps(pl, ensure_ascii=False)}
    h = {"Authorization": f"Bearer {tok}", "X-Request-Id": str(uuid.uuid4())} if tok else {}
    r = client.post(BASE[S] + AC, files=files, data=data, headers=h); return r
r = reg(payload(), tok=oc); check(api_id(S, "POST", AC), S, AC, "POST", "정상 등록", r, 201)
r = reg(payload(), tok=None); check(api_id(S, "POST", AC), S, AC, "POST", "토큰 없음", r, 401)
r = reg(payload(), tok=orr); check(api_id(S, "POST", AC), S, AC, "POST", "권리 담당 -> 403", r, 403)
r = reg(payload(), tok=p1); check(api_id(S, "POST", AC), S, AC, "POST", "부모님 토큰 -> 거부", r, {401, 403})
seg41 = payload(course_name="QA41" + uuid.uuid4().hex[:4]); seg41["segments"][0]["standard_minutes"] = 41
r = reg(seg41, tok=oc); check(api_id(S, "POST", AC), S, AC, "POST", "쉴곳 사이 41분 -> 422 + 부족 목록", r, 422, extra=lambda r: (bool(jb(r).get("deficiencies")), "deficiencies 없음"))
seg40 = payload(course_name="QA40" + uuid.uuid4().hex[:4]); seg40["segments"][0]["standard_minutes"] = 40
r = reg(seg40, tok=oc); check(api_id(S, "POST", AC), S, AC, "POST", "쉴곳 사이 40분 -> 통과(경계)", r, 201)
off = payload(course_name="QAoff" + uuid.uuid4().hex[:4]); off["shelters"][0].update(shelter_type="TOILET", is_off_course=True)
r = reg(off, tok=oc); check(api_id(S, "POST", AC), S, AC, "POST", "코스 밖 화장실 접근로 없음 -> 422", r, 422)
r = reg(payload(), tok=oc); check(api_id(S, "POST", AC), S, AC, "POST", "같은 이름 코스에 구별 이름 없음 -> 422", r, 422)
nc = payload(course_name="QAnc" + uuid.uuid4().hex[:4], control_sources=[]); r = reg(nc, tok=oc)
check(api_id(S, "POST", AC), S, AC, "POST", "통제 정보 출처 비어 있음 -> 막음(400/422)", r, {400, 422})
ns = payload(course_name="QAns" + uuid.uuid4().hex[:4]); del ns["segments"][0]["standard_minutes"]; r = reg(ns, tok=oc)
check(api_id(S, "POST", AC), S, AC, "POST", "표준시간 누락 -> 막음(400/422)", r, {400, 422})
r = client.post(BASE[S] + AC, data={"payload": json.dumps(payload(), ensure_ascii=False)}, headers={"Authorization": f"Bearer {oc}"})
check(api_id(S, "POST", AC), S, AC, "POST", "경로 파일 없음 -> 400", r, {400, 422})
r = client.post(BASE[S] + AC, files={"gpx_file": ("route.gpx", gpx.encode(), "application/gpx+xml")}, data={"payload": "{깨진 json"}, headers={"Authorization": f"Bearer {oc}"})
check(api_id(S, "POST", AC), S, AC, "POST", "payload 가 JSON 아님 -> 400", r, {400, 422})
r = reg(payload(course_name="QAbig" + uuid.uuid4().hex[:4]), g=b"<gpx>" + b"A" * (5 * 1024 * 1024 + 10) + b"</gpx>", tok=oc)
check(api_id(S, "POST", AC), S, AC, "POST", "경로 파일 5MB 초과 -> 413", r, 413)
r = reg(payload(course_name="QAbad" + uuid.uuid4().hex[:4]), g="이건 GPX 가 아님", tok=oc)
check(api_id(S, "POST", AC), S, AC, "POST", "GPX 아닌 파일 -> 400/422", r, {400, 422})
r = reg(payload(course_name="QAxml" + uuid.uuid4().hex[:4]), g='<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><gpx>&e;</gpx>', tok=oc)
check(api_id(S, "POST", AC), S, AC, "POST", "XML 외부 개체(XXE) 시도 -> 거부, 파일 내용 노출 없음", r, {400, 422}, extra=lambda r: ("root:" not in r.text, "etc/passwd 내용 노출"))
r = reg(payload(course_name="QA지역" + uuid.uuid4().hex[:3], region_code="MARS"), tok=oc)
check(api_id(S, "POST", AC), S, AC, "POST", "존재하지 않는 지역 코드(MARS) 등록 -> 막음 기대", r, {400, 422}, note="명세: 지역 목록은 설정 묶음과 같은 값")

# ---------- 내부
DC = "/internal/courses/{course_id}/departure-check"
dc = lambda c: f"/internal/courses/{course(c)}/departure-check"
T(S, "GET", DC, "코스1 출발 가능", 200, path=dc(1), token=stt, params={"bundle_version": 1}, extra=lambda r: (jb(r).get("departure_allowed") is True, "차단됨"))
T(S, "GET", DC, "통제 코스5 -> CONTROLLED 차단", 200, path=dc(5), token=stt, params={"bundle_version": 1}, extra=lambda r: (jb(r).get("departure_allowed") is False and jb(r).get("block_reason") == "CONTROLLED", f"{jb(r).get('block_reason')}"))
T(S, "GET", DC, "73시간 코스6 -> 확인 불가 차단", 200, path=dc(6), token=stt, params={"bundle_version": 1}, extra=lambda r: (jb(r).get("departure_allowed") is False, f"allowed={jb(r).get('departure_allowed')}"))
T(S, "GET", DC, "71시간 코스7 -> 아직 유효(허용)", 200, path=dc(7), token=stt, params={"bundle_version": 1}, extra=lambda r: (jb(r).get("departure_allowed") is True, f"allowed={jb(r).get('departure_allowed')}"))
T(S, "GET", DC, "bundle_version 누락", 400, path=dc(1), token=stt)
T(S, "GET", DC, "bundle_version 문자", 400, path=dc(1), token=stt, params={"bundle_version": "abc"})
T(S, "GET", DC, "없는 코스", 404, path=f"/internal/courses/{uuid.uuid4()}/departure-check", token=stt, params={"bundle_version": 1})
T(S, "GET", DC, "코스 번호 형식 오류", 400, path="/internal/courses/zz/departure-check", token=stt, params={"bundle_version": 1})
T(S, "GET", DC, "토큰 없음", 401, path=dc(1), params={"bundle_version": 1})
T(S, "GET", DC, "부모님 토큰 거부", {401, 403}, path=dc(1), token=p1, params={"bundle_version": 1})
T(S, "GET", DC, "운영자 토큰 거부", {401, 403}, path=dc(1), token=oc, params={"bundle_version": 1})
T(S, "GET", DC, "변조 서비스 토큰", 401, path=dc(1), token=tamper(stt), params={"bundle_version": 1})
T(S, "GET", DC, "만료 서비스 토큰", 401, path=dc(1), token=service_token("outing-service", "course", ttl=-30), params={"bundle_version": 1})
T(S, "GET", DC, "받는 쪽(aud) 다른 토큰", 401, path=dc(1), token=service_token("outing-service", "member"), params={"bundle_version": 1})
T(S, "GET", DC, "허용 목록 밖 호출자(course-service)", 403, path=dc(1), token=service_token("course-service", "course"), params={"bundle_version": 1}, note="명세: S-2는 outing-service만")
T(S, "GET", DC, "허용 목록 밖 호출자(member-service)", 403, path=dc(1), token=service_token("member-service", "course"), params={"bundle_version": 1})
save()
