"""회원 서비스 시드(member_db). 전화번호 · 이름 · 체력은 앱과 같은 칸 암호 · 해시로 만든 값만 저장함."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .common import (Sql, ago, child_id, couple_id, device_id, kst_date, person_id, pseudonym, uuid_of, Raw)
from .world import CHILDREN, COUPLES, DEVICES, PERSON_REG_CHILD, PERSONS, PIN, phone_of_child, phone_of_person

ROOT = Path(__file__).resolve().parents[3]
KEEP = {"alembic_version", "consent_terms", "member_config"}   # 마이그레이션이 채운 표는 지우지 않음
TABLES = ["sms_log", "rights_request", "verification_code", "visibility_setting", "child_connection", "child_link_key",
          "consent_record", "device", "person", "couple", "child", "outbox", "processed_event", "audit_log"]
TERMS_VERSION = "2026.12-v1"


def _env(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def build(link_key_out: Path) -> Sql:
    sys.path.insert(0, str(ROOT / "member"))
    from app.infrastructure.field_cipher import FieldCipher            # noqa: E402  앱의 칸 암호
    from app.infrastructure.jwt_token_issuer import JwtTokenIssuer      # noqa: E402
    from app.infrastructure.secret_hasher import ScryptSecretHasher     # noqa: E402
    from app.domain.phone_rules import mask_phone                      # noqa: E402
    env = _env(ROOT / "member" / ".env")
    search_key = env["SEARCH_HASH_KEY"].encode()
    cipher = FieldCipher(env["FIELD_ENCRYPTION_KEY"], 1, search_key)
    hasher = ScryptSecretHasher(search_key, 14)    # SECRET_HASH_COST=14(회원 실행 설정과 같음)
    from datetime import UTC, datetime, timedelta
    issuer = JwtTokenIssuer(env["MEMBER_TOKEN_PRIVATE_KEY"], env["MEMBER_TOKEN_PUBLIC_KEY"], "member-local-1",
                            "member-service", lambda: datetime.now(UTC))

    s = Sql("member_db", "person", "회원 서비스 테스트 데이터(부부 8쌍 · 부모님 18명 · 자녀 7명 · 권리 요청 45건)")
    s.clear(TABLES)

    # ---- 자녀 ----
    s.insert("child", ["child_id", "phone_enc", "phone_hash", "phone_consented_at", "parents_notified_at", "name_enc", "appellation"],
             [[child_id(n), cipher.encrypt(phone_of_child(n)), cipher.search_hash(phone_of_child(n)), ago(days=30), ago(days=30),
               cipher.encrypt(name), app] for n, (name, app) in CHILDREN.items()], "자녀 7명(가상 이름 · 010-0000-100N)")

    # ---- 부부 ----
    rows = []
    for n, (nick, region, status, pv, cv, reg) in COUPLES.items():
        created = {4: ago(days=6, hours=1), 5: ago(days=7, hours=1)}.get(n, ago(days=60 - n))
        rows.append([couple_id(n), pseudonym(n), nick, region, status, pv, cv, child_id(reg), created])
    s.insert("couple", ["couple_id", "pseudonym_id", "nickname", "region_code", "status", "profile_version", "consent_version",
                        "registered_by_child_id", "created_at"], rows, "부부 8쌍(지역 코드는 코스 설정의 값만)")

    # ---- 부모님 ----
    rows = []
    for n, (cn, appel, pace, age, status) in PERSONS.items():
        phone = phone_of_person(n)
        registered = {7: ago(days=6, hours=1), 8: ago(days=6, hours=1), 9: ago(days=7, hours=1), 10: ago(days=7, hours=1)}.get(n, ago(days=59))
        delete_at = {7: ago(days=-1, hours=-23), 8: ago(days=-1, hours=-23), 9: ago(hours=1), 10: ago(hours=1)}.get(n)
        consented = ago(days=58) if status == "CONSENTED" else None
        first_started = ago(days=57) if status == "CONSENTED" else None
        rows.append([person_id(n), couple_id(cn) if cn else None, child_id(PERSON_REG_CHILD[n]), cipher.encrypt(phone),
                     cipher.search_hash(phone), appel, cipher.encrypt(age) if age else None, cipher.encrypt(pace) if pace else None,
                     status, registered, delete_at, consented, first_started, None])
    s.insert("person", ["person_id", "couple_id", "registered_by_child_id", "phone_enc", "phone_hash", "appellation", "age_band_enc",
                        "walking_pace_enc", "status", "registered_at", "delete_scheduled_at", "consented_at", "first_started_at",
                        "day6_notice_sent_at"], rows,
             "부모님 18명(7 · 8은 동의 없이 6일째, 9 · 10은 7일 경과 삭제 대상, 17 · 18은 문자 확인 대기)")

    # ---- 동의 기록 ----
    rows = []
    def terms(pid, ctype, status="AGREED", days=58):
        rows.append([uuid_of(f"terms:{pid}:{ctype}:{status}"), person_id(pid), "TERMS", ctype, TERMS_VERSION, None, None, status,
                     ago(days=days), cipher.encrypt(f"SELF:{person_id(pid)}")])
    for pid, (cn, _a, _p, _g, status) in PERSONS.items():
        if status != "CONSENTED":
            continue
        for ctype in ("PERSONAL_INFO", "FITNESS_INFO", "LOCATION", "OPTIONAL"):
            if pid == 6:
                continue
            terms(pid, ctype)
    terms(12, "OPTIONAL", "WITHDRAWN", 10)    # 선택 동의 철회(최근 기록이 철회)
    terms(16, "LOCATION", "WITHDRAWN", 3)     # 위치 동의 철회(TC-43)
    terms(6, "PERSONAL_INFO", "AGREED", 2)    # 한 분 부부의 어머니: 개인정보만 동의, 체력 동의 없음
    terms(5, "OPTIONAL", "WITHDRAWN", 20)
    s.insert("consent_record", ["record_id", "person_id", "kind", "consent_type", "version", "child_id", "item", "status",
                                "recorded_at", "recorded_by_enc"], [r for r in rows], "약관 동의 기록(항목별 최신 상태가 기준)")

    rows = []
    # ---- 자녀 연결 요청 ----
    conns = [  # (요청 번호, 자녀, 부모님, 부모 호칭 표시, 상태, 요청 며칠 전)
        (1, 1, 1, "ACCEPTED", 40), (2, 1, 2, "ACCEPTED", 40), (3, 2, 2, "ACCEPTED", 20), (4, 2, 1, "REJECTED", 20),
        (5, 3, 3, "PENDING", 0), (6, 3, 4, "PENDING", 0), (7, 4, 5, "ACCEPTED", 15), (8, 6, 11, "ACCEPTED", 30), (9, 6, 12, "ACCEPTED", 30),
    ]
    rows = []
    for rid, ch, pn, st, d in conns:
        rows.append([uuid_of(f"conn:{rid}"), child_id(ch), person_id(pn), PERSONS[pn][1], cipher.encrypt(CHILDREN[ch][0]),
                     CHILDREN[ch][1], st, ago(days=d, hours=2), None if st == "PENDING" else ago(days=d, hours=1)])
    s.insert("child_connection", ["request_id", "child_id", "parent_id", "parent_appellation", "child_name_enc", "child_appellation",
                                  "status", "requested_at", "responded_at"], rows, "연결 요청(수락 · 거절 · 대기 모두)")
    rows = []
    for rid, ch, pn, st, d in conns:
        if st == "ACCEPTED":
            rows.append([uuid_of(f"accept:{rid}"), person_id(pn), "CONNECTION_ACCEPTANCE", None, None, child_id(ch), None, "AGREED",
                         ago(days=d, hours=1), cipher.encrypt(f"SELF:{person_id(pn)}")])
    vis = {(1, 1): ["OUTING_FINISHED", "REST_COUNT"], (2, 1): ["OUTING_FINISHED", "REST_COUNT", "CHEER_RECEIVE"],
           (2, 2): [], (5, 4): ["OUTING_FINISHED"], (11, 6): ["CHEER_RECEIVE"], (12, 6): ["OUTING_FINISHED", "REST_COUNT"]}
    for (pn, ch), items in vis.items():
        for it in items:
            rows.append([uuid_of(f"vis:{pn}:{ch}:{it}"), person_id(pn), "VISIBILITY", None, None, child_id(ch), it, "AGREED",
                         ago(days=14), cipher.encrypt(f"SELF:{person_id(pn)}")])
    s.insert("consent_record", ["record_id", "person_id", "kind", "consent_type", "version", "child_id", "item", "status",
                                "recorded_at", "recorded_by_enc"], rows, "연결 수락 · 공개 범위 동의 기록")
    s.insert("visibility_setting", ["parent_id", "child_id", "enabled_items", "updated_at"],
             [[person_id(pn), child_id(ch), json.dumps(items), ago(days=14)] for (pn, ch), items in vis.items()],
             "자녀에게 보이는 범위(켜진 항목만 저장, 늘 안 보이는 4개는 서비스 규칙으로 고정)")

    # ---- 기기 ----
    rows = []
    for dn, (pn, st, plat) in DEVICES.items():
        pin_hash = hasher.hash_secret(PIN) if st == "CONNECTED" else None
        fails, total, locked = (5, 5, ago(minutes=-9)) if dn == 14 else (0, 0, None)
        rows.append([device_id(dn), person_id(pn), plat, "테스트폰-" + str(dn), "1.0.0", f"tok-dev-{dn:03d}", st, pin_hash, None,
                     fails, total, locked, ago(days=50 if st != "AWAITING_CONSENT" else 8), ago(minutes=30) if st == "CONNECTED" else None])
    s.insert("device", ["device_id", "person_id", "platform", "model", "app_version", "push_token", "status", "pin_hash",
                        "refresh_token_hash", "consecutive_failures", "total_failures", "locked_until", "connected_at", "last_seen_at"],
             rows, "기기(핀 로그인용 연결 11대 · 끊김 1 · 잠김 1(14번) · 동의 대기 1 · 핀 대기 1)")

    # ---- 확인번호 · 시작번호 ----
    codes = [  # (번호, 용도, 전화(사람 번호 or 자녀), 사람, 자녀, 평문, 발급 후 분, 유효 분, 실패, 잠김 분후)
        (1, "SMS_CONFIRM", ("p", 17), 17, 5, "246810", 2, 10, 0, None),
        (2, "SMS_CONFIRM", ("p", 18), 18, 5, "135792", 3, 10, 3, 9),
        (3, "START_CODE", ("p", 7), 7, None, "482915", 6 * 1440, 7 * 1440, 0, None),
        (4, "START_CODE", ("p", 8), 8, None, "482916", 6 * 1440, 7 * 1440, 0, None),
        (5, "START_CODE", ("p", 9), 9, None, "759310", 8 * 1440, 7 * 1440, 0, None),
        (6, "CHILD_DEVICE", ("c", 1), None, 1, "864209", 3, 10, 0, None),
    ]
    rows = []
    for no, purpose, (kind, n), pn, ch, plain, issued_min, valid_min, fails, lock_in in codes:
        phone = phone_of_person(n) if kind == "p" else phone_of_child(n)
        rows.append([uuid_of(f"code:{no}"), purpose, cipher.encrypt(phone), cipher.search_hash(phone), person_id(pn) if pn else None,
                     child_id(ch) if ch else None, hasher.hash_secret(plain), ago(minutes=issued_min),
                     ago(minutes=issued_min - valid_min), fails, ago(minutes=-lock_in) if lock_in else None, None, None])
    s.insert("verification_code", ["code_id", "purpose", "phone_enc", "phone_hash", "person_id", "child_id", "code_hash", "issued_at",
                                   "expires_at", "failed_count", "locked_until", "used_at", "revoked_at"], rows,
             "확인번호 · 시작번호(평문은 test-data.md 1장: 유효 · 잠김 · 만료 각 1건 이상)")

    # ---- 자녀 링크 열쇠 ----
    keys = [  # (번호, 자녀, 만료까지 시간(음수=지남), 폐기 여부, 범위 설명)
        (1, 1, 72, False), (2, 3, 48, False), (3, 2, -1, False), (4, 4, 30, True), (5, 5, 72, False), (6, 6, 5, False), (7, 7, 72, False)]
    scopes = ["PROXY_REGISTRATION", "CONNECTION_REQUEST", "CHEER"]
    accepted = {1: [person_id(1), person_id(2)], 2: [person_id(2)], 3: [], 4: [person_id(5)], 5: [], 6: [person_id(11), person_id(12)], 7: []}
    person_couple = {person_id(n): cn for n, (cn, *_rest) in PERSONS.items()}

    def couple_claim(ch):  # 열쇠 클레임 couple_id(나들이 yaml childLinkKey): 수락한 부모님의 부부, 없으면 자녀가 등록한 부모님의 부부
        for pid in accepted[ch]:
            if person_couple.get(pid):
                return couple_id(person_couple[pid])
        for n, reg in PERSON_REG_CHILD.items():
            if reg == ch and PERSONS[n][0]:
                return couple_id(PERSONS[n][0])
        return None

    rows, raw_lines = [], ["# 자녀 링크 열쇠 원문(로컬 전용 · git 제외). make_seeds.py가 시드와 함께 만듦. 링크: https://link.shieom.example/c/{열쇠}"]
    for no, ch, hours, revoked in keys:
        key_id = uuid_of(f"linkkey:{no}")
        raw = issuer.issue_child_link_key(key_id, child_id(ch), scopes, accepted[ch],
                                          datetime.now(UTC) + timedelta(days=3650), couple_claim(ch))   # 원문 서명 만료는 길게, 실제 만료는 DB 칸이 기준
        rows.append([key_id, child_id(ch), hasher.digest(raw), json.dumps(scopes), None, json.dumps([]),
                     ago(hours=-hours), ago(hours=1) if revoked else None])
        raw_lines.append(f"key{no} 자녀{ch}({CHILDREN[ch][0]}) 만료={'지남' if hours < 0 else f'{hours}시간 뒤'}{' 폐기됨' if revoked else ''} {raw}")
    link_key_out.parent.mkdir(parents=True, exist_ok=True)
    link_key_out.write_text("\n".join(raw_lines) + "\n", encoding="utf-8")
    s.insert("child_link_key", ["key_id", "child_id", "key_hash", "scopes", "first_device_marker", "verified_device_markers",
                                "expires_at", "revoked_at"], rows, "자녀 링크 열쇠 7개(유효 4 · 만료 1 · 폐기 1 · 곧 만료 1)")

    # ---- 문자 기록 ----
    kinds = ["VERIFICATION_CODE", "START_MESSAGE", "CHILD_CONNECTION_GUIDE", "CONNECTION_RESULT", "LINK_REISSUE", "PARENT_STARTED",
             "DAY6_NOTICE", "RIGHTS_RESULT", "FINISH_NOTICE"]
    stat = ["SENT", "SENT", "SENT", "PENDING", "NOT_RECEIVED"]
    rows = []
    for i, k in enumerate(kinds * 2):
        pn = [1, 3, 7, 8, 9, 10, 2, 17, 5][i % 9]
        st = stat[i % 5]
        phone = phone_of_person(pn)
        rows.append([uuid_of(f"sms:{i}"), uuid_of(f"smsjob:{i}"), k, person_id(pn), cipher.encrypt(phone), cipher.search_hash(phone), st,
                     ago(hours=i * 5), "가짜 어댑터: 수신 확인 없음" if st == "NOT_RECEIVED" else None])
    s.insert("sms_log", ["log_id", "job_event_id", "kind", "person_id", "phone_enc", "phone_hash", "status", "attempted_at", "failure_reason"],
             rows, "문자 발송 기록 18건(9종 × 발송 상태 3종)")

    # ---- 권리 요청 45건 ----
    types = ["CORRECTION", "DELETION", "PROCESSING_SUSPENSION", "LOCATION_RECORD_DELETION", "OPTIONAL_CONSENT_OFF",
             "LOCATION_CONSENT_WITHDRAWAL", "LOCATION_USAGE_HISTORY", "MEMORY_MAP_OFF", "WITHDRAWAL"]
    who = [1, 2, 3, 4, 5, 11, 12, 13, 14, 15, 16]
    rows = []
    for i in range(1, 46):
        pn = who[i % len(who)]
        cn = PERSONS[pn][0]
        days = (i * 7) % 16            # 0 ~ 15일 전 접수 -> 기한(10일) 정상 · 임박 · 초과가 섞임
        done = i % 3 == 0
        rows.append([f"RR-20261211-{i:04d}", person_id(pn), couple_id(cn), PERSONS[pn][1], mask_phone(phone_of_person(pn)),
                     types[i % 9], f"시험 요청 {i}" if i % 4 == 0 else None, "COMPLETED" if done else "RECEIVED",
                     ago(days=days, hours=1), kst_date(days - 10) if True else None,
                     ago(days=max(days - 1, 0)) if done else None, "ops-rights" if done else None,
                     "본인 확인 후 처리 완료" if done else None])
    s.insert("rights_request", ["request_id", "person_id", "couple_id", "requester_appellation", "requester_phone_masked", "request_type",
                                "memo", "status", "received_at", "due_date", "resolved_at", "resolver_id", "resolution_note"], rows,
             "권리 요청 45건(관리자 목록 3쪽 · 처리 15 · 접수 30 · 기한 정상/임박/초과 혼합)")
    return s
