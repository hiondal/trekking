"""결과(.results.json) -> docs/develop/api-test-result.md 생성"""
import json, collections, datetime, pathlib
R = pathlib.Path("/Users/dreamondal/workspace/trekking")
rows = json.load(open(R / "test/api/.results.json"))
by = collections.OrderedDict()
for r in rows: by.setdefault(r["api"], []).append(r)
tot = len(rows); ok = sum(r["ok"] is True for r in rows); ng = sum(r["ok"] is False for r in rows); ob = sum(r["ok"] is None for r in rows)
L = []; A = L.append
A("# API 시험 결과  "); A("")
A(f"- 시험 일시: {datetime.date.today()}  ")
A("- 시험자: 가디언(QA)  ")
A("- 대상: 회원 8081 · 코스 8082 · 나들이 8083 · AI 추천 8084 (실기동, MariaDB 3308 · moto 5000)  ")
A("- 재실행: `sh test/api/run_all.sh` (시드 재적재 → t1 ~ t6 순차 실행 → 시드 복구)  "); A("")
A("## 1. 요약"); A("")
A("| 항목 | 값 |"); A("|---|---|")
A(f"| 시험한 API | {len(by)} / 89 |"); A(f"| 시험 건수 | {tot} |"); A(f"| 통과 | {ok} |"); A(f"| 실패 | {ng} |")
A(f"| 관찰(합격 · 불합격 판정 없음) | {ob} |"); A("")
A("## 2. API별 결과"); A("")
A("| API | 서비스 | 메서드 · 경로 | 건수 | 통과 | 실패 | 관찰 |"); A("|---|---|---|---|---|---|---|")
for a, rs in by.items():
    f = rs[0]; A(f"| {a} | {f['svc']} | {f['method']} {f['tmpl']} | {len(rs)} | {sum(r['ok'] is True for r in rs)} | {sum(r['ok'] is False for r in rs)} | {sum(r['ok'] is None for r in rs)} |")
A(""); A("## 3. 실패 · 관찰 상세"); A("")
for r in rows:
    if r["ok"] is not True:
        t = "실패" if r["ok"] is False else "관찰"
        A(f"- [{t}] {r['api']} {r['method']} {r['tmpl']} / {r['label']} / 상태 {r['status']}  ")
        if r.get("msg"): A("  " + str(r["msg"])[:200].replace("\n", " ") + "  ")
open(R / ".temp/report-body.md", "w").write("\n".join(L))
