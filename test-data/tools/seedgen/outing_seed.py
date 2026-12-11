"""나들이 서비스 시드(outing_db): 끝난 나들이 · 진행 중 · 대기 · 위치 점 · 응원 · 포인트."""
from __future__ import annotations

import base64
import json
import os
import struct
from pathlib import Path

from .common import Sql, ago, child_id, couple_id, course_id, kst_date, outing_id, person_id, pseudonym, uuid_of
from .common import route_points
from .world import COURSES, PERSONS

ROOT = Path(__file__).resolve().parents[3]
KEEP = {"alembic_version_outing", "config_entry"}
TABLES = ["participant_pause_window", "rest_alert", "rest_signal", "outing_rest", "survey_answer", "outing_review", "outing_photo", "course_like",
          "outing_record", "outing_participant", "outing", "schedule_job", "cheer", "point_entry", "point_summary",
          "location_point", "outbox", "processed_event"]
POLICY = {"rest_signal.bundle_seconds": 60, "rest_alert.reminder_minutes": 5, "inactivity.check_minutes": 60, "inactivity.stop_after_minutes": 10,
          "separation.correction_meters": 300, "separation.max_point_age_seconds": 180, "location.interval_seconds": 30,
          "location.accuracy_limit_meters": 50, "cheer.open_interval_minutes": 20}
VIS = {1: {"d": ["OUTING_FINISHED", "REST_COUNT"]}}   # 자녀 공개 범위는 아래에서 직접 만듦


def _env(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def _location_cipher():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key_b64 = _env(ROOT / ".env")["LOCATION_ENCRYPTION_KEY"]
    key_id = b"local-v1"
    aead = AESGCM(base64.b64decode(key_b64))

    def enc(lat: float, lng: float) -> bytes:
        nonce = os.urandom(12)
        sealed = aead.encrypt(nonce, struct.pack(">dd", lat, lng), key_id)
        return bytes([len(key_id)]) + key_id + nonce + sealed
    return enc


def build() -> tuple[Sql, list[tuple]]:
    enc = _location_cipher()
    s = Sql("outing_db", "outing", "나들이 서비스 테스트 데이터(부부 1 끝난 나들이 42 · 부부 2 진행 중 · 부부 7 · 8 대기)")
    s.clear(TABLES)
    s.lines.insert(2, "-- truncate: admin_action_log location_audit   (삭제 금지 트리거가 있는 추가 전용 표는 load.py가 트랜잭션 앞에서 TRUNCATE)")
    P1, P2 = person_id(1), person_id(2)
    vis1 = {child_id(1): ["OUTING_FINISHED", "REST_COUNT"]}
    vis2 = {child_id(1): ["OUTING_FINISHED", "REST_COUNT", "CHEER_RECEIVE"], child_id(2): []}

    outings, parts, records, rests, reviews, photos, likes, surveys, entries, cheers, walk, audits = ([] for _ in range(12))
    courses_cycle = [1, 3, 2]
    liked_courses: set[int] = set()
    for i in range(1, 43):
        oid = outing_id(i)
        cno = courses_cycle[i % 3]
        c = COURSES[cno]
        ended = ago(days=i * 6, hours=1)
        started = ago(days=i * 6, hours=4)
        stopped = i == 7
        midway = i % 9 == 0
        ftype = "NO_RESPONSE" if stopped else ("MIDWAY" if midway else "ARRIVAL")
        status = "STOPPED" if stopped else "ENDED"
        outings.append([oid, couple_id(1), pseudonym(1), course_id(cno), c["name"], 1, uuid_of(f"startreq:{i}"), status, P2,
                        "UNVERIFIED" if i % 11 == 0 else "CONFIRMED", i % 13 == 0, 1, json.dumps(POLICY), ago(days=i * 6, hours=4, minutes=5),
                        started, ended, None, P1 if i % 2 else P2])
        walked = 95 + (i * 7) % 60
        dist = int((c["km"] or 3) * 1000 * (0.55 if midway else 1))
        rest_n = 2 + i % 3
        for pn, pid in ((1, P1), (2, P2)):
            parts.append([oid, pid, "STOPPED" if stopped else "FINISHED", json.dumps([f"fcm:tok-dev-{pn:03d}"]), json.dumps(vis1 if pn == 1 else vis2),
                          "v1", True, True, started, ended, ended, None, uuid_of(f"finreq:{i}:{pn}"), ftype, ended, walked, dist, rest_n,
                          True, ended if i in (4,) else None])
        records.append([oid, couple_id(1), pseudonym(1), json.dumps([P1, P2]), course_id(cno), c["name"], kst_date(i * 6), started, ended, walked, dist, rest_n,
                        ftype, ftype == "ARRIVAL", json.dumps([P1, P2])])
        for r in range(2):
            rests.append([f"rst_{i:03d}{r}", oid, P2, f"s{r + 2}", ago(days=i * 6, hours=3, minutes=-r * 20)])
        reviews.append([f"rev_{i:03d}", oid, P1, P2, f"오늘도 천천히 걸어서 좋았어요 ({i})", 3 + i % 3, uuid_of(f"reviewreq:{i}"),
                        ago(days=i * 6, minutes=30), ago(days=i * 6, minutes=30)])
        photos.append([oid, f"ph_{i:03d}", P1, f"{oid}/ph_{i:03d}.jpg", 450000 + i * 1000, ago(days=i * 6, minutes=40)])
        if i % 2 == 0 and cno not in liked_courses:
            liked_courses.add(cno)
            likes.append([P1, course_id(cno), oid, ago(days=i * 6, minutes=35)])
        if i % 4 == 0:
            surveys.append([oid, P1, False, True, i % 8 == 0, "COULD_NOT_SAY" if i % 8 == 0 else None, 4, ago(days=i * 6, minutes=20)])
            surveys.append([oid, P2, True, None, None, None, None, ago(days=i * 6, minutes=20)])
        # 포인트: 후기 5 + 사진 5 + 응원 10 x 2 = 30(나들이당 한도), 42번째는 응원 1건
        if i <= 41:
            e = ago(days=i * 6, minutes=25)
            entries += [[uuid_of(f"pt:{i}:rev"), couple_id(1), oid, "WALK_REVIEW", f"{oid}:WALK_REVIEW", 5, False, e],
                        [uuid_of(f"pt:{i}:photo"), couple_id(1), oid, "PHOTO", f"{oid}:PHOTO", 5, False, e]]
        for k in range(2 if i <= 41 else 1):
            rest_id = f"rst_{i:03d}{k}"
            entries.append([uuid_of(f"pt:{i}:cheer{k}"), couple_id(1), oid, "CHILD_CHEER", f"{oid}:CHILD_CHEER:{rest_id}", 10, False, ago(days=i * 6, hours=3)])
            cheers.append([f"chr_{i:03d}{k}", uuid_of(f"cheerreq:{i}:{k}"), couple_id(1), child_id(1), "딸", P2, "P1" if k == 0 else None,
                           None if k == 0 else "오늘도 함께 걸어서 좋아요", "OPENED", oid, rest_id, ago(days=i * 6, hours=3), 10])
        if i <= 41:
            walk.append((oid, pseudonym(1), course_id(cno), ftype == "ARRIVAL", rest_n, i % 2 == 0, ended, ended))
        audits += [[ago(days=i * 6, hours=4, minutes=2), oid, P1, "LOCATION_CONSENT", json.dumps({"consent_version": "v1", "permissions_granted": True}), False],
                   [ago(days=i * 6, hours=4), oid, P1, "COLLECTION_START", json.dumps({}), False],
                   [ago(days=i * 6, hours=1), oid, P1, "COLLECTION_STOP", json.dumps({}), False]]

    # 부부 1의 응원 대기(남은 개수 시험: 한도 3 중 2건 사용)와 다른 자녀 응원
    cheers += [["chr_pending1", uuid_of("cheerreq:p1"), couple_id(1), child_id(1), "딸", P2, "P2", None, "PENDING", None, None, None, None],
               ["chr_pending2", uuid_of("cheerreq:p2"), couple_id(1), child_id(1), "딸", P2, None, "다음엔 같이 가요", "PENDING", None, None, None, None],
               ["chr_pending3", uuid_of("cheerreq:p3"), couple_id(1), child_id(2), "아들", P2, "P3", None, "PENDING", None, None, None, None]]

    # ---- 부부 2: 끝난 나들이 3 + 진행 중 ----
    P3, P4 = person_id(3), person_id(4)
    for j, (i, cno) in enumerate(((101, 10), (102, 12), (103, 11)), start=1):
        oid = outing_id(i)
        c = COURSES[cno]
        ended, started = ago(days=j * 9, hours=1), ago(days=j * 9, hours=4)
        outings.append([oid, couple_id(2), pseudonym(2), course_id(cno), c["name"], 1, uuid_of(f"startreq:{i}"), "ENDED", P4, "CONFIRMED", False, 1,
                        json.dumps(POLICY), started, started, ended, None, P3])
        for pid, pn in ((P3, 3), (P4, 4)):
            parts.append([oid, pid, "FINISHED", json.dumps([f"fcm:tok-dev-{pn:03d}"]), json.dumps({}), "v1", True, True, started, ended, ended, None,
                          uuid_of(f"finreq:{i}:{pn}"), "ARRIVAL", ended, 110, int(c["km"] * 1000), 3, True, None])
        records.append([oid, couple_id(2), pseudonym(2), json.dumps([P3, P4]), course_id(cno), c["name"], kst_date(j * 9), started, ended, 110,
                        int(c["km"] * 1000), 3, "ARRIVAL", True, json.dumps([])])
        reviews.append([f"rev_{i}", oid, P3, P4, "수락산 계곡이 시원했어요", 5, uuid_of(f"reviewreq:{i}"), ago(days=j * 9), ago(days=j * 9)])
        entries.append([uuid_of(f"pt:{i}:rev"), couple_id(2), oid, "WALK_REVIEW", f"{oid}:WALK_REVIEW", 5, False, ago(days=j * 9)])
    cur = outing_id(110)
    c10 = COURSES[10]
    outings.append([cur, couple_id(2), pseudonym(2), course_id(10), c10["name"], 1, uuid_of("startreq:110"), "IN_PROGRESS", P4, "CONFIRMED", False, 1,
                    json.dumps(POLICY), ago(minutes=47), ago(minutes=45), None, ago(minutes=3), P3])
    parts.append([cur, P3, "WALKING", json.dumps(["fcm:tok-dev-003"]), json.dumps({}), "v1", True, True, ago(minutes=46), ago(minutes=1), None, None,
                  None, None, None, None, None, None, True, None])
    parts.append([cur, P4, "CHECKING", json.dumps(["fcm:tok-dev-004"]), json.dumps({}), "v1", True, False, ago(minutes=46), ago(minutes=4), None, None,
                  None, None, None, None, None, None, True, None])
    rests.append(["rst_cur0", cur, P4, "s2", ago(minutes=25)])
    # 부부 7 · 8 대기
    for n_out, cn, cno, st, p_a, p_b, ps_a, ps_b in ((120, 7, 30, "WAITING_PARTNER", 13, 14, "READY", "INVITED"), (130, 8, 22, "WAITING_READY", 15, 16, "READY", "INVITED")):
        oid = outing_id(n_out)
        c = COURSES[cno]
        outings.append([oid, couple_id(cn), pseudonym(cn), course_id(cno), c["name"], 1, uuid_of(f"startreq:{n_out}"), st, person_id(p_b), "CONFIRMED", False,
                        1, json.dumps(POLICY), ago(minutes=8), None, None, None, person_id(p_a)])
        parts.append([oid, person_id(p_a), ps_a, json.dumps([f"fcm:tok-dev-{p_a:03d}"]), json.dumps({}), "v1", True, True, ago(minutes=7), None, None, None,
                      None, None, None, None, None, None, True, None])
        parts.append([oid, person_id(p_b), ps_b, json.dumps([f"fcm:tok-dev-{p_b:03d}"]), json.dumps({}), None, False, False, None, None, None, None,
                      None, None, None, None, None, None, False, None])

    cols_o = ["outing_id", "couple_id", "pseudonym_id", "course_id", "course_name", "bundle_version", "start_request_id", "status",
              "pacesetter_person_id", "departure_check", "weather_warning", "config_version", "policy", "requested_at", "started_at", "ended_at",
              "last_correction_at", "starter_person_id"]
    s.insert("outing", cols_o, outings, "나들이: 끝남 45(STOPPED 1 · 출발 확인 불가 4) · 진행 중 1 · 짝 기다림 1 · 준비 기다림 1")
    s.insert("outing_participant", ["outing_id", "person_id", "status", "device_tokens", "child_visibility", "location_consent_version",
                                    "permissions_granted", "location_visible_to_partner", "ready_at", "last_activity_at", "collection_stopped_at",
                                    "consent_withdrawn_at", "finish_request_id", "finish_type", "finished_at", "measured_walked_minutes",
                                    "measured_distance_meters", "measured_rest_count", "location_notice_seen", "memory_map_consented_at"], parts,
             "참여자(INVITED · READY · WALKING · CHECKING · FINISHED · STOPPED 모두)")
    s.insert("outing_record", ["outing_id", "couple_id", "pseudonym_id", "person_ids", "course_id", "course_name", "outing_date", "started_at", "ended_at",
                               "walked_minutes", "distance_meters", "rest_count", "finish_type", "completed_to_end", "location_visible_person_ids"],
             records, "나들이 기록(부부 1 = 42건 → 추억 목록 3쪽)")
    s.insert("outing_rest", ["rest_id", "outing_id", "person_id", "rest_stop_id", "started_at"], rests, "쉼 기록")
    s.insert("outing_review", ["review_id", "outing_id", "writer_id", "recipient_id", "message", "rating", "request_id", "created_at", "updated_at"],
             reviews, "한 줄 후기")
    s.insert("outing_photo", ["outing_id", "photo_id", "uploader_id", "photo_key", "size_bytes", "registered_at"], photos, "사진 등록(실제 파일은 load.py가 moto에 올림)")
    s.insert("course_like", ["person_id", "course_id", "outing_id", "liked_at"], likes, "코스 좋아요")
    s.insert("survey_answer", ["outing_id", "person_id", "skipped", "walked_together_to_end", "held_back", "held_back_reason", "satisfaction", "answered_at"],
             surveys, "세 가지 질문 답(건너뛴 것 포함)")
    s.insert("point_entry", ["entry_id", "couple_id", "outing_id", "reason", "unique_key", "points", "capped", "earned_at"], entries,
             "포인트 이력(부부 1 = 165건, 합계 1,240점 · 나들이당 한도 30점)")
    s.insert("point_summary", ["couple_id", "total_points", "updated_at"], [[couple_id(1), 1240, ago(days=6)], [couple_id(2), 15, ago(days=9)]], "포인트 합계")
    s.insert("cheer", ["cheer_id", "request_id", "couple_id", "child_id", "sender_title", "recipient_parent_id", "preset_phrase_id", "message", "status",
                       "opened_outing_id", "opened_rest_id", "opened_at", "points"], cheers, "응원(열림 82 · 대기 3)")

    # 진행 중 나들이 위치 점(암호화) · 만료 경계 점
    pts = route_points(*COURSES[10]["base"])
    loc_rows = []
    for k in range(12):
        lat, lng = pts[k]
        loc_rows.append([P3, k + 1, ago(minutes=44 - k * 3, prec=3), cur, enc(lat, lng), 8.5, True, False, kst_date(-90)])
        loc_rows.append([P4, k + 1, ago(minutes=44 - k * 3, prec=3), cur, enc(lat + 0.0003, lng + 0.0002), 12.0 if k != 5 else 80.0, True, k == 5, kst_date(-90)])
    boundary = [(1, P1, 1), (2, P1, -1), (3, P2, 0), (4, P1, 365)]   # (나들이 번호, 사람, 만료일 = 오늘 + n일)
    for n_out, pid, plus in boundary:
        lat0, lng0 = COURSES[courses_cycle[n_out % 3]]["base"]
        p5 = route_points(lat0, lng0)
        for k in range(5):
            loc_rows.append([pid, k + 1, ago(days=n_out * 6, hours=3, minutes=-k * 15, prec=3), outing_id(n_out), enc(*p5[k]), 9.0, False, False,
                             kst_date(-plus)])
    s.insert("location_point", ["person_id", "seq", "recorded_at", "outing_id", "coord_cipher", "accuracy_meters", "active", "excluded_from_judgement",
                                "expires_on"], loc_rows,
             "위치 점(좌표 암호문). 진행 중 나들이 24점(1점은 정확도 80m로 판정 제외) + 만료 경계: 나들이 1 = 내일, 2 = 어제(지남), 3 = 오늘, 4 = 추억 지도 동의 1년")
    s.insert("location_audit", ["occurred_at", "outing_id", "person_id", "kind", "detail", "withdrawn_mark"], audits + [
        [ago(minutes=46), cur, P3, "LOCATION_CONSENT", json.dumps({"consent_version": "v1", "permissions_granted": True}), False],
        [ago(minutes=45), cur, P3, "COLLECTION_START", json.dumps({}), False], [ago(minutes=46), cur, P4, "LOCATION_CONSENT", json.dumps({"consent_version": "v1", "permissions_granted": True}), False],
        [ago(minutes=5), cur, P4, "PAUSE", json.dumps({}), False]], "위치 열람 · 수집 기록")
    s.insert("participant_pause_window", ["outing_id", "person_id", "paused_at", "resumed_at"], [[cur, P4, ago(minutes=5), None]], "위치 수집 멈춤 구간(진행 중 1)")
    s.insert("rest_signal", ["signal_id", "outing_id", "pressed_at", "recorded_at"], [[uuid_of("signal:1"), cur, ago(minutes=12), ago(minutes=12)]], "우리 쉼 신호")
    s.insert("rest_alert", ["alert_id", "outing_id", "rest_stop_id", "target", "status", "decided_at", "acknowledged_at", "resent_at"],
             [["alt_cur_1", cur, "s2", "STRONGER_FIRST", "ACKNOWLEDGED", ago(minutes=28), ago(minutes=27), None],
              ["alt_cur_2", cur, "s3", "BOTH", "SENT", ago(minutes=4, seconds=59), None, None],
              ["alt_cur_3", cur, "s3", "SIMULTANEOUS", "RESENT", ago(minutes=11), None, ago(minutes=6)]], "쉬어가자 알림(전달 · 확인 · 다시 보냄)")
    s.insert("schedule_job", ["job_id", "kind", "outing_id", "person_id", "ref_id", "due_at", "status", "payload"],
             [[uuid_of("job:1"), "UNCONFIRMED_ALERT", cur, P4, "alt_cur_2", ago(seconds=-1), "PENDING", json.dumps({})],
              [uuid_of("job:2"), "NO_RESPONSE_STOP", cur, P4, None, ago(minutes=-6), "PENDING", json.dumps({})],
              [uuid_of("job:3"), "SURVEY_REMINDER", outing_id(1), P1, None, ago(days=35), "DONE", json.dumps({})],
              [uuid_of("job:4"), "RETENTION_DELETE", outing_id(130), person_id(16), None, ago(days=1), "PENDING", json.dumps({})],  # 위치 동의를 철회한 부모 16(활동 중인 사람에게 걸면 작업자가 점 전부를 지움)
              [uuid_of("job:5"), "SURVEY_REMINDER", outing_id(3), P2, None, ago(days=34), "CANCELLED", json.dumps({})]], "예약 작업(대기 · 완료 · 취소)")
    s.insert("admin_action_log", ["acted_at", "operator_id", "request_type", "target_person_id", "target_outing_id", "base_date", "rights_request_id"],
             [[ago(days=2, prec=3), "ops-rights", "DELETE_LOCATION_HISTORY", P1, outing_id(2), kst_date(30), "RR-20261211-0004"],
              [ago(days=3, prec=3), "ops-rights", "WITHDRAW_LOCATION_CONSENT", person_id(16), None, None, "RR-20261211-0005"],
              [ago(days=4, prec=3), "ops-rights", "DISABLE_MEMORY_MAP", P2, outing_id(4), None, "RR-20261211-0008"],
              [ago(days=5, prec=3), "ops-rights", "BULK_DELETE_EXPIRED", None, None, kst_date(1), "RR-20261211-0010"]], "운영자 처리 기록")
    return s, walk
