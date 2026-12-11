"""작업자(사건 소비 · 재계산 · 중계 · 밤 작업)와 색인 · 평가 CLI."""
import json
import uuid

import pytest

from app.application.models import AiRecommendError, IndexSummary, RecomputeJob, RecomputeJobType
from app.application.services.rag_eval_service import EvalResult
from app.infrastructure.broker_recompute_queue import job_from_body, job_to_body
from app.presentation import rag_eval_cli, rag_index_cli
from app.presentation.workers.event_consumer import EventConsumer, parse_event
from app.presentation.workers.nightly_job import NightlyJob
from app.presentation.workers.outbox_relay_worker import OutboxRelayWorker
from app.presentation.workers.recompute_worker import RecomputeWorker
from tests.fakes import NOW


class Recorder:
    def __init__(self, result="APPLIED", error=None):
        self.calls, self.result, self.error = [], result, error

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append((name, args))
            if self.error:
                raise self.error
            return self.result
        return call


def test_parse_event_known_unknown_and_bad_fields():
    body = {"event_id": str(uuid.uuid4()), "event_type": "CourseLiked", "schema_version": 1,
            "occurred_at": NOW.isoformat(), "outing_id": str(uuid.uuid4()), "pseudonym_id": "ps_1",
            "course_id": str(uuid.uuid4()), "extra_field": "무시"}
    assert type(parse_event(body)).__name__ == "CourseLikedEvent"
    with pytest.raises(ValueError):
        parse_event({**body, "event_type": "Unknown"})
    with pytest.raises(ValueError):
        parse_event({**body, "pseudonym_id": None})


def test_event_consumer_acks_after_handling():
    from app.application.models import HandleOutcome

    intake = Recorder(result=HandleOutcome.SKIPPED_DUPLICATE)
    body = {"event_id": str(uuid.uuid4()), "event_type": "CourseLiked", "schema_version": 1,
            "occurred_at": NOW.isoformat(), "outing_id": str(uuid.uuid4()), "pseudonym_id": "ps_1",
            "course_id": str(uuid.uuid4())}
    assert EventConsumer(intake).handle(body) is True and intake.calls[0][0] == "handle_event"


def test_recompute_worker_routes_by_job_type_and_job_from_body():
    from app.application.models import HandleOutcome

    ranking, sentence = Recorder(HandleOutcome.APPLIED), Recorder(HandleOutcome.REUSED)
    worker = RecomputeWorker(ranking, sentence)
    couple = RecomputeJob(job_type=RecomputeJobType.COUPLE_RECOMPUTE, pseudonym_id="ps_1", region_code="R")
    assert worker.handle(job_from_body(json.loads(json.dumps(job_to_body(couple))))) and ranking.calls
    body = {"job_type": "SENTENCE_GENERATE", "sentence_key": {"course_id": "c-1", "weather_band": "MILD",
                                                             "stage": 1, "season": "SPRING"}}
    assert worker.handle(job_from_body(body)) and sentence.calls
    with pytest.raises(ValueError):
        job_from_body({"job_type": "NOPE"})


def test_outbox_worker_swallows_db_error_and_sleeps_when_idle():
    relay = Recorder(error=AiRecommendError("SERVICE_UNAVAILABLE", "DB", 503))
    sleeps = []
    worker = OutboxRelayWorker(relay, 50, 2.0, sleep=sleeps.append)
    assert worker.run_once() == 0


def test_nightly_job_runs_both_and_reports_failure():
    sentence = Recorder(result=3)
    retention = Recorder(error=RuntimeError("DB 끊김"))
    summary, code = NightlyJob(sentence, retention).run()
    assert summary["sentence_retry_enqueued"] == 3 and summary["retention_deleted"] == {"error": "RuntimeError"}
    assert code == 1
    summary, code = NightlyJob(Recorder(result=0), Recorder(result={"outbox_sent": 1})).run()
    assert code == 0 and summary["retention_deleted"] == {"outbox_sent": 1}


def test_rag_index_cli_prints_summary_and_exit_codes(capsys):
    summary = IndexSummary(["a.md"], [], ["b.md"], 3, 3, "g-1", changed_course_ids=["c-1"], enqueued_jobs=2)
    service = Recorder(result=summary)
    assert rag_index_cli.main(["--dry-run"], lambda: service) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["dry_run"] is True and printed["license_skipped"] == ["b.md"] and printed["enqueued_jobs"] == 2
    failing = Recorder(error=AiRecommendError("RAG_INDEX_FAILED", "검증 실패", 500))
    assert rag_index_cli.main([], lambda: failing) == 1
    assert "RAG_INDEX_FAILED" in capsys.readouterr().err


def test_rag_eval_cli_writes_markdown(tmp_path, capsys):
    cases = tmp_path / "eval.jsonl"
    cases.write_text(json.dumps({"id": "q1", "type": "simple", "course_id": "c-1", "season": "WINTER",
                                 "weather_band": "COLD", "emphasis": [], "gold_chunk_ids": ["x"]}) + "\n")

    class Service:
        def __init__(self, mode):
            self.mode = mode
            self.retriever = Recorder(result="g-1")

        def evaluate(self, loaded):
            assert len(loaded) == 1
            return EvalResult(self.mode, 1, 1.0 if self.mode == "hybrid" else 0.5, 1.0, 0, 3.0, [])

    out = tmp_path / "result.md"
    assert rag_eval_cli.main(["--eval-set", str(cases), "--out", str(out)], Service) == 0
    report = out.read_text()
    assert "vector" in report and "hybrid" in report and "g-1" in report
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"id": "q"}\n')
    assert rag_eval_cli.main(["--eval-set", str(bad)], Service) == 1
    capsys.readouterr()
