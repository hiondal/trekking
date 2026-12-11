"""도메인 규칙 경계값 시험(외부 연결 없음)."""

from datetime import UTC, datetime, timedelta

from app.domain.entities import MeasuredRecord
from app.domain.walk.alert_rules import needs_reminder, reminder_due_at, status_after_ack
from app.domain.walk.entities import (
    IncomingLocationPoint,
    Participant,
    PauseWindow,
    RestAlert,
    StoredLocationPoint,
)
from app.domain.walk.enums import (
    AlertStatus,
    AlertTarget,
    FinishType,
    OutingStatus,
    ParticipantStatus,
    SignalResult,
)
from app.domain.walk.finish_rules import close_outcome, merge_measured
from app.domain.walk.inactivity_rules import inactivity_cutoff, is_inactive
from app.domain.walk.location_rules import collectable, excluded_from_judgement
from app.domain.walk.retention_rules import affects_location, expires_on
from app.domain.walk.separation_rules import decide_correction, distance_meters
from app.domain.walk.signal_rules import decide_signal, delayed_minutes

T0 = datetime(2026, 12, 12, 1, 0, tzinfo=UTC)


def point(seq=1, at=T0, lat=37.5, lng=127.0):
    return StoredLocationPoint("p", "o", seq, at, lat, lng, 10.0, True, False)


def test_signal_bundle_boundary_is_inclusive_at_window():
    assert decide_signal(None, T0, 60) == SignalResult.SENT
    assert decide_signal(T0, T0 + timedelta(seconds=59), 60) == SignalResult.BUNDLED
    assert decide_signal(T0, T0 + timedelta(seconds=60), 60) == SignalResult.BUNDLED
    assert decide_signal(T0, T0 + timedelta(seconds=61), 60) == SignalResult.SENT


def test_delayed_minutes_under_one_minute_is_zero():
    assert delayed_minutes(T0, T0 + timedelta(seconds=59)) == 0
    assert delayed_minutes(T0, T0 + timedelta(minutes=3, seconds=1)) == 3
    assert delayed_minutes(T0 + timedelta(minutes=1), T0) == 0


def test_reminder_only_for_sent_alert_in_progress_outing():
    alert = RestAlert("a", "o", "r", AlertTarget.BOTH, AlertStatus.SENT, T0)
    assert needs_reminder(alert, OutingStatus.IN_PROGRESS)
    assert not needs_reminder(alert, OutingStatus.ENDED)
    alert.status = AlertStatus.ACKNOWLEDGED
    assert not needs_reminder(alert, OutingStatus.IN_PROGRESS)
    assert reminder_due_at(T0, 5) == T0 + timedelta(minutes=5)
    assert status_after_ack(AlertStatus.RESENT) == AlertStatus.RESENT
    assert status_after_ack(AlertStatus.SENT) == AlertStatus.ACKNOWLEDGED


def test_inactivity_boundary_59_60_61_minutes():
    assert not is_inactive(T0, T0 + timedelta(minutes=59), 60)
    assert is_inactive(T0, T0 + timedelta(minutes=60), 60)
    assert is_inactive(T0, T0 + timedelta(minutes=61), 60)
    assert not is_inactive(None, T0, 60)
    assert inactivity_cutoff(T0, 60) == T0 - timedelta(minutes=60)


def test_accuracy_exclusion_boundary():
    assert not excluded_from_judgement(50.0, 50)
    assert excluded_from_judgement(50.1, 50)


def test_collectable_rejects_before_start_pause_stop_finish_withdrawn():
    base = Participant("o", "p", ParticipantStatus.WALKING)
    incoming = IncomingLocationPoint(1, T0 + timedelta(minutes=5), 37.5, 127.0, 10.0, True)
    assert collectable(incoming, base, T0, [])
    assert not collectable(incoming, base, None, [])
    assert not collectable(incoming, base, T0 + timedelta(minutes=6), [])
    assert not collectable(incoming, base, T0, [PauseWindow(T0 + timedelta(minutes=4), None)])
    assert collectable(incoming, base, T0, [PauseWindow(T0 + timedelta(minutes=1), T0 + timedelta(minutes=5))])
    for field in ("collection_stopped_at", "finished_at", "consent_withdrawn_at"):
        stopped = Participant("o", "p", ParticipantStatus.WALKING)
        setattr(stopped, field, T0 + timedelta(minutes=5))
        assert not collectable(incoming, stopped, T0, [])


def test_distance_is_about_111_meters_per_001_degree_latitude():
    assert 105 < distance_meters(37.5, 127.0, 37.501, 127.0) < 118


def test_correction_decisions_cover_every_reason():
    kw = dict(now=T0, last_correction_at=None, threshold_meters=300, interval_seconds=30, max_point_age_seconds=180)
    assert decide_correction(None, point(), **kw).reason == "NO_POINT"
    old = point(at=T0 - timedelta(seconds=181))
    assert decide_correction(old, point(), **kw).reason == "STALE_POINT"
    assert decide_correction(point(), point(lat=37.5001), **kw).reason == "WITHIN_THRESHOLD"
    far = point(lat=37.51)
    assert decide_correction(point(), far, **kw).needed is True
    kw["last_correction_at"] = T0 - timedelta(seconds=10)
    assert decide_correction(point(), far, **kw).reason == "WITHIN_INTERVAL"


def test_close_outcome_variants():
    def person(status, finish=None):
        p = Participant("o", "x", status)
        p.finish_type = finish
        return p

    assert not close_outcome([person(ParticipantStatus.FINISHED), person(ParticipantStatus.WALKING)]).closed
    both = close_outcome([person(ParticipantStatus.FINISHED, FinishType.ARRIVAL)] * 2)
    assert both.closed and both.outing_status == OutingStatus.ENDED and both.completed_to_end
    mixed = close_outcome([person(ParticipantStatus.FINISHED, FinishType.MIDWAY), person(ParticipantStatus.STOPPED)])
    assert mixed.outing_status == OutingStatus.ENDED and not mixed.completed_to_end
    stopped = close_outcome([person(ParticipantStatus.STOPPED)] * 2)
    assert stopped.outing_status == OutingStatus.STOPPED
    assert not close_outcome([]).closed


def test_merge_measured_takes_smaller_distance_and_larger_rest_count():
    merged = merge_measured([MeasuredRecord(90, 4000, 2), MeasuredRecord(80, 4200, 3), MeasuredRecord()])
    assert (merged.walked_minutes, merged.distance_meters, merged.rest_count) == (80, 4000, 3)
    assert merge_measured([MeasuredRecord()]) == MeasuredRecord()


def test_retention_dates_use_kst_and_withdrawal_types():
    # 2026-12-12 16:00 UTC = 한국 12-13 01:00
    assert str(expires_on(datetime(2026, 12, 12, 16, 0, tzinfo=UTC), 90)) == "2027-03-13"
    assert affects_location("WITHDRAWAL") and affects_location("LOCATION_CONSENT_WITHDRAWAL")
    assert not affects_location("FITNESS_CONSENT_WITHDRAWAL")
