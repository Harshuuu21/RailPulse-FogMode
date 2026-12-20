"""Validation of operator actions (services.validate_event), without a database.

Taps are stored to the second; times typed in the app are whole minutes. A typed time in the
same minute as a neighbouring record must be accepted and kept in order.
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.engine import Source, StopFacts, StopPlan, recompute
from app.models import ACTUAL, OVERRIDE
from app.seed import ROUTES, STATIONS
from app.services import validate_event

START = datetime(2026, 12, 4, 12, 30, tzinfo=timezone.utc)   # 18:00 IST


def at(minutes: float) -> datetime:
    return START + timedelta(minutes=minutes)


ROWS = ROUTES[("12722", "Dakshin Express")]
PLAN = [StopPlan(i, code, None if a is None else at(a), None if d is None else at(d), run, halt, True)
        for i, (code, a, d, run, halt) in enumerate(ROWS, start=1)]
NAMES = {i: STATIONS[code][0] for i, (code, *_rest) in enumerate(ROWS, start=1)}


def check(facts, now, etype, kind, seq, value, reason=None):
    preds = {p.seq: p for p in recompute(PLAN, facts, now)}
    return validate_event(PLAN, NAMES, facts, preds, now, etype, kind, seq, value, reason)


def test_departure_typed_in_same_minute_as_tapped_arrival_is_accepted():
    facts = {1: StopFacts(actual_dep=at(0)), 2: StopFacts(actual_arr=at(150 + 40 / 60))}  # 20:30:40 IST
    stored = check(facts, at(152), ACTUAL, "dep", 2, at(150))                             # typed 20:30
    assert stored == at(150 + 40 / 60)   # kept in order: not before the arrival


def test_departure_a_minute_before_the_arrival_is_refused():
    facts = {1: StopFacts(actual_dep=at(0)), 2: StopFacts(actual_arr=at(150 + 40 / 60))}
    with pytest.raises(HTTPException) as e:
        check(facts, at(152), ACTUAL, "dep", 2, at(149))
    assert e.value.status_code == 422 and "can't be before the arrival" in e.value.detail["message"]


def test_correction_in_same_minute_as_next_record_is_kept_in_order():
    facts = {1: StopFacts(actual_dep=at(0)),
             2: StopFacts(actual_arr=at(150), actual_dep=at(155 + 10 / 60))}
    stored = check(facts, at(160), ACTUAL, "arr", 2, at(155 + 30 / 60), reason="Typed the wrong time")
    assert stored == at(155 + 10 / 60)


def test_correction_after_the_next_record_is_refused():
    facts = {1: StopFacts(actual_dep=at(0)),
             2: StopFacts(actual_arr=at(150), actual_dep=at(155 + 10 / 60))}
    with pytest.raises(HTTPException) as e:
        check(facts, at(160), ACTUAL, "arr", 2, at(156), reason="Typed the wrong time")
    assert "after the next recorded time" in e.value.detail["message"]


def test_estimate_in_same_minute_as_earliest_possible_is_not_flagged_for_review():
    # Left Agra at 20:35:30 -> earliest possible Jhansi arrival is 23:00:30 (fastest run 145 min).
    facts = {1: StopFacts(actual_dep=at(0)),
             2: StopFacts(actual_arr=at(150), actual_dep=at(155.5))}
    now = at(156)
    stored = check(facts, now, OVERRIDE, "arr", 3, at(300), reason="Making up time")   # typed 23:00
    assert stored == at(300.5)
    facts[3] = StopFacts(override_arr=stored)
    jhansi = next(p for p in recompute(PLAN, facts, now) if p.seq == 3)
    assert jhansi.arr.source == Source.OPERATOR and not jhansi.arr.needs_review


def test_estimate_a_minute_before_earliest_possible_is_refused():
    facts = {1: StopFacts(actual_dep=at(0)),
             2: StopFacts(actual_arr=at(150), actual_dep=at(155.5))}
    with pytest.raises(HTTPException) as e:
        check(facts, at(156), OVERRIDE, "arr", 3, at(299), reason="Making up time")
    assert e.value.detail["earliest"] == at(300.5).isoformat()
