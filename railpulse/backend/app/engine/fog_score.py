"""Fog Score: how much can we trust the information behind the prediction? (SPEC §8). Pure.

Data Confidence (0-100) = weighted mean of four factors; Fog Index = 100 − Data Confidence.

  freshness    35%  from the SAME Δt and σ0 as the uncertainty model:  100·σ0/√(σ0² + q·Δt)
                    (so more silence can only lower confidence AND widen the range, never one alone)
  source       25%  how trustworthy the newest information is (actual > crew report > estimate > ...)
  history      20%  how many past journeys the forecast is learned from (full marks at 20 or more)
  consistency  20%  corrections, missed milestones, out-of-order reports, impossible estimates, conflicts

A factor that cannot be measured (e.g. consistency before any report exists) is left out and the
other weights are re-normalised; the breakdown says so. Train 1 counts 60%, Train 2 40%: the
passenger's own train matters most. These are configurable heuristics, not validated probabilities.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from .fog_config import DEFAULT, FogConfig
from .uncertainty import LegState, state_of

W1, W2 = 0.6, 0.4


@dataclass(frozen=True)
class FogResult:
    data_confidence: int
    fog_index: int
    classification: str
    fog_mode: bool
    freshness: int
    source: int
    history: int
    consistency: int | None
    trains: list[dict]                       # per-train breakdown
    reasons: list[str]                       # why Fog Mode is (or would be) active
    missing: list[str]
    next_observation: dict | None
    restore_estimate: int | None
    explanation: str
    notes: list[str] = field(default_factory=list)


def classify_confidence(dc: float) -> str:
    if dc >= 80:
        return "HIGH"
    if dc >= 60:
        return "MODERATE"
    if dc >= 40:
        return "LOW"
    return "SEVERE"


CLASS_LABEL = {"HIGH": "High confidence", "MODERATE": "Moderate confidence", "LOW": "Low confidence",
               "SEVERE": "Severe uncertainty"}


def _freshness(leg: LegState, now: datetime, cfg: FogConfig, fog_intensity: float) -> float:
    if leg.actual is not None:
        return 100.0
    st = state_of(leg, now, cfg, fog_intensity)
    if st.silence_min <= 0:
        f = 100.0
    else:
        s0 = max(st.sigma0_min, cfg.sigma_floor_min)
        f = 100.0 * s0 / math.sqrt(s0 ** 2 + cfg.silence_var_per_min * st.silence_min)
    if leg.missed_station:
        f *= 0.7
    return f


def _source(leg: LegState, cfg: FogConfig) -> float:
    if leg.actual is not None:
        return 100.0
    return 100.0 * cfg.source_weights.get(leg.last_source, cfg.source_weights["UNKNOWN"])


def _history(leg: LegState) -> float:
    if leg.actual is not None:
        return 100.0
    if leg.originates_here and not leg.started:
        return max(60.0, min(100.0, 15 + 85 * leg.hist_samples / 20))
    return max(15.0, min(100.0, 15 + 85 * leg.hist_samples / 20))


def _consistency(leg: LegState) -> float | None:
    if leg.last_obs_at is None and leg.actual is None and not leg.corrections and not leg.passenger_conflict:
        return None                                    # nothing reported yet: nothing to be inconsistent
    c = 100.0
    c -= 25 * min(leg.corrections, 2)
    c -= 20 if leg.missed_station else 0
    c -= 15 * min(leg.out_of_order, 2)
    c -= 20 if leg.needs_review else 0
    c -= 25 if leg.passenger_conflict else 0
    return max(0.0, c)


def _combine(a: float | None, b: float | None) -> float | None:
    if a is None and b is None:
        return None
    if a is None:
        return b
    if b is None:
        return a
    return W1 * a + W2 * b


def _score(fr, so, hi, co, cfg: FogConfig) -> float:
    parts = [(cfg.w_freshness, fr), (cfg.w_source, so), (cfg.w_history, hi), (cfg.w_consistency, co)]
    used = [(w, v) for w, v in parts if v is not None]
    return sum(w * v for w, v in used) / sum(w for w, _ in used)


def assess_fog(t1: LegState, t2: LegState, now: datetime, cfg: FogConfig = DEFAULT, fog_intensity: float = 0.0,
               previous_fog_mode: bool = False, platform_known: bool = True, names: dict | None = None,
               recommended_action: str | None = None, fmt=None) -> FogResult:
    names = names or {}
    fmt = fmt or (lambda d: d.strftime("%H:%M") if d else "--:--")
    label = {id(t1): names.get("t1", "Train 1"), id(t2): names.get("t2", "Train 2")}
    per = []
    for leg in (t1, t2):
        st = state_of(leg, now, cfg, fog_intensity)
        per.append({
            "train": label[id(leg)],
            "freshness": round(_freshness(leg, now, cfg, fog_intensity)),
            "source": round(_source(leg, cfg)),
            "source_kind": "ACTUAL" if leg.actual is not None else leg.last_source,
            "history": round(_history(leg)),
            "history_samples": leg.hist_samples,
            "consistency": None if _consistency(leg) is None else round(_consistency(leg)),
            "silence_min": round(st.silence_min),
            "last_observation": leg.last_obs_label,
            "last_observation_at": leg.last_obs_at.isoformat() if leg.last_obs_at else None,
            "missed_station": leg.missed_station,
            "done": leg.actual is not None,
        })
    fr = _combine(per[0]["freshness"], per[1]["freshness"])
    so = _combine(per[0]["source"], per[1]["source"])
    hi = _combine(per[0]["history"], per[1]["history"])
    co = _combine(per[0]["consistency"], per[1]["consistency"])
    dc = max(0.0, min(100.0, _score(fr, so, hi, co, cfg)))

    reasons, missing, notes = [], [], []
    for leg, p in zip((t1, t2), per):
        if leg.actual is not None:
            continue
        if leg.missed_station:
            reasons.append(f"{p['train']} was expected at {leg.missed_station} {round(leg.missed_overdue_min)} min ago "
                           f"and hasn't been reported")
        if leg.corrections or leg.out_of_order or leg.passenger_conflict:
            reasons.append(f"contradictory or corrected reports for {p['train']}")
        if leg.hist_samples < cfg.min_history_samples and not (leg.originates_here and not leg.started):
            missing.append(f"too little history for {p['train']} ({leg.hist_samples} past journeys)")
        if leg.last_source in ("TIMETABLE", "UNKNOWN") and leg.started:
            missing.append(f"no live report from {p['train']} yet")
    if not platform_known:
        missing.append("platforms at the interchange are not known yet")
    if co is None:
        notes.append("Observation consistency not measured yet: no reports to compare.")
    if all(leg.last_source != "PASSENGER_REPORT" for leg in (t1, t2)):
        notes.append("Only one information source per train, so source agreement is not measured.")

    stale = any(leg.missed_station and leg.actual is None for leg in (t1, t2))
    if previous_fog_mode:
        fog_mode = dc < cfg.fog_off_above or any(leg.missed_station for leg in (t1, t2))
    else:
        fog_mode = dc < cfg.fog_on_below or stale
    if dc < cfg.fog_on_below and not reasons:
        reasons.append(f"overall data confidence is low ({round(dc)}/100)")

    nxt = None
    if t1.actual is None and t1.next_obs_station:
        nxt = {"train": per[0]["train"], "station": t1.next_obs_station,
               "expected": t1.next_obs_p50.isoformat() if t1.next_obs_p50 else None,
               "expected_late": t1.next_obs_p75.isoformat() if t1.next_obs_p75 else None}

    restore = None
    if nxt and (per[0]["freshness"] < 95 or t1.missed_station):
        f1 = 100.0
        c1 = per[0]["consistency"]
        c1 = None if c1 is None else min(100.0, c1 + (20 if t1.missed_station else 0))
        s1 = max(per[0]["source"], 100.0 * cfg.source_weights["ACTUAL"])
        restore = round(_score(_combine(f1, per[1]["freshness"]), _combine(s1, per[1]["source"]), hi,
                               _combine(c1, per[1]["consistency"]), cfg))

    cls = classify_confidence(dc)
    if fog_mode:
        text = ("Fog Mode is on because " + "; ".join(reasons or ["information is becoming unreliable"]) + ". "
                "We have widened the estimated range instead of guessing, and recalculated your connection with it.")
    else:
        text = f"{CLASS_LABEL[cls]} ({round(dc)}/100). The prediction is based on recent reports from both trains."
        if reasons:
            text = f"{CLASS_LABEL[cls]} ({round(dc)}/100). Watch out: " + "; ".join(reasons) + "."
    if nxt and restore and restore > dc + 2:
        text += (f" A report from {nxt['station']} (expected around {fmt(t1.next_obs_p50)}) would bring confidence "
                 f"back to about {restore}.")
    return FogResult(round(dc), round(100 - dc), cls, fog_mode, round(fr), round(so), round(hi),
                     None if co is None else round(co), per, reasons, missing, nxt, restore, text, notes)
