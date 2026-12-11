"""코스 서비스 시드(course_db): 코스 18개 · 쉼터 · 통제 출처 · 추천 사본 · 제보."""
from __future__ import annotations

import json

from .common import Sql, ago, couple_id, course_id, encode_polyline, kst_date, pseudonym, route_points, shelter_id, uuid_of
from .world import COURSES, GN, GS, IW, N, NE, S, VIEW_ORDER

KEEP = {"alembic_version", "config_entry", "weather_grid"}   # 마이그레이션이 채운 표
TABLES = ["manual_control_check", "control_source", "course_license", "course_checkpoint", "course_segment", "shelter_report_group",
          "shelter", "recommendation_view_entry", "recommendation_view", "reason_sentence", "saved_course", "pass_interest",
          "weather_snapshot", "source_fetch_result", "public_trail_info", "daily_shelter_check", "course", "operation_log",
          "outbox", "processed_event"]

# 코스 밖 샛길(접근로) 쉼터: (코스, 순서) -> (걷는 분, 거리 m, 설명)
OFF_COURSE = {(1, 4): (4, 120, "길 오른쪽 샛길로 120m, 계단 없음"), (3, 5): (3, 90, "호숫가 길에서 안쪽으로 90m"),
              (2, 3): (5, 200, "계곡 쪽 내리막 200m, 젖은 날 미끄러움")}
SEASON = "WINTER"
BAND = {N: "MILD", NE: "COLD", S: "RAINY", GN: "WINDY", GS: "MILD", IW: "COLD"}
NOTICE = "https://example.org/notice/test"   # 가상 공지 주소


def sentence_for(cno: int, stage: int) -> tuple[str, str, str | None]:
    c = COURSES[cno]
    n = len(c["shelters"])
    mins = [m for (_t, _n, m, *_r) in c["shelters"][1:] if m]
    avg = round(sum(mins) / len(mins)) if mins else 0
    if stage == 1:
        return f"쉼터 {n}곳이 {avg}분 안팎마다 있어 쉬며 걷기 좋아요", "AI", None
    if stage == 2:
        return f"쉼터가 {avg}분 안팎마다 이어져 걷기 편해요", "TEMPLATE", "GENERATION_FAILED"
    return f"쉼터 {n}곳을 거쳐 가는 {c['km'] or 4}km 길이에요", "COMPARISON_TEMPLATE", None


def build(photo_prefix: str = "course/") -> Sql:
    s = Sql("course_db", "course", "코스 서비스 테스트 데이터(코스 18 · 쉼터 · 통제 출처 · 추천 사본 · 제보)")
    s.clear(TABLES)
    s.raw("-- 날씨 격자의 추천 후보 판 번호를 1로 맞춤(추천 사본 · AI 후보 판과 같은 값)")
    s.raw("UPDATE `weather_grid` SET `candidate_version` = 1;\n")

    course_rows, seg_rows, cp_rows, sh_rows, src_rows, man_rows, lic_rows = [], [], [], [], [], [], []
    for cno, c in COURSES.items():
        lat, lng = c["base"]
        pts = route_points(lat, lng)
        poly = encode_polyline(pts)
        ctl = c["ctl"]
        checked_at = ago(hours=2) if cno != 90 else None
        changed_at = ago(days=5) if cno != 90 else None
        photos = [f"{photo_prefix}{course_id(cno)}/cover.jpg"] if c["photos"] else []
        course_rows.append([course_id(cno), c["name"], c["dn"], c["region"], "REGISTERED", poly, lat, lng, c["km"],
                            "CONFIRMED" if c["km"] else "UNCONFIRMED", c["asc"], c["stair"], json.dumps(photos), ctl, checked_at, changed_at,
                            c["likes"], 0, "김현장", kst_date(9 if cno < 10 else 20), "AUTUMN" if cno % 2 else "WINTER"])
        shelters = c["shelters"]
        # 쉼터
        for i, (typ, name, mins, avail, chk, last_days) in enumerate(shelters, start=1):
            slat, slng = pts[min(len(pts) - 1, round((i - 1) / max(len(shelters) - 1, 1) * (len(pts) - 1)))]
            off = OFF_COURSE.get((cno, i))
            sh_rows.append([shelter_id(cno, i), course_id(cno), f"s{i}", typ, name, i, slat, slng, bool(off),
                            off[0] if off else None, off[1] if off else None, off[2] if off else None,
                            "김현장" if off else None, kst_date(last_days or 30) if off else None,
                            avail, chk, kst_date(last_days) if last_days is not None else None,
                            json.dumps([f"{photo_prefix}{course_id(cno)}/shelter-{i}.jpg"] if (cno == 1 and typ in ("TOILET", "BENCH")) else []),
                            "김현장" if last_days is not None else None])
        # 구간: 쉼터 k -> k+1, 표준시간 = k+1번째 쉼터의 '앞 지점에서 걷는 분'
        for k in range(1, len(shelters)):
            mins = shelters[k][2]
            seg_rows.append([course_id(cno), k, f"s{k}", f"s{k + 1}", mins, "김현장" if mins else None, kst_date(9) if mins else None])
        if cno in (1, 2) and len(shelters) > 2:
            cp_rows.append([course_id(cno), 2, 1, "솔숲 전망 바위" if cno == 1 else "물소리 다리", shelters[1][2] + shelters[2][2] // 2, pts[4][0], pts[4][1]])
        # 통제 출처
        if cno != 90:
            fire_ctl = cno == 5
            manual_type = "NATIONAL_PARK_TRAIL" if c["park"] else "LOCAL_TRAIL_CLOSURE"
            manual_hours = {6: 73, 7: 71}.get(cno, 20)
            src_rows.append([course_id(cno), "FOREST_FIRE_RESTRICTION", "산림청", f"FF-{cno:03d}", "https://www.forest.go.kr", "AUTO", fire_ctl,
                             ago(hours=2), ago(hours=2)])
            src_rows.append([course_id(cno), manual_type, "국립공원공단" if c["park"] else "관할 구청", None, "https://example.org/official", "MANUAL",
                             False, ago(hours=manual_hours), ago(hours=manual_hours)])
            man_rows.append([course_id(cno), manual_type, False, ago(hours=manual_hours), NOTICE, "ops-course"])
        # 이용 허락(공공누리)
        lic_rows.append([course_id(cno), 1, 1, "한국관광공사", "두루누비 코스 정보", False])
        if cno in (4, 20):
            lic_rows.append([course_id(cno), 2, 3, "국립공원공단", "탐방로 안내 자료", True])

    # 확인 기한 점검용 코스 90: 쉼터 47곳(확인 7개월 전부터 하루씩 더 오래됨)
    types = ["TOILET", "BENCH", "SHADE", "TEAHOUSE"]
    pts90 = route_points(*COURSES[90]["base"])
    for i in range(1, 48):
        sh_rows.append([shelter_id(90, i), course_id(90), f"s{i}", types[i % 4], f"점검용 쉼터 {i:02d}", i, pts90[i % 12][0], pts90[i % 12][1], False,
                        None, None, None, None, None, ["AVAILABLE", "UNAVAILABLE", "UNCONFIRMED"][i % 3], "RECHECKING",
                        None if i % 3 == 2 else kst_date(i, months_ago=7), json.dumps([]), "김현장"])

    s.insert("course", ["course_id", "course_name", "distinguishing_name", "region_code", "status", "route_polyline", "start_lat", "start_lng",
                        "distance_km", "distance_verification", "ascent_level", "stair_level", "photo_keys", "control_status",
                        "control_status_checked_at", "control_status_changed_at", "like_count", "bundle_version", "checked_by",
                        "checked_date", "measured_season"], course_rows, "코스 18개(6개 권역 · 통제 · 확인 불가 · 거리 미확인 · 체력 한도 초과 포함)")
    s.insert("course_segment", ["course_id", "segment_order", "from_point_ref", "to_point_ref", "standard_minutes", "measured_by", "measured_date"],
             seg_rows, "구간(표준시간 없는 구간 1건 = 심학산)")
    s.insert("course_checkpoint", ["course_id", "segment_order", "checkpoint_order", "name", "cumulative_standard_minutes", "lat", "lng"],
             cp_rows, "중간 지점")
    s.insert("shelter", ["shelter_id", "course_id", "client_ref", "shelter_type", "name", "shelter_order", "lat", "lng", "is_off_course",
                         "access_walk_minutes", "access_distance_m", "access_description", "access_measured_by", "access_measured_date",
                         "availability", "check_status", "last_checked_date", "photo_keys", "checked_by"], sh_rows,
             "쉼터(4종 · 이용 상태 3종 · 확인 상태 3종 · 6개월 경계는 아래 UPDATE)")
    # 6개월 경계: 코스 2의 쉼터 1 = 정확히 6개월 전(오늘이 기한), 쉼터 2 = 6개월 − 1일(아직), 쉼터 3 = 6개월 + 1일(지남)
    s.raw(f"UPDATE `shelter` SET `last_checked_date` = {kst_date(0, months_ago=6)} WHERE `shelter_id` = '{shelter_id(2, 1)}';")
    s.raw(f"UPDATE `shelter` SET `last_checked_date` = {kst_date(-1, months_ago=6)}, `check_status` = 'CONFIRMED' WHERE `shelter_id` = '{shelter_id(2, 2)}';")
    s.raw(f"UPDATE `shelter` SET `last_checked_date` = {kst_date(1, months_ago=6)}, `check_status` = 'RECHECKING' WHERE `shelter_id` = '{shelter_id(2, 3)}';\n")
    s.insert("control_source", ["course_id", "source_type", "agency_name", "source_ref", "official_site_url", "check_method", "is_controlled",
                                "last_success_at", "updated_at"], src_rows, "통제 출처(코스 5 = 산불 통제 중, 6 = 73시간 전, 7 = 71시간 전)")
    s.insert("manual_control_check", ["course_id", "source_type", "is_controlled", "checked_at", "official_notice_url", "operator_id"],
             man_rows, "수기 통제 확인 기록")
    s.insert("course_license", ["course_id", "license_order", "kogl_type", "agency_name", "dataset_name", "is_modified"], lic_rows, "이용 허락(공공누리)")
    s.insert("source_fetch_result", ["source_type", "agency_name", "kogl_type", "dataset_name", "is_modified", "controlled_refs", "fetched_at", "updated_at"],
             [["FOREST_FIRE_RESTRICTION", "산림청", 1, "산불 입산통제 정보", False, json.dumps(["FF-005"]), ago(hours=2), ago(hours=2)],
              ["NATIONAL_PARK_TRAIL", "국립공원공단", 1, "탐방로 통제 공지", False, json.dumps([]), ago(hours=20), ago(hours=20)],
              ["LOCAL_TRAIL_CLOSURE", "관할 구청", 2, "둘레길 폐쇄 공지", True, json.dumps([]), ago(hours=20), ago(hours=20)]], "출처별 마지막 성공값")
    s.insert("public_trail_info", ["trail_ref", "trail_name", "region_code", "kogl_type", "agency_name", "dataset_name", "is_modified"],
             [[f"DRNB-{i:03d}", nm, rg, kg, "한국관광공사", "두루누비 코스 정보", kg in (3, 4)] for i, (nm, rg, kg) in enumerate(
                 [("북한산 둘레길 우이령", N, 1), ("도봉산 계곡길", N, 1), ("불암산 둘레길", NE, 2), ("수락산 둘레길", NE, 1),
                  ("관악산 둘레길", S, 3), ("청계산 둘레길", S, 4), ("고양 호수공원길", GN, 1), ("심학산 둘레길", GN, 2)], start=1)], "공공 코스 정보 8건(공공누리 1 ~ 4유형)")
    # 날씨 저장값(지역당 1행)
    snaps = []
    for rg, band in BAND.items():
        warn = rg == S
        snaps.append([rg, band, SEASON, warn, json.dumps(["HEAVY_RAIN"] if warn else []), ago(hours=1), ago(minutes=50)])
    s.insert("weather_snapshot", ["region_code", "weather_band", "season", "has_severe_warning", "warning_types", "base_time", "saved_at"],
             snaps, "날씨 저장값(남부 = 호우 특보, 3시간 안에만 유효)")

    # 이유 문장: 코스별 · 단계(1 ~ 3)별. 지역의 현재 날씨 구간 기준
    sent = []
    for cno, c in COURSES.items():
        if cno in (90,):
            continue
        for stage in (1, 2, 3):
            text, typ, reason = sentence_for(cno, stage)
            sent.append([course_id(cno), BAND[c["region"]], stage, SEASON, text, typ, reason, ago(hours=8), ago(hours=8)])
    s.insert("reason_sentence", ["course_id", "weather_band", "stage", "season", "sentence", "sentence_type", "template_reason",
                                 "generated_at", "replaced_at"], sent, "이유 문장(AI · 틀 · 비교 틀 3종 × 코스 17 × 단계 3)")

    # 추천 사본
    views, entries = [], []
    stage_of = {1: 1, 2: 2, 3: 1}
    region_of = {1: N, 2: NE, 3: S}
    age = {1: 3, 2: 3, 3: 40}   # 부부 3 = 40시간 전(36시간 넘음 -> 오래됨 폴백)
    for cn, order in VIEW_ORDER.items():
        rg = region_of[cn]
        views.append([pseudonym(cn), rg, ago(hours=age[cn]), 1, "rule-weights-v1", ago(hours=age[cn])])
        for rank, cno in enumerate(order, start=1):
            _, typ, _r = sentence_for(cno, stage_of[cn])
            entries.append([pseudonym(cn), rg, rank, course_id(cno), round(0.9 - 0.12 * rank, 4), BAND[rg], stage_of[cn], SEASON, typ])
    s.insert("recommendation_view", ["pseudonym_id", "region_code", "computed_at", "candidate_version", "weight_version", "replaced_at"], views,
             "추천 사본(부부 1 · 2 = 최신, 부부 3 = 40시간 전 오래됨)")
    s.insert("recommendation_view_entry", ["pseudonym_id", "region_code", "rank_no", "course_id", "score", "sentence_weather_band", "sentence_stage",
                                           "sentence_season", "sentence_type"], entries, "추천 사본 순위")

    # 담은 코스 · 이용권 관심
    s.insert("saved_course", ["couple_id", "course_id", "planned_date", "saved_at"],
             [[couple_id(1), course_id(1), kst_date(-3), ago(days=5)], [couple_id(1), course_id(3), None, ago(days=4)],
              [couple_id(1), course_id(4), kst_date(-10), ago(days=3)], [couple_id(2), course_id(10), None, ago(days=2)]], "담은 코스")
    s.insert("pass_interest", ["couple_id", "feature_code", "recorded_at"],
             [[couple_id(1), "COUPLE_PASS", ago(days=6)], [couple_id(2), "OFFLINE_ROUTE", ago(days=4)]], "이용권 관심 표시")

    # 쉼터 제보 묶음(열림 8 · 처리됨 8)
    refs = [(1, 2), (1, 3), (1, 4), (2, 2), (2, 4), (3, 2), (3, 3), (4, 1), (10, 2), (11, 2), (12, 2), (20, 2), (22, 2), (30, 2), (4, 3), (21, 2)]
    reps = []
    for i, (cno, seq) in enumerate(refs):
        typ = "LOCKED" if i % 2 == 0 else "GONE"
        done = i >= 8
        reps.append([uuid_of(f"report:{i}"), shelter_id(cno, seq), typ, 1 + i % 4, ago(days=10 - i % 6), ago(days=8 - i % 6),
                     "ops-course" if done else None, ago(days=2) if done else None])
    s.insert("shelter_report_group", ["report_group_id", "shelter_id", "report_type", "report_count", "first_reported_at", "last_reported_at",
                                      "resolved_by", "resolved_at"], reps, "쉼터 제보 묶음 16건(열림 8 · 처리됨 8)")
    s.insert("daily_shelter_check", ["run_id", "checked_on", "recent_check_ratio", "overdue_shelter_ids"],
             [[f"daily-seed-{d}", kst_date(d), round(0.78 + 0.01 * d, 4), json.dumps([shelter_id(2, 3), shelter_id(90, 1)])] for d in range(3)],
             "쉼터 확인 기한 점검 기록 3일치")
    s.insert("operation_log", ["operator_id", "action", "target_id", "detail", "occurred_at"],
             [["ops-course", "COURSE_REGISTERED", course_id(1), json.dumps({"course_name": "솔숲 둘레길 1코스"}, ensure_ascii=False), ago(days=9)],
              ["ops-course", "CONTROL_MANUAL_CHECK", course_id(7), json.dumps({"source_type": "NATIONAL_PARK_TRAIL", "is_controlled": False,
                                                                                "official_notice_url": NOTICE, "status_changed": False}), ago(hours=71)],
              ["ops-course", "COURSE_REGISTERED", course_id(2), json.dumps({"course_name": "물소리 계곡 데크길"}, ensure_ascii=False), ago(days=9)]],
             "운영 조작 기록 3건")
    return s
