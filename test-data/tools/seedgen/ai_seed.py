"""AI 추천 서비스 시드(ai_recommend_db): 부부 입력 · 후보 코스 · 추천 결과 · 이유 문장 틀 · 사용량."""
from __future__ import annotations

import hashlib
import json

from .common import Sql, ago, course_id, kst_date, outing_id, pseudonym
from .course_seed import BAND, SEASON, sentence_for
from .world import COURSES, N, NE, S, GN, PERSONS, VIEW_ORDER, COUPLES, level_of

KEEP = {"alembic_version", "service_config"}
TABLES = ["ranked_course", "recommendation_result", "walk_record", "comparison_group_assignment", "reason_sentence", "course_candidate",
          "couple_input", "consent_withdrawal", "region_weather_band", "llm_usage_monthly", "outbox", "processed_event"]


def build(outing_rows_for_walk: list[tuple]) -> Sql:
    s = Sql("ai_recommend_db", "couple_input", "AI 추천 서비스 테스트 데이터(부부 입력 6 · 후보 코스 15 · 추천 결과 3 · 사용량)")
    s.clear(TABLES)
    # 부부 입력: 동의한 분의 약한 쪽 체력 단계(1 ~ 3)와 가장 높은 연령대. 한 분만 동의하면 가장 보수적인 1단계
    ages = {"FIFTIES_EARLY": 0, "FIFTIES_MID": 1, "FIFTIES_LATE": 2, "SIXTIES_EARLY": 3, "SIXTIES_MID": 4, "SIXTIES_LATE": 5}
    rows = []
    for cn, (nick, region, status, pv, cv, _reg) in COUPLES.items():
        if cv == 0:
            continue
        members = [(n, p) for n, p in PERSONS.items() if p[0] == cn and p[4] == "CONSENTED"]
        lvl = min(level_of(p[2]) for _n, p in members) if len(members) >= 2 else 1
        age = max((p[3] for _n, p in members), key=lambda a: ages[a])
        rows.append([pseudonym(cn), lvl, age, region, cv, pv, 0, ago(days=30 - cn), ago(days=2)])
    s.insert("couple_input", ["pseudonym_id", "weaker_fitness_level", "age_band", "region_code", "consent_version", "profile_version",
                              "history_version", "created_at", "updated_at"], rows, "부부 입력(동의한 부부 6쌍, 지역 코드는 코스 설정 값)")
    s.insert("consent_withdrawal", ["pseudonym_id", "withdrawn_consent_version", "withdrawn_at"],
             [["ps_c00000000000000000000099", 1, ago(days=3)]], "동의 철회 기록(예전 부부 1건, 늦게 온 사건 시험용)")
    s.insert("comparison_group_assignment", ["pseudonym_id", "in_comparison_group", "assigned_at"],
             [[pseudonym(1), False, ago(days=30)], [pseudonym(2), True, ago(days=30)]], "비교 집단 배정")

    # 후보 코스(통제 · 확인 불가 코스와 점검용 코스는 후보에서 뺌)
    cand = []
    for cno, c in COURSES.items():
        if cno in (5, 6, 90):
            continue
        mins = [m for (_t, _n, m, *_r) in c["shelters"][1:] if m]
        total = sum(mins) if len(mins) == len(c["shelters"]) - 1 else None
        names = [n for (_t, n, *_r) in c["shelters"]]
        cand.append([c["region"], course_id(cno), c["km"], total, c["asc"], c["stair"], len(c["shelters"]),
                     round(sum(mins) / len(mins), 1) if mins else None, max(mins) if mins else None, kst_date(9), json.dumps(names, ensure_ascii=False), ago(hours=3)])
    s.insert("course_candidate", ["region_code", "course_id", "distance_km", "standard_walk_minutes", "ascent_level", "stair_level", "shelter_count",
                                  "average_shelter_interval_minutes", "max_shelter_interval_minutes", "last_checked_date", "facility_names",
                                  "received_at"], cand, "후보 코스 15개(코스 서비스가 발행한 것과 같은 값)")
    s.insert("region_weather_band", ["region_code", "weather_band", "season", "base_time", "candidate_version", "updated_at"],
             [[rg, band, SEASON, ago(hours=1), 1, ago(minutes=50)] for rg, band in BAND.items()], "지역별 날씨 구간 · 후보 판 번호(코스 서비스와 같은 1)")

    # 추천 결과 + 순위
    results, ranked = [], []
    region_of = {1: N, 2: NE, 3: S}
    stage_of = {1: 1, 2: 2, 3: 1}
    for cn, order in VIEW_ORDER.items():
        rg = region_of[cn]
        at = ago(hours=40) if cn == 3 else ago(hours=3)
        results.append([pseudonym(cn), rg, 3 if cn == 1 else 2, 1, ago(hours=1), 0, "rule-weights-v1", at])
        for rank, cno in enumerate(order, start=1):
            _t, typ, _r = sentence_for(cno, stage_of[cn])
            ranked.append([pseudonym(cn), rg, rank, course_id(cno), round(0.9 - 0.12 * rank, 4), BAND[rg], stage_of[cn], SEASON, typ])
    s.insert("recommendation_result", ["pseudonym_id", "region_code", "profile_version", "candidate_version", "weather_band_at", "history_version",
                                       "weight_version", "computed_at"], results, "추천 결과(부부 3 = 40시간 전)")
    s.insert("ranked_course", ["pseudonym_id", "region_code", "rank_no", "course_id", "score", "weather_band", "stage", "season", "sentence_type"],
             ranked, "순위(코스 서비스 추천 사본과 같은 순서)")

    # 이유 문장: 틀 문장만(근거 인용이 필요한 AI 문장은 실제 생성 때만 만들어짐)
    sent = []
    for cno, c in COURSES.items():
        if cno in (5, 6, 90):
            continue
        for stage in (1, 2, 3):
            text, _typ, _r = sentence_for(cno, stage)
            fp = hashlib.sha256(f"{cno}:{stage}:{BAND[c['region']]}".encode()).hexdigest()
            sent.append([course_id(cno), BAND[c["region"]], stage, SEASON, None, "TEMPLATE", "COST_LIMIT", fp, None, None, None, None, None, None,
                         ago(hours=8)])
    s.insert("reason_sentence", ["course_id", "weather_band", "stage", "season", "sentence", "sentence_type", "template_reason", "input_fingerprint",
                                 "evidence_chunk_id", "evidence_quote", "evidence_source", "evidence_fingerprint", "rag_generation", "prompt_version",
                                 "generated_at"], sent, "이유 문장 틀 행(sentence 없음 = 화면에서 틀 문장 사용)")

    # 걷기 이력(부부 1의 나들이)
    s.insert("walk_record", ["outing_id", "pseudonym_id", "course_id", "completed_to_end", "rest_count", "liked", "recorded_at", "updated_at"],
             outing_rows_for_walk, "걷기 이력(부부 1의 끝난 나들이 41건)")
    s.insert("llm_usage_monthly", ["month", "call_count", "prompt_tokens", "completion_tokens", "cost_usd", "latency_avg_ms", "latency_p95_ms",
                                   "request_count", "reuse_count"],
             [["2026-12", 240, 360000, 28800, 12.345000, 820, 1900, 400, 160], ["2026-11", 610, 910000, 73000, 22.510000, 790, 1750, 1000, 390],
              ["2026-10", 520, 780000, 62400, 19.020000, 805, 1800, 880, 360]], "LLM 월 사용량(상한 30달러: 12월 41%)")
    return s
