"""Connection risk engine (SPEC §6). Pure: no database, no web framework, no clock of its own.

Will the passenger make the change from Train 1 to Train 2 at the interchange?

  available  = Train 2 departure − Train 1 arrival            (point, from the cascade's likely times)
  required   = transfer duration + passenger safety buffer
  margin     = available − required
  P(miss)    = share of Monte Carlo samples where  arrival + transfer + buffer > departure
  Delay Budget = the most extra delay Train 1 can take while P(miss) stays below AT_RISK (§6.5)

Every sample uses common random numbers, so P(miss) is a monotone function of a shift in either
train, which makes the Delay Budget a clean bisection and the counterfactual exact.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from .fog_config import DEFAULT, RISK_LABEL, RISK_LEVELS, FogConfig
from .transfer import TransferEstimate
from .uncertainty import LegState, at, fog_draws, minutes, percentile, sample_leg, state_of, transfer_samples

THRESHOLDS = ("watch", "at_risk", "high_risk", "critical")


def classify(p: float | None, previous: str | None = None, cfg: FogConfig = DEFAULT) -> str:
    """Risk level from a miss probability, with hysteresis: moving DOWN needs threshold − band."""
    if p is None:
        return "UNKNOWN"
    cuts = [getattr(cfg, t) for t in THRESHOLDS]
    raw = sum(p >= c for c in cuts)                         # 0..4
    if previous in RISK_LEVELS:
        prev = RISK_LEVELS.index(previous)
        if raw < prev:                                      # only drop if clearly below the boundary
            down = sum(p >= c - cfg.hysteresis for c in cuts)
            raw = max(raw, min(prev, down))
    return RISK_LEVELS[raw]


def miss_prob(a1: list[float], d2: list[float], tr: list[float], buffer: float,
              shift1: float = 0.0, shift2: float = 0.0) -> float:
    n = len(a1)
    miss = sum(1 for i in range(n) if a1[i] + shift1 + tr[i] + buffer > d2[i] + shift2)
    return miss / n


@dataclass(frozen=True)
class ConnectionResult:
    status: str                       # OK | UNKNOWN | CANCELLED
    p_miss: float | None
    risk_level: str
    available_min: float | None
    required_min: float
    margin_min: float | None
    arr_p10: datetime | None
    arr_p50: datetime | None
    arr_p90: datetime | None
    dep_p10: datetime | None
    dep_p50: datetime | None
    dep_p90: datetime | None
    delay_budget_min: float | None    # probabilistic (§6.5); negative = over budget
    point_budget_min: float | None    # = margin
    counterfactual: str | None
    evidence_outcome: str             # PENDING | MISSED_CONFIRMED | LIKELY_MADE
    explanation: str
    range_kind: str                   # "empirical" | "scenario"
    assumptions: list[str] = field(default_factory=list)
    # samples kept for Plan B / Home-By / Wait-or-Act (minutes after `now`), not serialised
    a1: list[float] = field(default_factory=list, repr=False)
    d2: list[float] = field(default_factory=list, repr=False)
    tr: list[float] = field(default_factory=list, repr=False)


def _bisect(f, lo: float, hi: float, steps: int = 14) -> float:
    """Largest x in [lo, hi] with f(x) True, assuming f is True then False (monotone)."""
    for _ in range(steps):
        mid = (lo + hi) / 2
        if f(mid):
            lo = mid
        else:
            hi = mid
    return lo


def delay_budget(a1, d2, tr, buffer, threshold: float, cap: float = 240.0) -> float | None:
    """Most extra Train 1 delay (min) keeping P(miss) < threshold. Negative = already over by that much."""
    ok = lambda d: miss_prob(a1, d2, tr, buffer, shift1=d) < threshold  # noqa: E731
    if ok(0.0):
        if ok(cap):
            return cap
        return _bisect(ok, 0.0, cap)
    if not ok(-cap):
        return None                                   # even 4 h earlier would not save it
    return _bisect(ok, -cap, 0.0)


def _fmt_min(m: float) -> str:
    m = round(abs(m))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60} min"


def counterfactual(a1, d2, tr, buffer, level: str, cfg: FogConfig, names: dict) -> str | None:
    """One sentence: the smallest change that would move the risk level (SPEC §6.6)."""
    if level not in RISK_LEVELS:
        return None
    idx = RISK_LEVELS.index(level)
    t1, t2, nxt = names.get("t1", "Train 1"), names.get("t2", "your connecting train"), names.get("t1_next")
    if idx <= 1:                                                      # LIKELY_SAFE / WATCH: what makes it worse?
        cut = getattr(cfg, THRESHOLDS[idx])
        d = delay_budget(a1, d2, tr, buffer, cut)
        if d is None or d >= 240:
            return None
        where = f" before {nxt}" if nxt else ""
        return (f"If {t1} loses {_fmt_min(d + 1)} more{where}, this becomes "
                f"{RISK_LABEL[RISK_LEVELS[idx + 1]]}.")
    cut = getattr(cfg, THRESHOLDS[idx - 1]) - cfg.hysteresis           # AT_RISK+: what would save it?
    ok = lambda s: miss_prob(a1, d2, tr, buffer, shift2=s) < cut  # noqa: E731
    if not ok(240):
        return None
    lo, hi = 0.0, 240.0
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    return f"If {t2} is delayed by {_fmt_min(hi)} or more, this improves to {RISK_LABEL[RISK_LEVELS[idx - 1]]}."


def assess_connection(t1: LegState, t2: LegState, transfer: TransferEstimate, buffer_min: float, now: datetime,
                      cfg: FogConfig = DEFAULT, journey_key: str = "j", fog_intensity: float = 0.0,
                      previous_level: str | None = None, names: dict | None = None) -> ConnectionResult:
    names = names or {}
    required = transfer.mode_min + buffer_min
    where = names.get("interchange", "the interchange")
    t1n, t2n = names.get("t1", "Train 1"), names.get("t2", "your connecting train")
    assumptions = [f"Transfer: {transfer.explanation}", f"Your extra safety buffer: {round(buffer_min)} min."]

    # Evidence first: what really happened beats any prediction.
    evidence = "PENDING"
    if t1.actual is not None and t2.actual is not None:
        evidence = "MISSED_CONFIRMED" if minutes(t1.actual, t2.actual) < transfer.lo_min else "LIKELY_MADE"
    if t2.cancelled:
        return ConnectionResult("CANCELLED", 1.0, "CRITICAL", None, required, None, None, None, None, None, None,
                                None, None, None, None, evidence,
                                f"{t2n} has been cancelled, so this connection is not possible. Review Plan B.",
                                "scenario", assumptions)
    if t1.likely is None or t2.likely is None:
        return ConnectionResult("UNKNOWN", None, "UNKNOWN", None, required, None, None, None, None, None, None,
                                None, None, None, None, evidence,
                                "We don't have enough information about one of the trains to estimate this connection.",
                                "scenario", assumptions)

    n = cfg.samples
    fog = fog_draws(journey_key, n, cfg.seed)
    a1 = sample_leg(t1, now, n, cfg, fog, fog_intensity)
    d2 = sample_leg(t2, now, n, cfg, fog, fog_intensity)
    tr = transfer_samples(journey_key, transfer.lo_min, transfer.mode_min, transfer.hi_min, n, cfg.seed)
    p = miss_prob(a1, d2, tr, buffer_min)
    if evidence == "MISSED_CONFIRMED":
        p = 1.0
    level = classify(p, previous_level, cfg)

    a_like = t1.actual or t1.likely
    d_like = t2.actual or t2.likely
    available = minutes(a_like, d_like)
    margin = available - required
    budget = delay_budget(a1, d2, tr, buffer_min, cfg.at_risk)
    cf = counterfactual(a1, d2, tr, buffer_min, level, cfg, names)
    s1, s2 = state_of(t1, now, cfg, fog_intensity), state_of(t2, now, cfg, fog_intensity)
    empirical = (t1.actual is not None or s1.empirical) and (t2.actual is not None or s2.empirical)

    hh = lambda m: at(now, m)  # noqa: E731
    arr10, arr50, arr90 = (hh(percentile(a1, q)) for q in (10, 50, 90))
    dep10, dep50, dep90 = (hh(percentile(d2, q)) for q in (10, 50, 90))

    parts = []
    if t1.actual is not None:
        parts.append(f"{t1n} arrived at {where}.")
    else:
        parts.append(f"{t1n} is expected at {where} around {names.get('fmt', _hm)(a_like)}"
                     f" (likely between {names.get('fmt', _hm)(arr10)} and {names.get('fmt', _hm)(arr90)}).")
    if t2.actual is not None:
        parts.append(f"{t2n} has left {where}.")
    else:
        late2 = None if t2.sched is None else round(minutes(t2.sched, d_like))
        tail = "" if not late2 else (f", {late2} min late" if late2 > 0 else "")
        parts.append(f"{t2n} is expected to leave around {names.get('fmt', _hm)(d_like)}{tail}.")
    parts.append(f"That leaves about {round(available)} min to change; you need about {round(required)} min "
                 f"({round(transfer.mode_min)} min transfer + {round(buffer_min)} min buffer).")
    if s1.missed_shift_min > 0 and t1.missed_station:
        parts.append(f"{t1n} was expected at {t1.missed_station} {round(t1.missed_overdue_min)} min ago and hasn't "
                     f"been reported, so it has probably not got there yet.")
    if s1.fog_mean_min >= 1 or s2.fog_mean_min >= 1:
        parts.append("Fog on the route ahead adds extra delay risk to both trains, and they are affected together.")
    if t2.originates_here and t2.actual is None:
        parts.append(f"{t2n} starts at {where}, so it usually leaves on time.")
    if not empirical:
        assumptions.append("Too little history for one of the trains: the range is an estimated scenario range, "
                           "not a measured one.")
    assumptions.append("Probabilities come from a simulation model (1,000 scenarios), not validated real-world data.")
    return ConnectionResult("OK", round(p, 3), level, round(available, 1), round(required, 1), round(margin, 1),
                            arr10, arr50, arr90, dep10, dep50, dep90,
                            None if budget is None else round(budget, 1), round(margin, 1), cf, evidence,
                            " ".join(parts), "empirical" if empirical else "scenario", assumptions, a1, d2, tr)


def _hm(dt: datetime | None) -> str:
    if dt is None:
        return "--:--"
    from zoneinfo import ZoneInfo
    return dt.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%H:%M")


def risk_word(level: str) -> str:
    return RISK_LABEL.get(level, level)


def safe_round(x: float | None) -> float | None:
    return None if x is None or math.isnan(x) else round(x, 1)
