"""Baselines and the connection backtest (SPEC §20B, §26). Pure.

Three ways to decide whether to warn a passenger, scored on IDENTICAL reproducible scenarios:

  timetable     assumes both trains run to schedule (what a printed ticket tells you)
  constant      Train 1's latest known delay carries forward unchanged, Train 2 is assumed on time,
                and the passenger is notified on every change (a basic delay tracker)
  fog_mode      this engine: uncertainty-aware P(miss), both trains, transfer, fog, action-change alerts

The scenarios are SYNTHETIC (seeded random journeys with patchy reports and shared fog). The results
measure how the policies behave on that simulation. They are not real-world accuracy claims.
"""
from __future__ import annotations

import random
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from statistics import mean

from .connection import assess_connection
from .decision_time import advice_of
from .fog_config import DEFAULT, FogConfig
from .transfer import TransferEstimate
from .uncertainty import LegState

T0 = datetime(2026, 12, 18, 18, 0, tzinfo=timezone.utc)
STATIONS = 8                  # reporting stations before the interchange
LEG_MIN = 60                  # scheduled minutes between stations
REQUIRED_BUFFER = 0.0         # "missed" in the ground truth is physical (no personal safety buffer), so
                              # every policy is scored against the same physical definition
HORIZON_MIN = 120             # the "2 hours before arrival" snapshot
TRANSFER = TransferEstimate(12.0, 8.0, 20.0, "UNKNOWN", "LIGHT", "Travelling light", "simulation", False,
                            "About 12 min (simulation).")


def _scenario(rng: random.Random) -> dict:
    fog = rng.random() < 0.5
    report_p = rng.choice([0.9, 0.75, 0.5])
    delay, times, reported = rng.choice([0, 0, 5, 15, 30]), [], []
    for j in range(1, STATIONS + 1):
        inc = rng.gauss(5, 7) if fog else rng.gauss(0, 3)
        delay = max(-2.0, delay + max(inc, -6))
        times.append(j * LEG_MIN + delay)
        reported.append(rng.random() < report_p)
    arr_true = times[-1]
    window = rng.choice([20, 30, 40, 55, 70])
    through = rng.random() < 0.5
    t2_delay = (max(0.0, rng.gauss(15, 15)) if fog else max(0.0, rng.gauss(2, 4))) if through else max(0.0, rng.gauss(1, 2))
    dep_sched = STATIONS * LEG_MIN + window
    transfer_true = rng.triangular(8, 20, 12)
    missed = arr_true + transfer_true > dep_sched + t2_delay
    return dict(fog=fog, report_p=report_p, times=times, reported=reported, arr_true=arr_true, window=window,
                through=through, t2_delay=t2_delay, dep_sched=dep_sched, missed=missed)


def _known(sc: dict, c: float):
    """What a passenger app knows at minute c: last reported station, its delay, an overdue milestone."""
    last_j, last_delay, last_at = 0, 0.0, 0.0
    for j in range(STATIONS):
        if sc["times"][j] <= c and sc["reported"][j]:
            last_j, last_delay, last_at = j + 1, sc["times"][j] - (j + 1) * LEG_MIN, sc["times"][j]
    nxt_sched = (last_j + 1) * LEG_MIN + last_delay
    overdue = max(0.0, c - nxt_sched) if last_j < STATIONS else 0.0
    return last_j, last_delay, last_at, overdue


def _fog_leg_states(sc: dict, c: float, cfg: FogConfig):
    last_j, last_delay, last_at, overdue = _known(sc, c)
    now = T0 + timedelta(minutes=c)
    unpushed = STATIONS * LEG_MIN + last_delay
    likely = unpushed + overdue
    ahead = STATIONS - last_j
    t1 = LegState("bt:t1", "arr", T0 + timedelta(minutes=likely), T0 + timedelta(minutes=STATIONS * LEG_MIN),
                  best=T0 + timedelta(minutes=max(c, unpushed - 5 * ahead)),
                  unpushed=T0 + timedelta(minutes=unpushed), started=True,
                  last_obs_at=T0 + timedelta(minutes=last_at), last_source="ACTUAL" if last_j else "TIMETABLE",
                  stations_ahead=ahead, hist_sigma_min=2 + 3 * ahead ** 0.5, hist_samples=10,
                  fog_hours=ahead * LEG_MIN / 60, missed_station="next station" if overdue > 0 else None,
                  missed_overdue_min=overdue)
    seen = min(1.0, c / (STATIONS * LEG_MIN)) if sc["through"] else 0.0
    dep_like = sc["dep_sched"] + sc["t2_delay"] * seen
    t2 = LegState("bt:t2", "dep", T0 + timedelta(minutes=dep_like), T0 + timedelta(minutes=sc["dep_sched"]),
                  floor_sched=True, started=sc["through"], originates_here=not sc["through"],
                  last_obs_at=now if sc["through"] else None, last_source="ACTUAL" if sc["through"] else "TIMETABLE",
                  hist_sigma_min=4.0, hist_samples=10,
                  fog_hours=(1 - seen) * 4 if sc["through"] else 0.0)
    return now, t1, t2, last_delay


def _run(sc: dict, cfg: FogConfig) -> dict:
    checks = [c for c in range(30, int(sc["arr_true"]) - 5, 30)]
    req = TRANSFER.mode_min + REQUIRED_BUFFER
    out = {"_checks": checks}
    tt_warn = STATIONS * LEG_MIN + req > sc["dep_sched"]
    out["timetable"] = dict(first=checks[0] if (tt_warn and checks) else None, alerts=1 if tt_warn else 0,
                            final_warn=tt_warn, probs=[1.0 if tt_warn else 0.0] * len(checks))
    warn, first, alerts, last_pred, probs = False, None, 0, None, []
    for c in checks:
        _, d, _, _ = _known(sc, c)
        pred = STATIONS * LEG_MIN + d
        w = pred + req > sc["dep_sched"]
        if w and (not warn or pred != last_pred):
            alerts += 1
        if w and first is None:
            first = c
        warn, last_pred = w, pred
        probs.append(1.0 if w else 0.0)
    out["constant"] = dict(first=first, alerts=alerts, final_warn=warn, probs=probs)
    first, alerts, prev, probs, p = None, 0, None, [], 0.0
    for c in checks:
        now, t1, t2, _ = _fog_leg_states(sc, c, cfg)
        r = assess_connection(t1, t2, TRANSFER, REQUIRED_BUFFER, now, cfg, journey_key="bt",
                              fog_intensity=1.0 if sc["fog"] else 0.0)
        p = r.p_miss or 0.0
        a = advice_of(p, cfg)
        if prev is not None and a != prev or (prev is None and a != "monitor"):
            alerts += 1
        if p >= cfg.at_risk and first is None:
            first = c
        prev = a
        probs.append(p)
    out["fog_mode"] = dict(first=first, alerts=alerts, final_warn=p >= cfg.at_risk, probs=probs)
    return out


@lru_cache(maxsize=4)
def run_backtest(n: int = 120, seed: int = 7, samples: int = 400) -> dict:
    cfg = replace(DEFAULT, samples=samples)
    rng = random.Random(seed)
    scenarios = [_scenario(rng) for _ in range(n)]
    res = {m: [] for m in ("timetable", "constant", "fog_mode")}
    for sc in scenarios:
        r = _run(sc, cfg)
        for m in res:
            res[m].append((sc, dict(r[m], checks=r["_checks"])))

    def metrics(rows):
        missed = [(sc, r) for sc, r in rows if sc["missed"]]
        made = [(sc, r) for sc, r in rows if not sc["missed"]]
        warned_missed = [(sc, r) for sc, r in missed if r["first"] is not None]
        lead = [sc["arr_true"] - r["first"] for sc, r in warned_missed]
        planb = [1 if (sc["dep_sched"] + sc["t2_delay"] - r["first"]) >= DEFAULT.prep_buffer_min else 0
                 for sc, r in warned_missed]
        brier = [(p - (1.0 if sc["missed"] else 0.0)) ** 2 for sc, r in rows for p in r["probs"]]
        patchy = [(sc, r) for sc, r in missed if sc["report_p"] <= 0.5]
        acc = [1 if r["final_warn"] == sc["missed"] else 0 for sc, r in rows]
        # Snapshot HORIZON_MIN before the real arrival: is the passenger being warned right then?
        snap = []
        for sc, r in rows:
            idx = [i for i, c in enumerate(r["checks"]) if c <= sc["arr_true"] - HORIZON_MIN]
            if idx:
                snap.append((sc["missed"], r["probs"][idx[-1]] >= cfg.at_risk))
        snap_missed = [w for m, w in snap if m]
        snap_made = [w for m, w in snap if not m]
        return {
            "recall": round(len(warned_missed) / len(missed), 3) if missed else None,
            "false_warning_rate": round(sum(1 for _, r in made if r["first"] is not None) / len(made), 3) if made else None,
            "recall_2h": round(mean(snap_missed), 3) if snap_missed else None,
            "false_alarm_2h": round(mean(snap_made), 3) if snap_made else None,
            "accuracy": round(mean(acc), 3) if acc else None,
            "avg_lead_time_min": round(mean(lead), 1) if lead else None,
            "brier": round(mean(brier), 3) if brier else None,
            "alerts_per_journey": round(mean(r["alerts"] for _, r in rows), 2),
            "plan_b_available_at_first_warning": round(mean(planb), 3) if planb else None,
            "recall_with_patchy_reports": round(sum(1 for _, r in patchy if r["first"] is not None) / len(patchy), 3)
            if patchy else None,
        }

    # Calibration: Fog Mode probabilities bucketed into deciles vs observed miss rate.
    buckets = [[0, 0] for _ in range(10)]
    for sc, r in res["fog_mode"]:
        for p in r["probs"]:
            b = min(9, int(p * 10))
            buckets[b][0] += 1
            buckets[b][1] += 1 if sc["missed"] else 0
    calibration = [{"bucket": f"{b * 10}-{b * 10 + 10}%", "predicted": (b + 0.5) / 10, "count": c,
                    "observed": round(m / c, 3) if c else None} for b, (c, m) in enumerate(buckets)]
    return {
        "label": "Simulated scenarios (seeded). Not a real-world accuracy claim.",
        "scenarios": n, "missed": sum(1 for sc in scenarios if sc["missed"]),
        "methods": {m: metrics(rows) for m, rows in res.items()},
        "calibration": calibration,
    }


def compare_timeline(steps: list[dict]) -> dict:
    """Judge Mode side-by-side: the same recorded timeline through the three policies.

    Each step: {"at", "t1_sched", "t1_last_delay", "t2_sched", "required", "fog_push": bool, "fog_warn": bool,
                "plan_b_deadline": iso|None}
    """
    def iso(d):
        return d if isinstance(d, str) or d is None else d.isoformat()

    out = {}
    tt = [s for s in steps if datetime.fromisoformat(s["t1_sched"]) + timedelta(minutes=s["required"])
          > datetime.fromisoformat(s["t2_sched"])]
    out["timetable"] = {"first_warning": iso(tt[0]["at"]) if tt else None, "alerts": 1 if tt else 0}
    warn, first, alerts, last = False, None, 0, None
    for s in steps:
        pred = datetime.fromisoformat(s["t1_sched"]) + timedelta(minutes=s["t1_last_delay"])
        w = pred + timedelta(minutes=s["required"]) > datetime.fromisoformat(s["t2_sched"])
        if s.get("t1_changed") or w != warn:
            alerts += 1 if (w or warn) else 0
        if w and first is None:
            first = s["at"]
        warn, last = w, pred
    out["constant"] = {"first_warning": iso(first), "alerts": alerts}
    fw = next((s for s in steps if s.get("fog_warn")), None)
    out["fog_mode"] = {"first_warning": iso(fw["at"]) if fw else None,
                       "alerts": sum(1 for s in steps if s.get("fog_push")),
                       "plan_b_ready": None if fw is None else bool(
                           fw.get("plan_b_deadline")
                           and datetime.fromisoformat(fw["plan_b_deadline"]) > datetime.fromisoformat(fw["at"]))}
    return out
