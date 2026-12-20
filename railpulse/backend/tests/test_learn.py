"""Likely vs best case: typical section times learned from past journeys (SPEC.md section 4)."""
from dataclasses import replace
from datetime import timedelta

from app.engine import StopFacts, best_case, learn, recompute, with_learned
from app.engine.learn import MIN_SAMPLES
from tests.test_cascade import START, by_code, plan_dakshin, t


def shift(plan, days):
    d = timedelta(days=days)
    return [replace(s, sched_arr=s.sched_arr and s.sched_arr - d, sched_dep=s.sched_dep and s.sched_dep - d)
            for s in plan]


def past_journey(days_ago, late_min, agc_run, agc_halt=5):
    """A past run of the Delhi -> Agra section: left `late_min` late, took `agc_run` minutes."""
    plan = shift(plan_dakshin(), days_ago)
    left = plan[0].sched_dep + timedelta(minutes=late_min)
    arr = left + timedelta(minutes=agc_run)
    return plan, {1: StopFacts(actual_dep=left), 2: StopFacts(actual_arr=arr, actual_dep=arr + timedelta(minutes=agc_halt))}


# ─────────────── engine: typical figure ───────────────

def test_no_history_means_likely_equals_best_case():
    facts = {1: StopFacts(actual_dep=t(0, 20, 0))}                      # 120 late
    assert recompute(plan_dakshin(), facts, now=t(0, 20, 0)) == best_case(plan_dakshin(), facts, now=t(0, 20, 0))


def test_typical_run_wins_back_less_than_best_case():
    plan = plan_dakshin()
    plan[1] = replace(plan[1], typical_run_min=146)                     # scheduled 150, fastest 140
    facts = {1: StopFacts(actual_dep=t(0, 18, 30))}                     # 30 late
    likely = by_code(recompute(plan, facts, now=t(0, 18, 30)))
    best = by_code(best_case(plan, facts, now=t(0, 18, 30)))
    assert best["AGC"].arr_delay_min == 20                              # wins back all 10 spare minutes
    assert likely["AGC"].arr_delay_min == 26                            # really wins back only 4
    assert likely["AGC"].arr.value > best["AGC"].arr.value


def test_typical_halt_shortens_the_halt_less():
    plan = plan_dakshin()
    plan[1] = replace(plan[1], typical_halt_min=4)                      # scheduled 5, shortest 2
    facts = {1: StopFacts(actual_dep=t(0, 18, 0)), 2: StopFacts(actual_arr=t(0, 20, 50))}   # 20 late
    assert by_code(best_case(plan, facts, now=t(0, 20, 50)))["AGC"].dep_delay_min == 17
    assert by_code(recompute(plan, facts, now=t(0, 20, 50)))["AGC"].dep_delay_min == 19


def test_typical_slower_than_timetable_wins_back_nothing_but_adds_no_delay():
    plan = plan_dakshin()
    plan[1] = replace(plan[1], typical_run_min=170)                     # usually slower than scheduled
    late = {1: StopFacts(actual_dep=t(0, 18, 30))}
    assert by_code(recompute(plan, late, now=t(0, 18, 30)))["AGC"].arr_delay_min == 30
    on_time = {1: StopFacts(actual_dep=t(0, 18, 0))}
    assert by_code(recompute(plan, on_time, now=t(0, 18, 0)))["AGC"].arr_delay_min == 0


def test_typical_never_below_fastest():
    plan = plan_dakshin()
    plan[1] = replace(plan[1], typical_run_min=100)                     # impossible: fastest is 140
    facts = {1: StopFacts(actual_dep=t(0, 18, 30))}
    assert recompute(plan, facts, now=t(0, 18, 30)) == best_case(plan, facts, now=t(0, 18, 30))


# ─────────────── learning from past journeys ───────────────

def test_learns_the_median_of_late_runs():
    journeys = [past_journey(d, 30, run) for d, run in zip(range(1, 6), (146, 144, 150, 145, 147))]
    k = learn(journeys)
    assert k[2].run.typical_min == 146 and k[2].run.samples == 5


def test_on_time_runs_are_ignored():
    # On time, a train has no reason to hurry: its run time says nothing about recovery.
    journeys = [past_journey(d, 0, 150) for d in range(1, 6)] + [past_journey(d, 30, 142) for d in range(6, 9)]
    k = learn(journeys)
    assert k[2].run.typical_min == 142 and k[2].run.samples == 3


def test_too_little_history_gives_no_typical_figure():
    k = learn([past_journey(d, 30, 146) for d in range(1, MIN_SAMPLES)])
    assert k[2].run.typical_min is None and k[2].run.samples == MIN_SAMPLES - 1
    assert with_learned(plan_dakshin(), k)[1].typical_run_min is None


def test_learned_figure_never_below_fastest():
    k = learn([past_journey(d, 30, 120) for d in range(1, 5)])         # faster than our "fastest" 140
    assert k[2].run.typical_min == 140


def test_learns_halts_of_late_arrivals():
    k = learn([past_journey(d, 30, 146, agc_halt=h) for d, h in zip(range(1, 5), (3, 4, 4, 6))])
    assert k[2].halt.typical_min == 4


def test_learned_plan_feeds_the_engine():
    k = learn([past_journey(d, 30, 146) for d in range(1, 5)])
    plan = with_learned(plan_dakshin(), k)
    facts = {1: StopFacts(actual_dep=START + timedelta(minutes=30))}
    assert by_code(recompute(plan, facts, now=t(0, 18, 30)))["AGC"].arr_delay_min == 26
