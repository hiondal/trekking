"""API 시험 공용 도우미 (가디언). member/.venv/bin/python 으로 실행.
비밀 값(개인 키)은 파일에서만 읽고 출력하지 않음."""
import json, os, re, sys, time, uuid, base64, pathlib, datetime
import httpx, jwt, yaml
from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = {"member": "http://localhost:8081", "course": "http://localhost:8082",
        "outing": "http://localhost:8083", "ai": "http://localhost:8084"}
SPEC = {"member": "member-service-api.yaml", "course": "course-service-api.yaml",
        "outing": "outing-service-api.yaml", "ai": "ai-recommend-service-api.yaml"}
PIN = "135790"
def dev(n): return f"90000000-0000-4000-8000-{n:012d}"
def couple(n): return f"c0000000-0000-4000-8000-{n:012d}"
def course(n): return f"b0000000-0000-4000-8000-{n:012d}"
def outing(n): return f"f0000000-0000-4000-8000-{n:012d}"
def shelter(c, s): return f"e0000000-0000-4000-8000-{c:06d}{s:06d}"
def person(n): return f"a0000000-0000-4000-8000-{n:012d}"

def _envfile(path):
    out = {}
    for line in pathlib.Path(path).read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1); out[k.strip()] = v.strip().strip('"').strip("'")
    return out
def _pem(v): return v.replace("\\n", "\n")

# ---------- 명세 ----------
_specs = {}
def spec(svc):
    if svc not in _specs:
        _specs[svc] = yaml.safe_load((ROOT / "docs/design/api" / SPEC[svc]).read_text())
    return _specs[svc]

def resolve_ref(node, doc, seen=()):
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref in seen: return {}
            cur = doc
            for p in ref.lstrip("#/").split("/"): cur = cur[p]
            return resolve_ref(cur, doc, seen + (ref,))
        out = {}
        for k, v in node.items():
            out[k] = resolve_ref(v, doc, seen)
        if out.get("nullable") and "type" in out:
            t = out["type"]; out["type"] = [t, "null"] if isinstance(t, str) else t + ["null"]
            if "enum" in out and None not in out["enum"]: out["enum"] = out["enum"] + [None]
        if out.get("nullable") and "type" not in out and "allOf" in out:
            # OpenAPI 3.0: allOf + nullable 은 'null 도 허용'(명세 예: status: null, cheer: null)
            inner = out.pop("allOf"); out["anyOf"] = [{"allOf": inner}, {"type": "null"}]
        out.pop("nullable", None); out.pop("example", None); out.pop("examples", None)
        if out.get("format") in ("uuid", "date-time", "date", "uri", "int64", "int32", "binary", "float", "double"): out.pop("format")
        return out
    if isinstance(node, list): return [resolve_ref(x, doc, seen) for x in node]
    return node

def schema_for(svc, path, method, status):
    d = spec(svc)
    op = d["paths"][path][method.lower()]
    r = op["responses"].get(str(status))
    if not r: return None
    r = resolve_ref(r, d)
    c = r.get("content", {}).get("application/json")
    return c.get("schema") if c else None

def req_schema(svc, path, method):
    d = spec(svc); op = d["paths"][path][method.lower()]
    rb = op.get("requestBody")
    if not rb: return None
    rb = resolve_ref(rb, d)
    c = rb.get("content", {}).get("application/json")
    return c.get("schema") if c else None

def validate(svc, path, method, status, body):
    sch = schema_for(svc, path, method, status)
    if sch is None: return None  # 명세에 본문 틀 없음
    errs = sorted(Draft202012Validator(sch).iter_errors(body), key=lambda e: list(e.path))
    return [f"{'/'.join(map(str,e.path))}: {e.message[:120]}" for e in errs[:4]]

# ---------- 호출 ----------
client = httpx.Client(timeout=30)
RESULTS = []
CURRENT = {"api": None}

def call(svc, method, path, *, token=None, headers=None, json_body=None, content=None, params=None, raw=False):
    h = {"X-Request-Id": str(uuid.uuid4())}
    if token: h["Authorization"] = f"Bearer {token}"
    if headers: h.update(headers)
    t0 = time.time()
    r = client.request(method, BASE[svc] + path, headers=h, json=json_body, content=content, params=params)
    r.elapsed_ms = int((time.time() - t0) * 1000)
    return r

def body_of(r):
    try: return r.json()
    except Exception: return None

class Rec:
    def __init__(self): self.rows = []
REC = Rec()

def check(api, svc, tmpl, method, label, r, expect, schema_path=None, note="", extra=None):
    api = api_id(svc, method, tmpl)
    """expect: 허용 상태코드 집합. 2xx면 응답 스키마 대조. extra: 추가 판정 callable(r)->(ok,msg)"""
    exp = expect if isinstance(expect, (set, list, tuple)) else {expect}
    ok = r.status_code in exp
    msg = ""
    if not ok: msg = f"기대 {sorted(exp)} 실제 {r.status_code}"
    body = body_of(r)
    sc = None
    if ok and schema_path is not False:
        errs = validate(svc, schema_path or tmpl, method, r.status_code, body) if body is not None or r.status_code < 300 else None
        if errs: ok = False; msg = "스키마: " + "; ".join(errs); sc = errs
    if ok and extra:
        eok, emsg = extra(r)
        if not eok: ok = False; msg = emsg
    REC.rows.append(dict(api=api, svc=svc, tmpl=tmpl, method=method, label=label, status=r.status_code,
                         ok=ok, msg=msg, note=note, body=(r.text[:300] if not ok else "")))
    flag = "PASS" if ok else "FAIL"
    print(f"[{flag}] {api} {method} {tmpl} | {label} -> {r.status_code} {msg}" + ("" if ok else " || " + r.text[:200]))
    return ok

def observe(api, svc, tmpl, method, label, r, note):
    api = api_id(svc, method, tmpl)
    """판정 불가 관찰(통과·실패에 넣지 않음)"""
    REC.rows.append(dict(api=api, svc=svc, tmpl=tmpl, method=method, label=label, status=r.status_code, ok=None, msg=note, note=note, body=""))
    print(f"[OBS ] {api} {method} {tmpl} | {label} -> {r.status_code} {note}")

def save():
    p = ROOT / "test/api/.results.json"
    old = json.loads(p.read_text()) if p.exists() else []
    tag = sys.argv[0]
    old = [x for x in old if x.get("script") != tag]
    for x in REC.rows: x["script"] = tag
    p.write_text(json.dumps(old + REC.rows, ensure_ascii=False, indent=1))

# ---------- 토큰 ----------
_cache = {}
def parent_login(n):
    k = ("p", n)
    if k not in _cache:
        r = call("member", "POST", "/auth/pin-login", json_body={"device_id": dev(n), "pin": PIN})
        assert r.status_code == 200, (n, r.status_code, r.text[:200])
        _cache[k] = body_of(r)
    return _cache[k]
def ptoken(n): return parent_login(n)["access_token"]

def ops_login(user):
    r = call("member", "POST", "/admin/auth/local-login", json_body={"operator_id": user, "access_code": ops_pw(user)})
    assert r.status_code == 200, (user, r.status_code, r.text[:200])
    return body_of(r)["access_token"]
def _opspw(user):
    t = (ROOT / "member/seed/README.md").read_text()
    m = re.search(rf"{user}[^\n]*?`([^`]+)`[^\n]*?`([^`]+)`", t)
    return os.environ.get("OPS_PW") or ops_pw(user)
def ops_pw(user):
    t = (ROOT / "member/seed/README.md").read_text()
    for line in t.splitlines():
        if user in line:
            cells = [c.strip().strip("`") for c in line.split("|")]
            for c in cells:
                if c and c != user and re.search(r"[A-Za-z]", c) and re.search(r"\d", c) and " " not in c and len(c) >= 8: return c
    raise RuntimeError("운영자 비밀번호 못 찾음")

def child_keys():
    keys = {}
    for line in (ROOT / ".temp/test-data/child-link-keys.txt").read_text().splitlines():
        m = re.match(r"(key\d) .* (eyJ\S+)$", line)
        if m: keys[m.group(1)] = m.group(2)
    return keys

_mem = None
def member_priv():
    global _mem
    if _mem is None:
        e = _envfile(ROOT / "member/.env")
        _mem = _pem(e["MEMBER_TOKEN_PRIVATE_KEY"])
    return _mem
def forge_human(claims_from, *, exp_delta=None, key=None, alg="ES256", kid="member-local-1"):
    """기존 토큰 클레임을 복사해 재서명(만료·다른 키 시험용)"""
    c = jwt.decode(claims_from, options={"verify_signature": False})
    if exp_delta is not None: c["exp"] = int(time.time()) + exp_delta; c["iat"] = int(time.time()) - 3600
    return jwt.encode(c, key or member_priv(), algorithm=alg, headers={"kid": kid})
def service_priv():
    return (ROOT / ".temp/local-keys/service-token-private.pem").read_text()
def service_token(sub="course-service", aud="member", iss=None, scope=None, ttl=60, extra=None):
    now = int(time.time())
    c = {"sub": sub, "aud": aud, "iat": now, "exp": now + ttl}
    if iss: c["iss"] = iss
    if scope: c["scope"] = scope
    if extra: c.update(extra)
    return jwt.encode(c, service_priv(), algorithm="RS256")
def tamper(tok):
    h, p, s = tok.split(".")
    s2 = ("A" if s[0] != "A" else "B") + s[1:]
    return ".".join([h, p, s2])
def alg_none(tok):
    c = jwt.decode(tok, options={"verify_signature": False})
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return b({"alg": "none", "typ": "JWT"}) + "." + b(c) + "."

# ---------- 보조 ----------
def api_id(svc, method, tmpl):
    order = []
    for s in ("member", "course", "outing", "ai"):
        for p, ops in spec(s)["paths"].items():
            for m in ops:
                if m in ("get", "post", "put", "patch", "delete"): order.append((s, m.upper(), p))
    return "API-%03d" % (order.index((svc, method.upper(), tmpl)) + 1)

SMS_FILE = ROOT / ".temp/member/sms-outbox.jsonl"
def sms_for(phone, since=0):
    """가짜 문자 발송함(로컬 전용 파일)에서 phone 으로 간 문자 목록(최신이 뒤)"""
    out = []
    if SMS_FILE.exists():
        for line in SMS_FILE.read_text().splitlines():
            try: j = json.loads(line)
            except Exception: continue
            if j.get("to") == phone: out.append(j["text"])
    return out
def last_code(phone, wait=4.0):
    end = time.time() + wait
    while True:
        for x in reversed(sms_for(phone)):
            m = re.search(r"(?:확인번호는|시작번호:)\s*(\d{4,8})", x)
            if m: return m.group(1)
        if time.time() > end: return None
        time.sleep(0.4)

def T(svc, method, tmpl, label, expect, *, path=None, schema_path=None, extra=None, note="", **kw):
    """한 건 호출 + 판정. path: 실제 경로(없으면 tmpl)"""
    r = call(svc, method, path or tmpl, **kw)
    check(api_id(svc, method, tmpl), svc, tmpl, method, label, r, expect, schema_path=schema_path, extra=extra, note=note)
    return r

def jb(r):
    return body_of(r) or {}

def new_phone(n=0):
    base = int(time.time() * 1000) % 10**7
    return "0109" + "%07d" % ((base + n * 7919) % 10**7)

def rec(svc, method, tmpl, label, ok, msg="", status=0):
    """직접 판정한 건 기록"""
    api = api_id(svc, method, tmpl)
    REC.rows.append(dict(api=api, svc=svc, tmpl=tmpl, method=method, label=label, status=status, ok=bool(ok), msg="" if ok else msg, note="", body=""))
    print(f"[{'PASS' if ok else 'FAIL'}] {api} {method} {tmpl} | {label} {'' if ok else msg}")

def forge_parent(n_person, n_couple, n_device, *, exp_delta=900, key=None):
    """운영 개인 키로 부모님 접근 토큰을 직접 만듦(잠긴 기기의 부모를 시험에 쓰기 위함)"""
    now = int(time.time())
    c = {"iss": "member-service", "sub": person(n_person), "typ": "parent", "iat": now - 5, "exp": now + exp_delta,
         "jti": str(uuid.uuid4()), "couple_id": couple(n_couple), "device_id": dev(n_device), "roles": ["PARENT"]}
    return jwt.encode(c, key or member_priv(), algorithm="ES256", headers={"kid": "member-local-1"})
def iso(dt=None, delta_s=0):
    dt = (dt or datetime.datetime.now(datetime.timezone.utc)) + datetime.timedelta(seconds=delta_s)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

import subprocess
def sql(db, q):
    """로컬 MariaDB 컨테이너에서 읽기 전용 확인(결과 문자열). 시험 판정 보조용."""
    o = subprocess.run(["docker", "exec", "-i", "trekking-dev-mariadb", "sh", "-c", f'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" {db} -N -B'],
                       input=q, capture_output=True, text=True, timeout=60)
    return o.stdout.strip()
def reload_data():
    """시드 재적재(시험이 소모한 상태 복구)"""
    o = subprocess.run([sys.executable if False else "python3", str(ROOT / "test-data/load.py")], capture_output=True, text=True, timeout=300, cwd=str(ROOT))
    ok = o.returncode == 0 and "사진 올리기" in o.stdout
    (ROOT / ".temp/api-load.log").write_text(o.stdout[-3000:] + o.stderr[-1000:])
    return ok

envfile = _envfile
pem = _pem
