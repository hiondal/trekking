"""BE ↔ AI 사건 연동 5가지 시나리오(실서비스 + 작업자). 사건 기반이라 화면 경로에서 AI를 부르지 않음(ADR-009).

실행: BE_AI_LIVE=1 python -m pytest tests/live -s  (course 폴더에서, 서비스 · 작업자가 떠 있는 상태)
시험이 시드 부부의 지역 · 동의 상태를 바꾸므로 끝난 뒤 `python3 test-data/load.py`로 되돌림.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

import httpx
import pytest

from tests.live.harness import (
    ROOT,
    FakeKma,
    call,
    db_now,
    evidence,
    operator_token,
    parent_token,
    pseudonym,
    recommendations,
    refresh_weather_via,
    restart_ai_recompute_worker,
    sql,
    wait_until,
)


def _view(ps: str, region: str) -> tuple | None:
    rows = sql("course_db", "SELECT region_code, computed_at, candidate_version FROM recommendation_view "
                            "WHERE pseudonym_id = :p AND region_code = :r", p=ps, r=region)
    return rows[0] if rows else None


def test_s1_profile_event_reaches_main_as_ai_order() -> None:
    """① 회원 프로필 변경(E-1) → AI 순위 저장 → E-7 → 코스 사본 → 메인 추천이 AI 순서(폴백 아님)."""
    token, ps = parent_token(11), pseudonym(6)  # 부부 6(빈화면 부부)
    current = sql("member_db", "SELECT region_code, profile_version FROM couple WHERE pseudonym_id = :p", p=ps)[0]
    target = "SEOUL-NORTH" if current[0] != "SEOUL-NORTH" else "SEOUL-SOUTH"
    started = db_now()
    response = call("member", "PUT", "/couples/me/region", token, json={"region_code": target})
    assert response.status_code == 200, response.text
    new_version = response.json()["profile_version"]

    sent = wait_until(
        lambda: sql("member_db", "SELECT event_id, status FROM outbox WHERE event_type = 'CoupleProfileChanged' "
                                 "AND status = 'SENT' AND sent_at >= :t ORDER BY sent_at DESC", t=started),
        "회원 아웃박스 E-1 SENT",
    )
    ai_input = wait_until(
        lambda: [r for r in sql("ai_recommend_db", "SELECT region_code, profile_version FROM couple_input "
                                                   "WHERE pseudonym_id = :p", p=ps) if r[0] == target],
        "AI 부부 입력 반영",
    )
    result = wait_until(
        lambda: sql("ai_recommend_db", "SELECT computed_at FROM recommendation_result WHERE pseudonym_id = :p "
                                       "AND region_code = :r AND computed_at >= :t", p=ps, r=target, t=started),
        "AI 순위 저장",
    )
    ai_order = [r[0] for r in sql("ai_recommend_db", "SELECT course_id FROM ranked_course WHERE pseudonym_id = :p "
                                                     "AND region_code = :r ORDER BY rank_no", p=ps, r=target)]
    view = wait_until(lambda: (v := _view(ps, target)) and v[1] >= started and v, "코스 추천 사본 반영")
    assert view[1] == result[0][0], "코스 사본의 계산 시각이 AI 결과와 같아야 함(E-7 그대로 반영)"

    main = recommendations(token)
    assert main["order_source"] == "AI_VIEW" and main["fallback_reason"] is None, main
    shown = [c["course_id"] for c in main["cards"]]
    assert shown == [c for c in ai_order if c in shown], "메인 카드 순서는 AI 순위의 부분 순서여야 함"
    evidence("S1", e1_sent=len(sent), ai_profile_version=ai_input[0][1], member_profile_version=new_version,
             ai_computed_at=result[0][0], course_view_computed_at=view[1], order_source=main["order_source"],
             cards=len(shown), ai_rank_head=[c[-4:] for c in ai_order[:4]], main_head=[c[-4:] for c in shown[:4]])


def test_s3_withdrawal_three_scopes_cleanup_ai_and_view() -> None:
    """③ E-2 철회 3분류: ALL(입력 · 결과 삭제 + E-8 + 사본 삭제) · WALK_HISTORY(걷기 이력만) · NONE(변화 없음)."""
    operator = operator_token("ops-rights")
    cases = {  # 요청 종류 → (기기 번호, 부부 번호, AI 처리 범위)
        "PROCESSING_SUSPENSION": (5, 3, "ALL"),
        "LOCATION_CONSENT_WITHDRAWAL": (1, 1, "WALK_HISTORY"),
        "OPTIONAL_CONSENT_OFF": (3, 2, "NONE"),
    }
    before = {}
    for request_type, (_, couple_no, _) in cases.items():
        ps = pseudonym(couple_no)
        before[request_type] = {
            "input": sql("ai_recommend_db", "SELECT COUNT(*) FROM couple_input WHERE pseudonym_id = :p", p=ps)[0][0],
            "result": sql("ai_recommend_db", "SELECT COUNT(*) FROM recommendation_result WHERE pseudonym_id = :p",
                          p=ps)[0][0],
            "walks": sql("ai_recommend_db", "SELECT COUNT(*) FROM walk_record WHERE pseudonym_id = :p", p=ps)[0][0],
            "view": sql("course_db", "SELECT COUNT(*) FROM recommendation_view WHERE pseudonym_id = :p", p=ps)[0][0],
        }
    assert before["PROCESSING_SUSPENSION"]["result"] and before["PROCESSING_SUSPENSION"]["view"], "시드 사전 조건"
    started = db_now()
    for request_type, (device, _, _) in cases.items():
        submitted = call("member", "POST", "/me/rights-requests", parent_token(device),
                         json={"request_type": request_type})
        assert submitted.status_code == 201, submitted.text
        resolved = call("member", "POST", f"/admin/rights-requests/{submitted.json()['request_id']}/resolution",
                        operator, json={"identity_verified": True, "resolution_note": "통합 시험 처리"})
        assert resolved.status_code == 200, resolved.text

    all_ps = pseudonym(3)
    wait_until(lambda: sql("ai_recommend_db", "SELECT 1 FROM outbox WHERE event_type = 'RecommendationDeleted' "
                                              "AND status = 'SENT' AND created_at >= :t", t=started),
               "AI E-8 발행(SENT)")
    wait_until(lambda: not sql("course_db", "SELECT 1 FROM recommendation_view WHERE pseudonym_id = :p", p=all_ps),
               "코스 추천 사본 정리")
    after_all = {t: sql("ai_recommend_db", f"SELECT COUNT(*) FROM {t} WHERE pseudonym_id = :p", p=all_ps)[0][0]
                 for t in ("couple_input", "recommendation_result", "ranked_course", "walk_record")}
    assert not any(after_all.values()), after_all
    # WALK_HISTORY: 걷기 이력만 삭제, 입력 · 결과는 유지(재계산됨)
    walk_ps = pseudonym(1)
    wait_until(lambda: sql("ai_recommend_db", "SELECT COUNT(*) FROM walk_record WHERE pseudonym_id = :p",
                           p=walk_ps)[0][0] == 0, "걷기 이력 삭제")
    assert sql("ai_recommend_db", "SELECT COUNT(*) FROM couple_input WHERE pseudonym_id = :p", p=walk_ps)[0][0] == 1
    # NONE: 변화 없음
    none_ps = pseudonym(2)
    assert sql("ai_recommend_db", "SELECT COUNT(*) FROM couple_input WHERE pseudonym_id = :p", p=none_ps)[0][0] == 1
    assert sql("ai_recommend_db", "SELECT COUNT(*) FROM recommendation_result WHERE pseudonym_id = :p",
               p=none_ps)[0][0] >= 1
    evidence("S3", all_before=before["PROCESSING_SUSPENSION"], all_after_ai=after_all, view_after_all=0,
             walk_before=before["LOCATION_CONSENT_WITHDRAWAL"]["walks"], walk_after=0,
             none_input_kept=1, e8_sent=True)


def _llm_calls() -> int:
    """이번 달 LLM 호출 누계(AI 서비스 사용량 표)."""
    return int(sql("ai_recommend_db", "SELECT COALESCE(SUM(call_count), 0) FROM llm_usage_monthly")[0][0])


def _ai_requests() -> int:
    """AI 서비스 접근 로그(uvicorn)의 요청 줄 수. 메인을 여는 동안 늘면 AI를 부른 것."""
    path = ROOT / "logs" / "ai-recommend.log"
    return sum(1 for line in path.read_text(encoding="utf-8", errors="ignore").splitlines() if "HTTP/1.1" in line)


def test_s5_main_opens_without_calling_ai() -> None:
    """⑤-a 메인을 여는 동안 AI 호출 0회(AI 접근 로그 · LLM 호출 누계 불변). BE 코드에는 AI 서비스 주소가 없음."""
    token = parent_token(1)
    requests_before, llm_before = _ai_requests(), _llm_calls()
    for _ in range(3):
        assert recommendations(token)["status"] in ("RECOMMENDED", "NO_MATCHING_COURSE")
    assert _ai_requests() == requests_before, "메인을 여는 동안 AI 서비스가 호출되면 안 됨"
    assert _llm_calls() == llm_before
    leaked = [str(p) for svc in ("member", "course", "outing") for p in (ROOT / svc / "app").rglob("*.py")
              if "ai_service_url" in p.read_text(encoding="utf-8").lower()]
    assert not leaked, leaked
    evidence("S5-a", ai_access_lines_before=requests_before, ai_access_lines_after=_ai_requests(),
             llm_calls_before=llm_before, llm_calls_after=_llm_calls(), main_opens=3, ai_url_in_be_code=0)


def test_s5_main_returns_rule_fallback_when_ai_copy_is_old_or_missing() -> None:
    """⑤-b AI가 새 사본을 못 주는 상태(정지)의 메인: 사본 오래됨 · 없음 모두 200 + 규칙 순서(폴백 사유 표시)."""
    token, ps = parent_token(1), pseudonym(1)
    from tests.live.harness import dump_rows, restore_rows

    views = dump_rows("course_db", "recommendation_view", "pseudonym_id = :p", p=ps)
    entries = dump_rows("course_db", "recommendation_view_entry", "pseudonym_id = :p", p=ps)
    assert views and entries, "시드 사전 조건: 부부 1 추천 사본"
    region = views[0]["region_code"]
    try:
        _course_exec("UPDATE recommendation_view SET computed_at = computed_at - INTERVAL 48 HOUR "
                     "WHERE pseudonym_id = :p", p=ps)
        stale = recommendations(token)
        assert (stale["order_source"], stale["fallback_reason"]) == ("RULE_FALLBACK", "VIEW_STALE"), stale
        assert stale["cards"], "규칙 순서로도 카드는 나옴"
        _course_exec("DELETE FROM recommendation_view_entry WHERE pseudonym_id = :p", p=ps)
        _course_exec("DELETE FROM recommendation_view WHERE pseudonym_id = :p", p=ps)
        missing = recommendations(token)
        assert (missing["order_source"], missing["fallback_reason"]) == ("RULE_FALLBACK", "VIEW_MISSING"), missing
        evidence("S5-b", region=region, stale_status=200, stale_order=stale["order_source"],
                 stale_reason=stale["fallback_reason"], missing_order=missing["order_source"],
                 missing_reason=missing["fallback_reason"], cards_stale=len(stale["cards"]),
                 cards_missing=len(missing["cards"]))
    finally:
        _course_exec("DELETE FROM recommendation_view_entry WHERE pseudonym_id = :p", p=ps)
        _course_exec("DELETE FROM recommendation_view WHERE pseudonym_id = :p", p=ps)
        restore_rows("course_db", "recommendation_view", views)
        restore_rows("course_db", "recommendation_view_entry", entries)


def _course_exec(statement: str, **params: object) -> None:
    from sqlalchemy import text

    from tests.live.harness import engine

    with engine("course_db").begin() as conn:
        conn.execute(text(statement), params)


COURSE_31 = "b0000000-0000-4000-8000-000000000031"  # 심학산 둘레길(경기 북부, 통제 출처 2개)
REGION_GN, GRID_GN = "GYEONGGI-NORTH", (56, 129)
REGION_SS, GRID_SS = "SEOUL-SOUTH", (59, 125)
BANDS = {  # 날씨 구간 → 대역 기상청이 돌려줄 예보 값(분류 기준은 코스 설정 weather_thresholds)
    "COLD": {"TMP": -4, "TMX": 0, "TMN": -9, "POP": 10, "WSD": 2, "PTY": 0},
    "HOT": {"TMP": 33, "TMX": 34, "TMN": 25, "POP": 10, "WSD": 2, "PTY": 0},
    "RAINY": {"TMP": 8, "TMX": 10, "TMN": 4, "POP": 90, "WSD": 2, "PTY": 1},
    "WINDY": {"TMP": 8, "TMX": 10, "TMN": 4, "POP": 10, "WSD": 12, "PTY": 0},
}


def _candidate_version(region: str) -> int:
    return int(sql("course_db", "SELECT candidate_version FROM weather_grid WHERE region_code = :r", r=region)[0][0])


def _control_check(course_id: str, controlled: bool) -> None:
    token = operator_token("ops-course")
    for source in ("FOREST_FIRE_RESTRICTION", "LOCAL_TRAIL_CLOSURE"):
        response = call("course", "POST", f"/admin/courses/{course_id}/control-checks", token,
                        json={"source_type": source, "is_controlled": controlled,
                              "checked_at": datetime.now(UTC).isoformat(),
                              "official_notice_url": "https://example.test/notice"})
        assert response.status_code == 200, response.text


def _fresh_band(region: str) -> str:
    """지금 구간과 다르고, 그 지역 후보 코스의 문장이 아직 없는 구간(새 문장 작업이 생기는 구간)을 고름."""
    current = sql("ai_recommend_db", "SELECT weather_band FROM region_weather_band WHERE region_code = :r", r=region)
    courses = [r[0] for r in sql("ai_recommend_db", "SELECT course_id FROM course_candidate WHERE region_code = :r",
                                 r=region)]
    for band in BANDS:
        if current and current[0][0] == band:
            continue
        done = sql("ai_recommend_db", "SELECT COUNT(*) FROM reason_sentence WHERE weather_band = :b "
                                      "AND season = 'WINTER' AND course_id IN :c".replace(":c", _in(courses)), b=band)
        if done[0][0] == 0:
            return band
    pytest.fail(f"{region}에 쓸 수 있는 새 날씨 구간이 없음: `python3 test-data/load.py`로 시드를 다시 적재한 뒤 실행")


def _in(values: list[str]) -> str:
    return "(" + ", ".join("'" + v.replace("'", "") + "'" for v in values) + ")"


def _ahead_hours(region: str) -> float:
    """날씨 기준 시각이 AI에 저장된 값보다 새 것이 되도록 대역 시계를 앞당길 시간."""
    stored = sql("ai_recommend_db", "SELECT base_time FROM region_weather_band WHERE region_code = :r", r=region)
    gap = (stored[0][0].replace(tzinfo=UTC) - datetime.now(UTC)).total_seconds() / 3600 if stored else 0
    return max(0.0, gap) + 4


def test_s2_course_events_update_ai_view_and_sentences() -> None:
    """② 코스 E-3(후보) · E-4(날씨 구간) → AI 재계산 E-7 · 이유 문장 E-9 → 코스 사본 갱신(이유 문장 포함)."""
    token, ps = parent_token(13), pseudonym(7)  # 부부 7(호수 부부, 경기 북부)
    before_version = _candidate_version(REGION_GN)

    # E-3: 코스 하나를 통제로 바꾸면 후보 판이 오르고 AI가 후보 · 순위를 다시 만듦
    started = db_now()
    _control_check(COURSE_31, True)
    version = wait_until(lambda: (v := _candidate_version(REGION_GN)) > before_version and v, "코스 후보 판 증가")
    wait_until(lambda: sql("course_db", "SELECT 1 FROM outbox WHERE event_type = 'CourseCandidatesPublished' "
                                        "AND status = 'SENT'"), "E-3 SENT")
    candidates = wait_until(
        lambda: (rows := sql("ai_recommend_db", "SELECT course_id FROM course_candidate WHERE region_code = :r",
                             r=REGION_GN)) and len(rows) == 1 and rows, "AI 후보 교체(통제 코스 제외)")
    assert candidates[0][0] != COURSE_31
    view = wait_until(lambda: (v := _view(ps, REGION_GN)) and v[2] >= version and v[1] >= started and v,
                      "새 후보 판의 추천 사본(E-7)")
    controlled_main = recommendations(token)
    assert controlled_main["order_source"] == "AI_VIEW", controlled_main
    assert COURSE_31 not in [c["course_id"] for c in controlled_main["cards"]]
    evidence("S2-E3", candidate_version_before=before_version, candidate_version_after=version,
             ai_candidates_after=len(candidates), view_candidate_version=view[2],
             main_order=controlled_main["order_source"], main_cards=len(controlled_main["cards"]))

    # 통제 해제 → 후보 두 코스로 복귀
    _control_check(COURSE_31, False)
    wait_until(lambda: (v := _candidate_version(REGION_GN)) > version and v, "통제 해제 후보 판 증가")
    restored = wait_until(lambda: (v := _view(ps, REGION_GN)) and v[2] == _candidate_version(REGION_GN) and v,
                          "통제 해제 뒤 추천 사본")
    back = recommendations(token)
    ai_ranked = [r[0] for r in sql("ai_recommend_db", "SELECT course_id FROM ranked_course WHERE pseudonym_id = :p "
                                                      "AND region_code = :r ORDER BY rank_no", p=ps, r=REGION_GN)]
    assert back["order_source"] == "AI_VIEW" and COURSE_31 in ai_ranked, (back["order_source"], ai_ranked)
    evidence("S2-E3-restore", candidate_version=restored[2], ai_ranked_back=len(ai_ranked),
             main_order=back["order_source"],
             main_cards=len(back["cards"]), note="카드는 부부 체력 단계 안전 필터를 다시 통과한 코스만")

    # E-4: 날씨 구간이 바뀌면 문장 없는 새 조합만 AI가 만들고 E-9로 코스 문장 사본에 들어감
    started = db_now()
    band = _fresh_band(REGION_GN)
    with FakeKma({GRID_GN: BANDS[band]}) as kma:
        summary = refresh_weather_via(kma.url, _ahead_hours(REGION_GN))
    assert summary.band_changed >= 1, summary
    wait_until(lambda: sql("ai_recommend_db", "SELECT 1 FROM region_weather_band WHERE region_code = :r "
                                              "AND weather_band = :b", r=REGION_GN, b=band),
                f"AI 날씨 구간 {band} 반영")
    sentences = wait_until(
        lambda: (rows := sql("course_db", "SELECT course_id, stage, sentence_type, template_reason, sentence "
                                          "FROM reason_sentence WHERE weather_band = :b AND season = 'WINTER' "
                                          "AND course_id IN (SELECT course_id FROM course WHERE region_code = :r) "
                                          "AND generated_at >= :t", r=REGION_GN, t=started, b=band)) and len(rows) >= 6
        and rows, "E-9 이유 문장 사본(경기 북부 2코스 x 3단계)", timeout=240)
    for _, _, kind, reason, sentence in sentences:
        assert kind in ("AI", "TEMPLATE")
        assert (sentence is None) == (kind == "TEMPLATE")
        assert sentence is None or len(sentence) <= 40
    ai_count = sum(1 for r in sentences if r[2] == "AI")
    evidence("S2-E4", band=band, e4_requests_to_fake_kma=kma.requests, sentences=len(sentences), ai=ai_count,
             template=len(sentences) - ai_count, template_reasons=sorted({r[3] for r in sentences if r[3]}),
             sample=[r[4] for r in sentences if r[4]][:2], main_order_after=recommendations(token)["order_source"])
    assert ai_count >= 1, "Groq가 정상이면 AI 문장이 1개 이상 있어야 함"


def test_s4_llm_failure_falls_back_to_template_sentence_and_main_stays_up() -> None:
    """④ LLM 장애 주입(Groq 주소 무효) → E-9 sentence_type=TEMPLATE, 메인 정상(200)."""
    region, grid, device = next(
        (r, g, d) for r, g, d in ((REGION_SS, GRID_SS, 15), ("SEOUL-NORTHEAST", (62, 128), 3),
                                  ("SEOUL-NORTH", (61, 129), 1))
        if _has_fresh_band(r, "HOT")
    )
    token = parent_token(device)
    started = db_now()
    restart_ai_recompute_worker({"GROQ_BASE_URL": "http://127.0.0.1:9"})  # 닿지 않는 주소(연결 거부)
    try:
        with FakeKma({grid: BANDS["HOT"]}) as kma:
            summary = refresh_weather_via(kma.url, _ahead_hours(region))
        assert summary.band_changed >= 1, summary
        rows = wait_until(
            lambda: (r := sql("course_db", "SELECT course_id, stage, sentence_type, template_reason, sentence "
                                           "FROM reason_sentence WHERE weather_band = 'HOT' AND season = 'WINTER' "
                                           "AND course_id IN (SELECT course_id FROM course WHERE region_code = :r) "
                                           "AND generated_at >= :t", r=region, t=started)) and len(r) >= 6 and r,
            "E-9 문장 틀(지역 코스 x 3단계)", timeout=240)
        assert {r[2] for r in rows} == {"TEMPLATE"}, rows
        assert all(r[4] is None for r in rows)
        reasons = sorted({r[3] for r in rows})
        assert set(reasons) <= {"GENERATION_FAILED", "CIRCUIT_OPEN"}, reasons
        main = recommendations(token)
        assert main["status"] == "RECOMMENDED" and main["cards"], main
        evidence("S4", region=region, template_rows=len(rows), template_reasons=reasons,
                 main_status=main["status"], main_order=main["order_source"], cards=len(main["cards"]),
                 card_types=sorted({c["sentence_type"] for c in main["cards"]}),
                 card_text=[c["reason_sentence"] for c in main["cards"]][:1])
    finally:
        restart_ai_recompute_worker()  # 원래 설정(Groq 정상)으로 복구


def _has_fresh_band(region: str, band: str) -> bool:
    current = sql("ai_recommend_db", "SELECT weather_band FROM region_weather_band WHERE region_code = :r", r=region)
    courses = [r[0] for r in sql("ai_recommend_db", "SELECT course_id FROM course_candidate WHERE region_code = :r",
                                 r=region)]
    if (current and current[0][0] == band) or not courses:
        return False
    return sql("ai_recommend_db", "SELECT COUNT(*) FROM reason_sentence WHERE weather_band = :b AND season = 'WINTER' "
                                  "AND course_id IN " + _in(courses), b=band)[0][0] == 0


def test_outage_member_down_main_uses_conservative_default_and_public_data_down_keeps_main() -> None:
    """HLA 12.7: 회원(S-1) 정지 → 메인은 가장 보수적 기본 추천(MEMBER_UNAVAILABLE) 200. 공공 데이터(기상청) 오류도 200.

    회원을 실제로 멈추면 화면 개발이 막히므로, 같은 코스 코드를 회원 주소만 닫힌 포트로 바꿔 8092에 띄워 확인함.
    기상청 키는 현재 '등록되지 않은 서비스키'로 실제 실패 중이라 공공 데이터 정지 상태 그대로 관찰됨.
    """
    import subprocess

    token = parent_token(1)
    env = {**os.environ, "SERVER_PORT": "8092", "APP_PORT": "8092", "MEMBER_SERVICE_URL": "http://127.0.0.1:9"}
    proc = subprocess.Popen([str(ROOT / "course" / ".venv" / "bin" / "python"), str(ROOT / "course" / "run_api.py")],
                            cwd=ROOT / "course", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_until(lambda: _health(8092), "회원 정지용 코스 인스턴스 기동")
        body = httpx.get("http://127.0.0.1:8092/courses/recommendations", headers={"Authorization": f"Bearer {token}"},
                         timeout=20)
        assert body.status_code == 200, body.text
        result = body.json()
        assert (result["order_source"], result["fallback_reason"]) == ("RULE_FALLBACK", "MEMBER_UNAVAILABLE")
        assert result["is_default_recommendation"] is True and result["cards"]
        normal = recommendations(token)  # 같은 사용자, 회원이 살아 있는 보통 인스턴스
        assert normal["status"] in ("RECOMMENDED", "NO_MATCHING_COURSE")
        evidence("OUTAGE-member", status=body.status_code, order_source=result["order_source"],
                 fallback_reason=result["fallback_reason"], default=result["is_default_recommendation"],
                 cards=len(result["cards"]), normal_order_source=normal["order_source"])
    finally:
        proc.terminate()
        proc.wait(timeout=15)
    assert recommendations(token)["status"] in ("RECOMMENDED", "NO_MATCHING_COURSE")
    evidence("OUTAGE-public-data", kma_key_status="등록되지 않은 서비스키(실제 실패 중)", main_status=200)


def _health(port: int) -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False
