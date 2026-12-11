"""보안 매트릭스: 토큰 종류 × 창구 (IDOR · 권한 혼용 · 토큰 변조)"""
import sys; sys.path.insert(0, "/Users/dreamondal/workspace/trekking/test/api")
from lib import *
p1 = ptoken(1); p3 = ptoken(3)
oc, orr = ops_login("ops-course"), ops_login("ops-rights")
K = child_keys()
# 자녀 열쇠: 첫 기기 등록(자녀6=빈 부부 연결, 부모11·12)
M = {"X-Device-Marker": "qa-sec-" + uuid.uuid4().hex[:5]}
call("member", "GET", "/child-link", token=K["key6"], headers=M)
k = K["key6"]
sv = {"s-course": service_token("course-service", "member"), "s-outing": service_token("outing-service", "course")}
tokens = {"자녀 열쇠": (k, M), "운영자(코스)": (oc, {}), "운영자(권리)": (orr, {}), "서비스 토큰": (sv["s-outing"], {})}
parent_routes = [
    ("member", "GET", "/me/info", None), ("member", "GET", "/me/visibility-settings", None), ("member", "GET", "/me/connection-requests", None),
    ("member", "PUT", "/couples/me/region", {"region_code": "SEOUL-NORTH"}),
    ("member", "POST", "/me/rights-requests", {"request_type": "CORRECTION"}),
    ("course", "GET", "/courses/recommendations", None), ("course", "GET", "/courses/saved", None), ("course", "GET", f"/courses/{course(1)}", None),
    ("course", "PUT", f"/courses/{course(2)}/saved", {"planned_date": None}), ("course", "POST", "/courses/interests", {"feature_code": "WEEKLY_PICK"}),
    ("course", "POST", f"/courses/{course(1)}/shelters/{shelter(1,1)}/reports", {"report_type": "LOCKED", "report_id": str(uuid.uuid4())}),
    ("outing", "GET", "/outings/invitations", None), ("outing", "GET", "/memories", None), ("outing", "GET", f"/memories/{outing(1)}", None),
    ("outing", "GET", f"/memories/{outing(1)}/route", None), ("outing", "GET", "/points/history", None), ("outing", "GET", "/outings/location-notices", None),
    ("outing", "GET", f"/outings/{outing(110)}", None), ("outing", "POST", f"/outings/{outing(110)}/rest-signals", {"signal_id": str(uuid.uuid4()), "pressed_at": iso()}),
    ("outing", "POST", f"/outings/{outing(110)}/locations", {"points": [{"seq": 9, "recorded_at": iso(), "lat": 37.6, "lng": 127.0, "accuracy_meters": 5}]}),
]
def tmpl_of(svc, m, path):
    for p, ops in spec(svc)["paths"].items():
        if m.lower() in ops:
            rx = "^" + re.sub(r"\{[^}]+\}", "[^/]+", p) + "$"
            if re.match(rx, path): return p
bad = []
for label, (tk, hd) in tokens.items():
    for svc, m, path, body in parent_routes:
        r = call(svc, m, path, token=tk, headers=hd, json_body=body)
        tm = tmpl_of(svc, m, path)
        ok = r.status_code in (401, 403)
        rec(svc, m, tm, f"[매트릭스] {label} 토큰으로 부모님 창구 접근 -> 401/403", ok, f"{r.status_code} (접근 허용됨)", status=r.status_code)
        if not ok: bad.append((label, svc, m, tm, r.status_code))
print("\n허용된 조합:", len(bad))
for b in bad: print("  ", b)
# 역방향: 부모님 토큰으로 자녀 · 운영자 · 내부 창구
admin_routes = [("member", "GET", "/admin/rights-requests", None), ("course", "GET", "/admin/control-status", None), ("course", "GET", "/admin/shelters/recheck-list", None),
                ("course", "POST", "/admin/photos/upload-keys", {"file_count": 1, "content_type": "image/jpeg"}),
                ("outing", "POST", "/admin/location-requests", {"request_type": "BULK_DELETE_EXPIRED", "base_date": "2020-01-01", "rights_request_id": str(uuid.uuid4())}),
                ("member", "GET", f"/internal/couples/{couple(1)}/walking-conditions", None), ("member", "GET", f"/internal/couples/{couple(1)}/notification-targets", None),
                ("course", "GET", f"/internal/courses/{course(1)}/departure-check?bundle_version=1", None),
                ("outing", "POST", "/child-link/cheers", {"request_id": str(uuid.uuid4()), "recipient_parent_id": person(1), "message": "x", "sender_title": "딸"}),
                ("member", "GET", "/child-link", None)]
for label, tk in [("부모님", p1), ("토큰 없음", None)]:
    for svc, m, path, body in admin_routes:
        r = call(svc, m, path, token=tk, json_body=body, headers={"X-Device-Marker": "z"})
        tm = tmpl_of(svc, m, path.split("?")[0])
        rec(svc, m, tm, f"[매트릭스] {label}로 운영자·내부·자녀 창구 접근 -> 401/403", r.status_code in (401, 403), f"{r.status_code}", status=r.status_code)
# 코스 담당 ↔ 권리 담당 역할 분리
for svc, m, path, body in [("member", "GET", "/admin/rights-requests", None), ("outing", "POST", "/admin/location-requests", {"request_type": "BULK_DELETE_EXPIRED", "base_date": "2020-01-01", "rights_request_id": str(uuid.uuid4())})]:
    r = call(svc, m, path, token=oc, json_body=body); rec(svc, m, tmpl_of(svc, m, path), "[매트릭스] 코스 담당이 권리 업무 접근 -> 403", r.status_code == 403, str(r.status_code), status=r.status_code)
for svc, m, path, body in [("course", "GET", "/admin/control-status", None), ("course", "POST", "/admin/photos/upload-keys", {"file_count": 1, "content_type": "image/jpeg"})]:
    r = call(svc, m, path, token=orr, json_body=body); rec(svc, m, tmpl_of(svc, m, path), "[매트릭스] 권리 담당이 코스 업무 접근 -> 403", r.status_code == 403, str(r.status_code), status=r.status_code)
# 토큰 변형: 같은 부모 토큰의 변형 5종 x 대표 창구 3
vari = {"서명 변조": tamper(p1), "만료": forge_human(p1, exp_delta=-10), "alg=none": alg_none(p1), "kid 없는 다른 키": jwt.encode(jwt.decode(p1, options={"verify_signature": False}), __import__("cryptography.hazmat.primitives.asymmetric.ec", fromlist=["x"]).generate_private_key(__import__("cryptography.hazmat.primitives.asymmetric.ec", fromlist=["x"]).SECP256R1()), algorithm="ES256"),
        "typ 바꿔치기(운영자 역할 주입, 다른 키)": jwt.encode(dict(jwt.decode(p1, options={"verify_signature": False}), typ="operator", roles=["COURSE_MANAGER", "RIGHTS_HANDLER"]), __import__("cryptography.hazmat.primitives.asymmetric.ec", fromlist=["x"]).generate_private_key(__import__("cryptography.hazmat.primitives.asymmetric.ec", fromlist=["x"]).SECP256R1()), algorithm="ES256", headers={"kid": "member-local-1"}),
        "HS256 로 공개키 서명(알고리즘 혼동)": None}
pub = envfile(ROOT / "member/.env").get("MEMBER_TOKEN_PUBLIC_KEY")
try:
    if pub:
        import hmac, hashlib
        h = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT", "kid": "member-local-1"}).encode()).rstrip(b"=").decode()
        c = jwt.decode(p1, options={"verify_signature": False})
        pl = base64.urlsafe_b64encode(json.dumps(c).encode()).rstrip(b"=").decode()
        sig = base64.urlsafe_b64encode(hmac.new(pem(pub).encode(), f"{h}.{pl}".encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
        vari["HS256 로 공개키 서명(알고리즘 혼동)"] = f"{h}.{pl}.{sig}"
except Exception as e:
    print("HS256 변형 생성 실패:", e)
for lab, tk in vari.items():
    if tk is None: continue
    for svc, m, path in [("member", "GET", "/me/info"), ("course", "GET", "/courses/saved"), ("outing", "GET", "/memories"), ("outing", "GET", "/points/history")]:
        r = call(svc, m, path, token=tk)
        rec(svc, m, tmpl_of(svc, m, path), f"[매트릭스] 변형 토큰({lab}) -> 401", r.status_code == 401, f"{r.status_code}", status=r.status_code)
# 헤더 변형
for lab, hd in [("Bearer 소문자", {"Authorization": "bearer " + p1}), ("토큰만(스킴 없음)", {"Authorization": p1}), ("토큰 두 개", {"Authorization": f"Bearer {p1} {p1}"}), ("값 없는 Bearer", {"Authorization": "Bearer"})]:
    for svc, m, path in [("member", "GET", "/me/info"), ("outing", "GET", "/memories")]:
        r = call(svc, m, path, headers=hd)
        ok = r.status_code in (401,) if lab != "Bearer 소문자" else r.status_code in (200, 401)
        rec(svc, m, tmpl_of(svc, m, path), f"[매트릭스] 헤더 변형({lab})", ok, f"{r.status_code}", status=r.status_code)
# 오류 응답에 내부 정보 노출 점검
leak = 0
for svc, m, path, body in [("member", "POST", "/signup/registrations", {"x": 1}), ("outing", "GET", "/outings/zzz", None), ("course", "GET", "/courses/zzz", None), ("outing", "POST", "/outings", "not-json")]:
    r = call(svc, m, path, token=p1, json_body=body if body != "not-json" else None, content=b"{bad" if body == "not-json" else None, headers={"Content-Type": "application/json"} if body == "not-json" else None)
    t = r.text
    bad_words = [w for w in ("Traceback", "sqlalchemy", "File \"/", "pymysql", "SELECT ", "password", "secret") if w.lower() in t.lower()]
    rec(svc, m, tmpl_of(svc, m, path.split("?")[0]) or path, f"[매트릭스] 오류 응답에 내부 정보 없음 ({r.status_code})", not bad_words, f"노출 단어 {bad_words}", status=r.status_code)
# CORS: 허용 안 된 출처
for svc in ("member", "course", "outing"):
    r = client.options(BASE[svc] + "/health", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    ao = r.headers.get("access-control-allow-origin")
    rec(svc, "GET", "/health", f"[매트릭스] CORS: 허용 안 된 출처 반사 안 함 ({svc})", ao not in ("*", "https://evil.example"), f"allow-origin={ao}", status=r.status_code)
save()
