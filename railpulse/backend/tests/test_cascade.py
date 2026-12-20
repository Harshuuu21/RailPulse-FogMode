"""Cascade engine tests: every rule and every case in SPEC.md section 5."""
from datetime import datetime, timedelta

import pytest

from app.engine import Source, StopFacts, StopPlan, diff, earliest_possible, recompute

START = datetime(2026, 12, 4, 18, 0)


def t(day: int, hh: int, mm: int) -> datetime:
    """Clock time on day 0 (4 Dec) or day 1 (5 Dec)."""
    return datetime(2026, 12, 4 + day, hh, mm)


def plan_dakshin() -> list[StopPlan]:
    """Demo timetable (SPEC.md 5.1): minutes from origin, fastest run, shortest halt."""
    rows = [
        # seq code  arr   dep   min_run min_halt
        (1, "NZM", None, 0, 0, 0),
        (2, "AGC", 150, 155, 140, 2),
        (3, "VGLJ", 310, 320, 145, 3),
        (4, "ET", 600, 610, 260, 3),
        (5, "NGP", 900, 910, 275, 3),
        (6, "CD", 1045, 1047, 130, 1),
        (7, "BPQ", 1080, None, 13, 0),
    ]
    m = lambda x: None if x is None else START + timedelta(minutes=x)  # noqa: E731
    return [StopPlan(s, c, m(a), m(d), r, h) for s, c, a, d, r, h in rows]


def by_code(preds):
    return {p.station_code: p for p in preds}


# ─────────────── 1. The worked night from SPEC.md, step by step ───────────────

def test_worked_example_night():
    plan = plan_dakshin()
    facts = {1: StopFacts(actual_dep=t(0, 18, 0))}

    # 1) departs Delhi on time -> timetable everywhere
    p = by_code(recompute(plan, facts, now=t(0, 18, 0)))
    assert p["NGP"].arr.value == t(1, 9, 0)
    assert p["BPQ"].arr.value == t(1, 12, 0)

    # 2) 20:10 operator: "Agra at 20:45" -> absorbed before Nagpur
    facts[2] = StopFacts(override_arr=t(0, 20, 45))
    p = by_code(recompute(plan, facts, now=t(0, 20, 10)))
    assert p["AGC"].arr.value == t(0, 20, 45) and p["AGC"].arr.source == Source.OPERATOR
    assert p["AGC"].dep.value == t(0, 20, 47)
    assert p["VGLJ"].arr.value == t(0, 23, 12)
    assert p["NGP"].arr.value == t(1, 9, 0)

    # 3) actual: Agra 20:45 / 20:50
    facts[2] = StopFacts(actual_arr=t(0, 20, 45), actual_dep=t(0, 20, 50))
    p = by_code(recompute(plan, facts, now=t(0, 20, 50)))
    assert p["VGLJ"].arr.value == t(0, 23, 15)
    assert p["NGP"].arr.value == t(1, 9, 0)

    # 4) actual: arrived Jhansi 00:10 (a delay that appears later)
    facts[3] = StopFacts(actual_arr=t(1, 0, 10))
    p = by_code(recompute(plan, facts, now=t(1, 0, 10)))
    assert p["ET"].arr.value == t(1, 4, 33)
    assert p["NGP"].arr.value == t(1, 9, 11)
    assert p["BPQ"].arr.value == t(1, 12, 0)

    # 5) actual: departed Jhansi 00:25
    facts[3] = StopFacts(actual_arr=t(1, 0, 10), actual_dep=t(1, 0, 25))
    p = by_code(recompute(plan, facts, now=t(1, 0, 25)))
    assert p["ET"].arr.value == t(1, 4, 45)
    assert p["NGP"].arr.value == t(1, 9, 23)

    # 6) 01:00 operator: "Itarsi 04:55" -> cascades
    facts[4] = StopFacts(override_arr=t(1, 4, 55))
    p = by_code(recompute(plan, facts, now=t(1, 1, 0)))
    assert p["ET"].arr.source == Source.OPERATOR
    assert p["NGP"].arr.value == t(1, 9, 33)
    assert p["BPQ"].arr.value == t(1, 12, 0)   # Chandrapur-Ballarshah slack absorbs it

    # 7) actual: Itarsi 04:52 / 04:55 (actual wins over the override)
    facts[4] = StopFacts(actual_arr=t(1, 4, 52), actual_dep=t(1, 4, 55), override_arr=t(1, 4, 55))
    p = by_code(recompute(plan, facts, now=t(1, 4, 55)))
    assert p["ET"].arr.source == Source.ACTUAL
    assert p["NGP"].arr.value == t(1, 9, 30)

    # 8) actual: Nagpur 09:25 -> faster than our fastest known run (learning signal)
    facts[5] = StopFacts(actual_arr=t(1, 9, 25))
    p = by_code(recompute(plan, facts, now=t(1, 9, 25)))
    assert p["NGP"].arr.faster_than_model is True
    assert p["NGP"].dep.value == t(1, 9, 28)
    assert p["BPQ"].arr.value == t(1, 12, 0)


# ─────────────── 2. Individual cases ───────────────

def test_on_time_shows_timetable_source():
    preds = recompute(plan_dakshin(), {}, now=t(0, 17, 0))
    assert all(p.arr.source in (None, Source.TIMETABLE) for p in preds)
    assert preds[-1].arr.value == t(1, 12, 0)


def test_delay_fully_absorbed():
    facts = {1: StopFacts(actual_dep=t(0, 18, 8))}          # 8 late, section slack 10
    p = by_code(recompute(plan_dakshin(), facts, now=t(0, 18, 8)))
    assert p["AGC"].arr.value == t(0, 20, 30)
    assert p["AGC"].arr_delay_min == 0


def test_delay_partly_recovered_station_by_station():
    facts = {1: StopFacts(actual_dep=t(0, 20, 0))}          # 120 late
    p = by_code(recompute(plan_dakshin(), facts, now=t(0, 20, 0)))
    delays = [p[c].arr_delay_min for c in ("AGC", "VGLJ", "ET", "NGP", "CD", "BPQ")]
    assert delays == sorted(delays, reverse=True)            # never grows
    assert delays[0] == 110 and delays[-1] < 120


def test_origin_never_departs_early():
    p = recompute(plan_dakshin(), {}, now=t(0, 17, 0))
    assert p[0].dep.value == t(0, 18, 0)


def test_early_arrival_waits_at_passenger_station():
    plan = plan_dakshin()
    facts = {1: StopFacts(actual_dep=t(0, 18, 0)), 2: StopFacts(actual_arr=t(0, 20, 20))}  # 10 early
    p = by_code(recompute(plan, facts, now=t(0, 20, 20)))
    assert p["AGC"].dep.value == t(0, 20, 35)               # waits for scheduled departure
    assert p["VGLJ"].arr.value == t(0, 23, 10)


def test_early_running_carries_through_technical_stop():
    plan = plan_dakshin()
    plan[1] = StopPlan(2, "AGC", plan[1].sched_arr, plan[1].sched_dep, 140, 2, is_commercial=False)
    facts = {1: StopFacts(actual_dep=t(0, 18, 0)), 2: StopFacts(actual_arr=t(0, 20, 20))}
    p = by_code(recompute(plan, facts, now=t(0, 20, 20)))
    assert p["AGC"].dep.value == t(0, 20, 25)                # leaves 10 early
    assert p["VGLJ"].arr.value == t(0, 23, 0)               # and stays early


def test_override_becomes_impossible_needs_review():
    plan = plan_dakshin()
    facts = {1: StopFacts(actual_dep=t(0, 18, 0)), 3: StopFacts(override_arr=t(0, 23, 20))}
    # later, a big delay at Agra makes 23:20 at Jhansi impossible
    facts[2] = StopFacts(actual_arr=t(0, 22, 0), actual_dep=t(0, 22, 5))
    p = by_code(recompute(plan, facts, now=t(0, 22, 5)))
    jhansi = p["VGLJ"].arr
    assert jhansi.needs_review is True
    assert jhansi.override_value == t(0, 23, 20)
    assert jhansi.value == t(1, 0, 30)                       # 22:05 + 155 - slack 10 = 00:30
    assert jhansi.source == Source.SYSTEM


def test_override_kept_when_upstream_improves():
    plan = plan_dakshin()
    facts = {1: StopFacts(actual_dep=t(0, 18, 0)), 4: StopFacts(override_arr=t(1, 4, 30))}
    p = by_code(recompute(plan, facts, now=t(0, 18, 0)))
    assert p["ET"].arr.value == t(1, 4, 30) and p["ET"].arr.source == Source.OPERATOR
    # 30 late at Itarsi, halt slack 7 -> leaves 23 late; section slack 15 -> Nagpur 8 late
    assert p["NGP"].arr.value == t(1, 9, 8)


def test_clock_pushes_events_that_did_not_happen():
    """It's 21:00, the train was due at Agra 20:30, nobody has recorded an arrival."""
    facts = {1: StopFacts(actual_dep=t(0, 18, 0))}
    p = by_code(recompute(plan_dakshin(), facts, now=t(0, 21, 0)))
    assert p["AGC"].arr.value == t(0, 21, 0)
    assert p["AGC"].arr.clock_adjusted is True
    assert p["AGC"].arr.source == Source.SYSTEM
    assert p["VGLJ"].arr.value > t(0, 23, 10)               # the delay cascades


def test_origin_not_departed_after_schedule_slides_with_clock():
    p = recompute(plan_dakshin(), {}, now=t(0, 18, 30))
    assert p[0].dep.value == t(0, 18, 30) and p[0].dep.clock_adjusted


def test_expired_override_needs_review():
    """The operator said 20:40 at Agra; it's 20:50 and the train still hasn't arrived."""
    facts = {1: StopFacts(actual_dep=t(0, 18, 0)), 2: StopFacts(override_arr=t(0, 20, 40))}
    p = by_code(recompute(plan_dakshin(), facts, now=t(0, 20, 50)))
    assert p["AGC"].arr.needs_review and p["AGC"].arr.value == t(0, 20, 50)


def test_earliest_possible_for_override_validation():
    plan = plan_dakshin()
    facts = {1: StopFacts(actual_dep=t(0, 18, 0)),
             2: StopFacts(actual_arr=t(0, 20, 45), actual_dep=t(0, 20, 50))}
    now = t(0, 21, 0)
    assert earliest_possible(plan, facts, now, 3, "arr") == t(0, 23, 15)   # 20:50 + 145
    assert earliest_possible(plan, facts, now, 3, "dep") == t(0, 23, 20)   # commercial: not before schedule
    with pytest.raises(ValueError):
        earliest_possible(plan, facts, now, 1, "arr")
    with pytest.raises(ValueError):
        earliest_possible(plan, facts, now, 7, "dep")


def test_diff_lists_only_moved_times():
    plan = plan_dakshin()
    before = recompute(plan, {1: StopFacts(actual_dep=t(0, 18, 0))}, now=t(0, 18, 0))
    after = recompute(plan, {1: StopFacts(actual_dep=t(0, 18, 0)), 3: StopFacts(actual_arr=t(1, 0, 10))},
                      now=t(1, 0, 10))
    changed = {(c.station_code, c.kind) for c in diff(before, after)}
    assert ("VGLJ", "arr") in changed and ("NGP", "arr") in changed
    assert ("AGC", "arr") not in changed            # already passed: not pushed by the clock
    assert all(c.after is not None for c in diff(before, after))


def test_terminus_and_origin_have_no_missing_side():
    p = recompute(plan_dakshin(), {}, now=t(0, 17, 0))
    assert p[0].arr.value is None and p[-1].dep.value is None


def test_delays_never_negative_for_late_train_and_monotonic_times():
    """Property check: for any departure delay, times along the route never go backwards."""
    plan = plan_dakshin()
    for late in range(0, 300, 7):
        preds = recompute(plan, {1: StopFacts(actual_dep=t(0, 18, 0) + timedelta(minutes=late))},
                          now=t(0, 18, 0) + timedelta(minutes=late))
        times = [x for p in preds for x in (p.arr.value, p.dep.value) if x is not None]
        assert times == sorted(times)
        assert all((p.arr_delay_min or 0) >= 0 for p in preds)


def test_unrecorded_earlier_station_is_not_clock_pushed():
    facts = {1: StopFacts(actual_dep=t(0, 18, 0)), 3: StopFacts(actual_arr=t(1, 0, 10))}
    p = by_code(recompute(plan_dakshin(), facts, now=t(1, 0, 10)))
    assert p["AGC"].arr.value == t(0, 20, 30) and not p["AGC"].arr.clock_adjusted
    assert p["VGLJ"].dep.value >= t(1, 0, 10)                # the pending departure still respects now
