"""Fog Mode pure engines: connection risk, uncertainty, Fog Score, transfer, Plan B, decision time, alerts.

No database. Times are built relative to a fixed NOW; seeds are fixed, so results are reproducible.
"""
import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.engine.alert_policy import Context, Snapshot, plan_alerts
from app.engine.alternatives import ServiceOption, evaluate_plan_b, night_overlap_min
from app.engine.baselines import compare_timeline, run_backtest
from app.engine.connection import assess_connection, classify, miss_prob
from app.engine.decision_time import decide
from app.engine.fog_config import DEFAULT
from app.engine.fog_score import assess_fog
from app.engine.transfer import StationProfile, estimate_transfer
from app.engine.uncertainty import LegState, sample_leg, state_of

NOW = datetime(2026, 12, 18, 2, 0, tzinfo=timezone.utc)      # 07:30 IST
M = lambda m: None if m is None else NOW + timedelta(minutes=m)  # noqa: E731
CFG = replace(DEFAULT, samples=600)
TR = estimate_transfer(StationProfile("NGP", 12, 8, 18, "simulation", False, True), "3", "5")


def t1(arr=60, sched=60, last_obs=-10, **kw):
    base = dict(key="t1", event="arr", likely=M(arr), sched=M(sched), best=M(min(arr, sched) - 15),
                unpushed=M(arr), last_obs_at=M(last_obs), last_source="ACTUAL", stations_ahead=2,
                hist_sigma_min=5.0, hist_samples=10, next_obs_station="Betul", next_obs_p50=M(20),
                next_obs_p25=M(17), next_obs_p75=M(26))
    base.update(kw)
    return LegState(**base)


def t2(dep=90, sched=90, key="t2", **kw):
    base = dict(key=key, event="dep", likely=M(dep), sched=M(sched), floor_sched=True, last_obs_at=M(-5),
                last_source="ACTUAL", hist_sigma_min=4.0, hist_samples=10)
    base.update(kw)
    return LegState(**base)


def conn(a, b, buffer=5, **kw):
    return assess_connection(a, b, TR, buffer, NOW, CFG, journey_key="test", **kw)


# ───────────── connection engine ─────────────

def test_positive_margin_is_likely_safe():
    r = conn(t1(arr=60), t2(dep=100))
    assert r.margin_min > 0 and r.risk_level == "LIKELY_SAFE" and r.p_miss < 0.2
    assert r.delay_budget_min > 0


def test_negative_margin_is_at_risk_or_worse_and_over_budget():
    r = conn(t1(arr=83), t2(dep=90))          # 7 min available, ~17 required
    assert r.margin_min < 0 and r.risk_level in ("HIGH_RISK", "CRITICAL")
    assert r.delay_budget_min is not None and r.delay_budget_min < 0


def test_both_trains_late_connection_survives():
    late1 = conn(t1(arr=100, sched=60), t2(dep=90))
    both = conn(t1(arr=100, sched=60), t2(dep=135, sched=90))
    assert late1.p_miss > 0.9 and both.p_miss < late1.p_miss and both.risk_level in ("LIKELY_SAFE", "WATCH")


def test_unknown_and_cancelled():
    assert conn(t1(), t2(dep=None)).risk_level == "UNKNOWN"
    r = conn(t1(), t2(cancelled=True))
    assert r.status == "CANCELLED" and r.risk_level == "CRITICAL"


def test_confirmed_miss_needs_evidence():
    predicted = conn(t1(arr=95), t2(dep=90))
    assert predicted.evidence_outcome == "PENDING"                   # a prediction is never a confirmed miss
    missed = conn(t1(actual=M(-10)), t2(actual=M(-12)))
    assert missed.evidence_outcome == "MISSED_CONFIRMED" and missed.p_miss == 1.0


def test_best_case_floor_never_violated():
    leg = t1(arr=60, best=M(55), hist_sigma_min=30)
    s = sample_leg(leg, NOW, 600, CFG)
    assert min(s) >= 55 - 1e-9


def test_reproducible_with_same_seed():
    assert conn(t1(arr=70), t2()).p_miss == conn(t1(arr=70), t2()).p_miss


def test_fog_beta_zero_means_independent_and_fog_adds_risk():
    clear = conn(t1(arr=70, fog_hours=2), t2(), fog_intensity=0.0)
    plain = conn(t1(arr=70), t2(), fog_intensity=1.0)
    assert clear.p_miss == plain.p_miss                              # no fog intensity -> no fog term
    foggy = conn(t1(arr=70, fog_hours=2), t2(), fog_intensity=1.0)
    assert foggy.p_miss > clear.p_miss


def test_shared_fog_protects_when_train2_passes_through_fog():
    origin = conn(t1(arr=72, fog_hours=3), t2(originates_here=True, started=False, last_obs_at=None),
                  fog_intensity=1.0)
    through = conn(t1(arr=72, fog_hours=3), t2(fog_hours=3), fog_intensity=1.0)
    assert through.p_miss < origin.p_miss


def test_missed_milestone_moves_range_later():
    plain = conn(t1(arr=60), t2(dep=95))
    missed = conn(t1(arr=75, unpushed=M(60), missed_station="Betul", missed_overdue_min=15), t2(dep=95))
    assert missed.arr_p50 > plain.arr_p50 and missed.p_miss > plain.p_miss
    assert "probably not got there yet" in missed.explanation


def test_delay_budget_consistency():
    base = conn(t1(arr=60), t2(dep=100))
    shifted = conn(t1(arr=60 + base.delay_budget_min + 1), t2(dep=100))
    assert shifted.p_miss >= CFG.at_risk - 0.06                      # adding the budget reaches AT_RISK
    assert base.counterfactual and "more" in base.counterfactual


def test_hysteresis_classification():
    assert classify(0.41) == "AT_RISK"
    assert classify(0.38, previous="AT_RISK") == "AT_RISK"           # inside the band: stays
    assert classify(0.33, previous="AT_RISK") == "WATCH"
    assert classify(None) == "UNKNOWN"


# ───────────── invariants (seeded random loops) ─────────────

@pytest.mark.parametrize("seed", range(6))
def test_invariants(seed):
    rng = random.Random(seed)
    a, d = rng.randint(40, 90), rng.randint(70, 120)
    base = conn(t1(arr=a), t2(dep=d, sched=d)).p_miss
    assert conn(t1(arr=a + 7), t2(dep=d, sched=d)).p_miss >= base                 # more T1 delay never helps
    assert conn(t1(arr=a), t2(dep=d + 7, sched=d)).p_miss <= base        # later T2 never hurts
    long_tr = estimate_transfer(None, None, None, "ELDERLY")
    r_long = assess_connection(t1(arr=a), t2(dep=d, sched=d), long_tr, 5, NOW, CFG, journey_key="test")
    assert r_long.p_miss >= base                                         # longer transfer never helps
    fresh, stale = t1(arr=a, last_obs=-5), t1(arr=a, last_obs=-40)
    assert state_of(stale, NOW, CFG).sigma_min >= state_of(fresh, NOW, CFG).sigma_min
    f_fresh = assess_fog(fresh, t2(dep=d), NOW, CFG).data_confidence
    f_stale = assess_fog(stale, t2(dep=d), NOW, CFG).data_confidence
    assert f_stale <= f_fresh                                            # staler never raises confidence


# ───────────── Fog Score ─────────────

def test_fog_score_fresh_vs_stale_and_recovery():
    fresh = assess_fog(t1(last_obs=-3), t2(), NOW, CFG)
    assert fresh.classification in ("HIGH", "MODERATE") and not fresh.fog_mode
    stale = assess_fog(t1(last_obs=-70, missed_station="Betul", missed_overdue_min=25), t2(), NOW, CFG)
    assert stale.fog_mode and stale.fog_index > fresh.fog_index
    assert any("Betul" in r for r in stale.reasons) and stale.restore_estimate > stale.data_confidence
    # hysteresis: once on, it stays on until confidence clearly recovers
    mid = assess_fog(t1(last_obs=-25), t2(), NOW, CFG, previous_fog_mode=True)
    assert mid.fog_mode == (mid.data_confidence < CFG.fog_off_above)


def test_fog_score_sources_history_and_missing_factors():
    est = assess_fog(t1(last_source="OPERATOR"), t2(), NOW, CFG)
    act = assess_fog(t1(last_source="ACTUAL"), t2(), NOW, CFG)
    assert act.source > est.source
    thin = assess_fog(t1(hist_samples=0), t2(), NOW, CFG)
    assert thin.history < act.history and any("history" in m for m in thin.missing)
    none_yet = assess_fog(t1(last_obs_at=None, started=False), t2(last_obs_at=None, started=False), NOW, CFG)
    assert none_yet.consistency is None and any("not measured" in n for n in none_yet.notes)
    conflict = assess_fog(t1(corrections=2, passenger_conflict=True), t2(), NOW, CFG)
    assert conflict.consistency < act.consistency


# ───────────── transfer ─────────────

def test_transfer_cases_and_presets():
    p = StationProfile("NGP", 12, 8, 18)
    same = estimate_transfer(p, "2", "2")
    diff = estimate_transfer(p, "2", "6")
    unknown = estimate_transfer(p, None, None)
    assert same.mode_min < diff.mode_min < unknown.mode_min and unknown.platform_case == "UNKNOWN"
    assert "conservative" in unknown.explanation and "not verified" in unknown.explanation
    wheel = estimate_transfer(p, "2", "6", "WHEELCHAIR")
    assert wheel.mode_min == pytest.approx(diff.mode_min * 2, rel=0.01) and not wheel.verified


# ───────────── Plan B ─────────────

def _options():
    return [
        ServiceOption(1, "12105", "Original", t2(dep=90, key="o1"), M(220), M(220), is_current=True),
        ServiceOption(2, "09811", "Intercity", t2(dep=115, key="o2", originates_here=True, started=False,
                                                  last_obs_at=None), M(240), M(240)),
        ServiceOption(3, "12859", "Gitanjali", t2(dep=150, key="o3"), M(290), M(290)),
        ServiceOption(4, "09817", "Night", t2(dep=990, key="o4", originates_here=True, started=False,
                                             last_obs_at=None), M(1140), M(1140)),
        ServiceOption(5, "09999", "Cancelled", t2(dep=130, key="o5", cancelled=True), M(260), M(260)),
    ]


def _plan(arr=95, **kw):
    c = conn(t1(arr=arr), t2(dep=90, key="o1"))
    return c, evaluate_plan_b(c.a1, c.tr, 5, _options(), NOW, CFG, arrival_p50=c.arr_p50,
                              original_dest_sched=M(220), timetable_complete=True, **kw)


def test_plan_b_discovery_ranking_and_labels():
    c, plan = _plan()
    by = {o.run_id: o for o in plan.options}
    assert not by[5].feasible and by[5].reason == "Cancelled"
    assert plan.recommended_id in (2, 3) and plan.recommended_id != 1
    assert "LAST" in by[4].labels and by[4].cold_wait_min > 0
    assert any("SAFEST" in o.labels for o in plan.options)
    assert plan.home_p90 is not None and plan.p_stranded < 0.05
    for o in plan.options:
        if o.feasible:
            assert o.explanation


def test_plan_b_no_alternative_and_stranded():
    c = conn(t1(arr=95), t2(dep=90, key="o1"))
    only = [ServiceOption(1, "12105", "Original", t2(dep=90, key="o1"), M(220), M(220), is_current=True)]
    plan = evaluate_plan_b(c.a1, c.tr, 5, only, NOW, CFG)
    assert plan.no_alternative and plan.recommended_id is None and plan.p_stranded > 0.5
    assert "won't invent" in plan.explanation or "No " in plan.explanation


def test_plan_b_stability_keeps_previous_when_close():
    _, first = _plan()
    other = 3 if first.recommended_id == 2 else 2
    _, again = _plan(previous_recommended=other)
    rec_scores = {o.run_id: o.score for o in again.options if o.score is not None}
    if rec_scores[other] >= rec_scores[first.recommended_id] * (1 - CFG.switch_margin):
        assert again.recommended_id == other
    else:
        assert again.recommended_id == first.recommended_id


def test_home_by_more_options_never_later():
    c = conn(t1(arr=95), t2(dep=90, key="o1"))
    opts = _options()
    fewer = evaluate_plan_b(c.a1, c.tr, 5, [opts[0], opts[2]], NOW, CFG)
    more = evaluate_plan_b(c.a1, c.tr, 5, opts, NOW, CFG)
    assert more.home_p90 <= fewer.home_p90


def test_night_overlap():
    # 21:30 -> 23:30 IST = 16:00 -> 18:00 UTC: 90 minutes after 22:00 IST
    a = datetime(2026, 12, 18, 16, 0, tzinfo=timezone.utc)
    assert night_overlap_min(a, a + timedelta(hours=2)) == 90


# ───────────── decision time / Wait or Act ─────────────

def test_monitor_when_safe():
    c = conn(t1(arr=60), t2(dep=100, key="o1"))
    plan = evaluate_plan_b(c.a1, c.tr, 5, _options(), NOW, CFG, arrival_p50=c.arr_p50)
    d = decide(c, plan, t1(arr=60), NOW, 5, CFG)
    assert d.state == "MONITOR" and d.wait_or_act == "MONITOR" and d.action == "CONTINUE_MONITORING"
    assert d.deadline_kind in ("INFORMATIONAL", None)


def test_wait_for_update_when_update_before_deadline_could_change():
    # borderline connection: the next report decides it, and it arrives well before the deadline
    leg = t1(arr=74)
    c = conn(leg, t2(dep=95, key="o1"))
    opts = [ServiceOption(1, "12105", "Original", t2(dep=95, key="o1"), M(220), M(220), is_current=True),
            ServiceOption(3, "12859", "Gitanjali", t2(dep=300, key="o3"), M(440), M(440))]
    plan = evaluate_plan_b(c.a1, c.tr, 5, opts, NOW, CFG, arrival_p50=c.arr_p50)
    d = decide(c, plan, leg, NOW, 5, CFG)
    assert CFG.watch <= c.p_miss
    assert d.update_could_change is True and d.next_obs_at < d.deadline
    assert d.wait_or_act == "WAIT_FOR_UPDATE" and d.action == "WAIT_FOR_UPDATE" and "Betul" in d.action_text


def test_act_now_when_update_comes_after_deadline():
    leg = t1(arr=74, next_obs_p50=M(150), next_obs_p25=M(140), next_obs_p75=M(170))
    c = conn(leg, t2(dep=95, key="o1"))
    opts = [ServiceOption(1, "12105", "Original", t2(dep=95, key="o1"), M(220), M(220), is_current=True),
            ServiceOption(2, "09811", "Intercity", t2(dep=115, key="o2"), M(240), M(240))]
    plan = evaluate_plan_b(c.a1, c.tr, 5, opts, NOW, CFG, arrival_p50=c.arr_p50)
    d = decide(c, plan, leg, NOW, 5, CFG)
    assert d.wait_or_act == "ACT_NOW" and d.action != "WAIT_FOR_UPDATE"
    assert "No new information will arrive before your deadline" in d.action_text


def test_window_expired_is_not_a_confirmed_departure():
    leg = t1(arr=120)
    c = conn(leg, t2(dep=90, key="o1"))
    plan = evaluate_plan_b(c.a1, c.tr, 5, _options(), NOW + timedelta(minutes=100), CFG)
    d = decide(c, plan, leg, NOW + timedelta(minutes=100), 5, CFG)
    assert d.state == "WINDOW_EXPIRED" and d.action == "VERIFY_INFO"
    assert c.evidence_outcome == "PENDING"


def test_no_alternative_deadline_and_last_service_warning():
    leg = t1(arr=80)
    c = conn(leg, t2(dep=90, key="o1"))
    only = [ServiceOption(1, "12105", "Original", t2(dep=90, key="o1"), M(220), M(220), is_current=True)]
    plan = evaluate_plan_b(c.a1, c.tr, 5, only, NOW, CFG)
    d = decide(c, plan, leg, NOW, 5, CFG)
    assert d.deadline_kind == "NO_ALTERNATIVE" and d.last_service_warning


# ───────────── alerts ─────────────

CTX = Context("Do X.", "Conn.", "Fog.", "Confidence 70/100.", "Plan B: 12859.", "Budget: +5 min", "Nagpur", "12105")


def snap(action="CONTINUE_MONITORING", **kw):
    base = dict(action=action, wait_or_act="MONITOR", risk_level="LIKELY_SAFE", p_miss=0.1, fog_mode=False,
                data_confidence=80, recommended_id=None, deadline=None)
    base.update(kw)
    return Snapshot(**base)


def test_core_rule_only_action_changes_push():
    assert plan_alerts(None, snap(), NOW, "j", CTX) == []                         # quiet start
    same = plan_alerts(snap(risk_level="LIKELY_SAFE"), snap(risk_level="WATCH", p_miss=0.25), NOW, "j", CTX)
    assert not any(a.push for a in same)                                          # risk moved, action didn't
    up = plan_alerts(snap(), snap("PREPARE_PLAN_B", risk_level="WATCH"), NOW, "j", CTX)
    assert [a.type for a in up if a.push] == ["CONNECTION_AT_RISK"]
    down = plan_alerts(snap("PREPARE_PLAN_B"), snap(), NOW, "j", CTX)
    assert down[0].type == "CONNECTION_RECOVERED" and down[0].severity == "SUCCESS"


def test_duplicate_keys_and_cooldown():
    a = plan_alerts(snap(), snap("PREPARE_PLAN_B"), NOW, "j", CTX)
    b = plan_alerts(snap(), snap("PREPARE_PLAN_B"), NOW, "j", CTX)
    assert [x.key for x in a] == [x.key for x in b]                               # same inputs -> same keys
    recent = [("CONNECTION_AT_RISK", "PREPARE_PLAN_B", NOW - timedelta(minutes=3))]
    flip = plan_alerts(snap("WAIT_FOR_UPDATE"), snap("PREPARE_PLAN_B"), NOW, "j", CTX, recent=recent)
    assert not flip[0].push                                                       # flip-flop within cooldown


def test_always_notify_and_silent_events():
    cancel = plan_alerts(snap(), snap("CONSIDER_SWITCHING", t2_cancelled=True), NOW, "j", CTX)
    assert cancel[0].type == "CONNECTION_CANCELLED" and cancel[0].push
    gone = plan_alerts(snap("PREPARE_PLAN_B", recommended_id=7), snap("PREPARE_PLAN_B", unavailable_ids=(7,)),
                       NOW, "j", CTX)
    assert gone[0].type == "RECOMMENDED_UNAVAILABLE"
    fog = plan_alerts(snap(), snap(fog_mode=True), NOW, "j", CTX)
    assert fog[0].type == "FOG_MODE_ON" and not fog[0].push
    dl = plan_alerts(snap("PREPARE_PLAN_B"), snap("PREPARE_PLAN_B", deadline=NOW + timedelta(minutes=10)),
                     NOW, "j", CTX)
    assert dl[0].type == "DEADLINE_APPROACHING" and dl[0].push


# ───────────── baselines ─────────────

def test_backtest_runs_and_is_labelled():
    r = run_backtest(n=30, samples=200)
    assert "Not a real-world" in r["label"] and set(r["methods"]) == {"timetable", "constant", "fog_mode"}
    assert r["methods"]["fog_mode"]["brier"] is not None and len(r["calibration"]) == 10


def test_compare_timeline():
    steps = [
        {"at": "2026-12-18T01:00:00+00:00", "t1_sched": "2026-12-18T03:30:00+00:00", "t1_last_delay": 0,
         "t2_sched": "2026-12-18T04:15:00+00:00", "required": 17, "fog_push": False, "fog_warn": False},
        {"at": "2026-12-18T02:00:00+00:00", "t1_sched": "2026-12-18T03:30:00+00:00", "t1_last_delay": 40,
         "t2_sched": "2026-12-18T04:15:00+00:00", "required": 17, "fog_push": True, "fog_warn": True,
         "plan_b_deadline": "2026-12-18T03:00:00+00:00", "t1_changed": True},
    ]
    r = compare_timeline(steps)
    assert r["timetable"]["first_warning"] is None and r["fog_mode"]["plan_b_ready"]
    assert r["constant"]["first_warning"] == steps[1]["at"]


def test_miss_prob_shift_monotone():
    a, d, tr = [10.0] * 5, [30.0] * 5, [10.0] * 5
    assert miss_prob(a, d, tr, 5) == 0 and miss_prob(a, d, tr, 5, shift1=6) == 1
