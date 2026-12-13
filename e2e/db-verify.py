#!/usr/bin/env python3
"""DB 읽기 전용 확인(SELECT만). 사용: member/.venv/bin/python e2e/db-verify.py <check> [인자]
접속값은 각 서비스 .run/*.run.xml · .env에서 읽고 출력하지 않음. 결과는 JSON 한 줄(ok, detail)."""
import json, os, re, sys
import pymysql

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def env_of(svc):
    env = dict(re.findall(r'name="([A-Z_0-9]+)"\s+value="([^"]*)"', open(f'{ROOT}/{svc}/.run/{svc}.run.xml').read()))
    for f in (f'{ROOT}/{svc}/.env', f'{ROOT}/.env'):
        if os.path.exists(f):
            for line in open(f):
                if '=' in line and not line.startswith('#'):
                    k, v = line.strip().split('=', 1)
                    env.setdefault(k, v.strip('"\''))
    return env


def q(svc, sql, args=(), loc=False):
    e = env_of(svc)
    user = e.get('LOCATION_DB_USER') if loc else e['DB_USER']
    pw = (e.get('LOCATION_DB_PASSWORD') if loc else None) or e.get('DB_PASSWORD') or ''
    c = pymysql.connect(host='127.0.0.1', port=int(e.get('DB_PORT', '3308')), user=user, password=pw, database=e['DB_NAME'])
    try:
        cur = c.cursor()
        cur.execute(sql, args)
        return cur.fetchall()
    finally:
        c.close()


def out(ok, detail):
    print(json.dumps({'ok': bool(ok), 'detail': detail}, ensure_ascii=False))


chk = sys.argv[1]
a = sys.argv[2:]
since = (a[0] if a else '2000-01-01 00:00:00').replace('T', ' ').replace('Z', '')[:23]
P1, P2 = 'a0000000-0000-4000-8000-000000000001', 'a0000000-0000-4000-8000-000000000002'

if chk == 'tc05':  # 동의 판 기록 + 동의 뒤에만 E-1(CoupleProfileChanged) 발행
    cons = q('member', "SELECT version, status, recorded_at FROM consent_record WHERE kind='TERMS' AND recorded_at>=%s", (since,))
    ev = q('member', "SELECT occurred_at FROM outbox WHERE event_type='CoupleProfileChanged' AND occurred_at>=%s", (since,))
    first = min((r[2] for r in cons), default=None)
    ok = bool(cons) and all(r[0] and r[1] == 'AGREED' for r in cons) and len(ev) >= 1 and first and all(e[0] >= first for e in ev)
    out(ok, f'동의 {len(cons)}건(판 번호 있음), E-1 {len(ev)}건, 모두 동의 기록 이후')
elif chk == 'tc17':  # 운영자 조작 기록
    r = q('course', "SELECT operator_id, action FROM operation_log WHERE action='COURSE_REGISTERED' AND occurred_at>=%s", (since,))
    out(len(r) >= 1 and all(x[0] == 'ops-course' for x in r), f'COURSE_REGISTERED 기록 {len(r)}건(운영자 ops-course)')
elif chk in ('tc21', 'tc38'):  # 위치 저장: 유실 · 중복 0, 좌표 암호문
    pid = P1 if chk == 'tc21' else P2
    r = q('outing', "SELECT COUNT(*), COUNT(DISTINCT seq), MIN(OCTET_LENGTH(coord_cipher)) FROM location_point WHERE person_id=%s AND recorded_at>=%s", (pid, since), loc=True)[0]
    out(r[0] > 0 and r[0] == r[1] and (r[2] or 0) >= 40, f'저장 {r[0]}행 · 서로 다른 순번 {r[1]} · 암호문 최소 {r[2]}바이트')
elif chk == 'tc26':  # E-5(OutingFinished) 1회 발행
    r = q('outing', "SELECT COUNT(*) FROM outbox WHERE event_type='OutingFinished' AND payload LIKE %s", ('%' + a[0] + '%',))[0][0]
    out(r == 1, f'OutingFinished 발행 {r}회')
elif chk == 'tc30':  # 포인트 중복 0
    r = q('outing', "SELECT COUNT(*), COUNT(DISTINCT unique_key) FROM point_entry WHERE outing_id=%s", (a[0],))[0]
    t = q('outing', "SELECT COUNT(*), COUNT(DISTINCT unique_key) FROM point_entry")[0]
    out(r[0] == r[1] and t[0] == t[1], f'이 나들이 적립 {r[0]}건(중복 키 {r[0]-r[1]}), 전체 {t[0]}건(중복 키 {t[0]-t[1]})')
elif chk == 'tc32':  # 위치 암호 · 만료일 · 감사 기록
    r = q('outing', "SELECT COUNT(*), MIN(OCTET_LENGTH(coord_cipher)), MIN(DATEDIFF(expires_on, DATE(recorded_at))), MAX(DATEDIFF(expires_on, DATE(recorded_at))) FROM location_point WHERE recorded_at>=%s", (since,), loc=True)[0]
    au = q('outing', "SELECT kind, COUNT(*) FROM location_audit WHERE occurred_at>=%s GROUP BY kind", (since,))
    ops = q('member', "SELECT COUNT(*) FROM audit_log WHERE action='RIGHTS_REQUESTS_VIEWED' AND occurred_at>=%s", (since,))[0][0]
    kinds = {k: n for k, n in au}
    out(r[0] > 0 and (r[1] or 0) >= 40 and (r[2] or 0) > 0 and 'COLLECTION_START' in kinds and ops >= 1,
        f'위치 {r[0]}행 암호문 {r[1]}바이트 이상 · 만료일 +{r[2]}~{r[3]}일 · 감사 {kinds} · 운영자 목록 열람 기록 {ops}건')
elif chk == 'tc39':  # 문장 종류 칸 · 측정 사건
    r1 = q('ai-recommend', "SELECT COUNT(*), SUM(sentence_type IS NULL OR sentence_type='') FROM ranked_course")[0]
    r2 = q('ai-recommend', "SELECT COUNT(*), SUM(sentence_type IS NULL OR sentence_type='') FROM reason_sentence")[0]
    ev = q('ai-recommend', "SELECT event_type, COUNT(*) FROM outbox GROUP BY 1")
    out(r1[0] > 0 and not r1[1] and r2[0] > 0 and not r2[1] and len(ev) >= 1, f'순위 {r1[0]}행 · 문장 {r2[0]}행 모두 문장 종류 있음, 사건 {dict(ev)}')
elif chk == 'tc42':  # 운영자 조작 기록
    m = q('member', "SELECT action, COUNT(*) FROM audit_log WHERE action IN ('OPERATOR_LOGIN','RIGHTS_REQUESTS_VIEWED') AND occurred_at>=%s GROUP BY 1", (since,))
    c = q('course', "SELECT action, COUNT(*) FROM operation_log WHERE occurred_at>=%s GROUP BY 1", (since,))
    d = dict(m)
    out(d.get('OPERATOR_LOGIN', 0) >= 2, f'회원 조작 기록 {d} · 코스 조작 기록 {dict(c)}')
else:
    out(False, '알 수 없는 확인 이름')
