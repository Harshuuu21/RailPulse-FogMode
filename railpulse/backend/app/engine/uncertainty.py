"""Uncertainty model for one train at the interchange (Fog Mode, SPEC §6.2 and §8.5).

Pure: no database, no clock of its own. It turns what the cascade engine knows about a train
(likely time, best-case floor, when it was last really observed, whether an expected milestone went
unreported, how much of its remaining run is inside the fog region) into a distribution of times.

The same `UncertaintyState` feeds BOTH the Monte Carlo samples (so the risk) and the Fog Score's
freshness factor (fog_score.py), so the range shown and the confidence shown can never contradict
each other (SPEC §8.3 consistency rule).

The model, in words:
  centre   = the cascade's likely time (never re-implemented here)
  spread   σ = sqrt(σ0² + q·Δt)        σ0 from past forecast errors at this horizon (or a documented
                                         fallback), Δt = minutes since the last meaningful observation
  skew     errors are right-skewed: the late side is wider than the early side
  floor    never earlier than the cascade best case; a passenger departure never before its timetable
  evidence an expected milestone that passed unreported means the train has probably not got there
           yet: with probability 1 − r the centre is the clock-pushed time, with r the unpushed time
  fog      every sample shares one fog severity Z ≥ 0; each train adds β·hours-in-fog·intensity·Z
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache

from .fog_config import DEFAULT, FogConfig


@dataclass(frozen=True)
class LegState:
    """What we know about one train's event at the interchange (arrival of Train 1 or departure of Train 2)."""
    key: str                                   # stable id: same leg -> same random numbers (less jitter)
    event: str                                 # "arr" | "dep"
    likely: datetime | None                    # cascade likely time (clock-pushed when overdue)
    sched: datetime | None
    best: datetime | None = None               # cascade best case: physically fastest (hard floor)
    unpushed: datetime | None = None           # likely time as of the last observation (no clock push)
    actual: datetime | None = None             # it already happened
    floor_sched: bool = False                  # passenger departure: never before the timetable
    started: bool = True                       # has the train left its origin?
    last_obs_at: datetime | None = None        # time of the last MEANINGFUL observation (SPEC §8.2A)
    last_obs_label: str | None = None          # e.g. "Departed Jhansi"
    last_source: str = "TIMETABLE"             # source of the newest information about this train
    stations_ahead: int = 0                    # reporting stations before the interchange
    hist_sigma_min: float | None = None        # σ of past forecast errors at this horizon (None = no history)
    hist_samples: int = 0
    originates_here: bool = False              # Train 2 STARTS at the interchange
    fog_hours: float = 0.0                     # hours of remaining running inside the fog region
    missed_station: str | None = None          # an expected milestone that passed unreported
    missed_overdue_min: float = 0.0
    next_obs_station: str | None = None        # next station we expect a report from
    next_obs_p50: datetime | None = None
    next_obs_p75: datetime | None = None
    next_obs_p25: datetime | None = None
    cancelled: bool = False
    corrections: int = 0                       # recent corrected reports (observation consistency)
    out_of_order: int = 0                      # reports received out of order
    needs_review: bool = False                 # a crew estimate became impossible
    passenger_conflict: bool = False           # a passenger report disagrees with an actual


@dataclass(frozen=True)
class UncertaintyState:
    sigma_min: float              # spread at the interchange
    sigma0_min: float             # spread without the silence term
    silence_min: float            # Δt: minutes since the last meaningful observation
    empirical: bool               # σ0 from history (True) or the documented fallback (False)
    missed_shift_min: float       # how much later the pushed centre is than the unpushed one
    fog_mean_min: float           # expected extra delay from fog at the current intensity


def silence_minutes(leg: LegState, now: datetime) -> float:
    """Δt: UNEXPECTED silence, i.e. minutes since the next report was due (its missed milestone).

    A train between two stations is quiet by design; that normal spread is already in σ0 (measured by
    replaying past journeys from each report). Only silence beyond the expected report adds doubt.
    A train that should have left its origin but never reported counts from its scheduled departure."""
    if leg.actual is not None or not leg.missed_station:
        return 0.0
    return max(0.0, leg.missed_overdue_min)


def state_of(leg: LegState, now: datetime, cfg: FogConfig = DEFAULT, fog_intensity: float = 0.0) -> UncertaintyState:
    if leg.actual is not None or leg.likely is None:
        return UncertaintyState(0.0, 0.0, 0.0, leg.hist_samples >= cfg.min_history_samples, 0.0, 0.0)
    horizon_h = max(0.0, (leg.likely - now).total_seconds() / 3600)
    if leg.originates_here and leg.event == "dep" and not leg.started:
        sigma0, empirical = cfg.origin_dep_sigma_min, True
    elif leg.hist_sigma_min is not None and leg.hist_samples >= cfg.min_history_samples:
        sigma0, empirical = max(cfg.sigma_floor_min, leg.hist_sigma_min), True
    else:
        sigma0, empirical = cfg.sigma_floor_min + cfg.sigma_per_sqrt_hour_min * math.sqrt(horizon_h), False
    dt = silence_minutes(leg, now)
    sigma = max(cfg.sigma_floor_min, math.sqrt(sigma0 ** 2 + cfg.silence_var_per_min * dt))
    shift = 0.0
    if leg.unpushed is not None and leg.likely is not None:
        shift = max(0.0, (leg.likely - leg.unpushed).total_seconds() / 60)
    fog_mean = cfg.fog_minutes_per_hour * leg.fog_hours * fog_intensity * math.sqrt(2 / math.pi)
    return UncertaintyState(sigma, sigma0, dt, empirical, shift, fog_mean)


# ───────────────────────────── random numbers ─────────────────────────────
# Common random numbers: a leg always draws the same standard normals for the same key and seed,
# so comparing the original connection with alternatives (or Δ-shifted Delay Budget runs) differs
# only because the inputs differ, never because of noise.

@lru_cache(maxsize=512)
def normals(key: str, n: int, seed: int) -> tuple[float, ...]:
    rng = random.Random(f"{seed}:{key}:z")
    return tuple(rng.gauss(0.0, 1.0) for _ in range(n))


@lru_cache(maxsize=512)
def uniforms(key: str, n: int, seed: int) -> tuple[float, ...]:
    rng = random.Random(f"{seed}:{key}:u")
    return tuple(rng.random() for _ in range(n))


def fog_draws(journey_key: str, n: int, seed: int) -> tuple[float, ...]:
    """One shared fog severity per sample (half-normal, Z ≥ 0: fog only ever delays)."""
    return tuple(abs(z) for z in normals(f"{journey_key}:fog", n, seed))


def sample_leg(leg: LegState, now: datetime, n: int, cfg: FogConfig = DEFAULT, fog: tuple[float, ...] | None = None,
               fog_intensity: float = 0.0) -> list[float]:
    """n sampled times for this leg, in minutes after `now`. Deterministic for a given key and seed."""
    if leg.actual is not None:
        v = (leg.actual - now).total_seconds() / 60
        return [v] * n
    if leg.likely is None:
        raise ValueError("No likely time for this leg.")
    st = state_of(leg, now, cfg, fog_intensity)
    z = normals(leg.key, n, cfg.seed)
    u = uniforms(leg.key, n, cfg.seed)
    likely = (leg.likely - now).total_seconds() / 60
    unpushed = likely - st.missed_shift_min
    best = None if leg.best is None else (leg.best - now).total_seconds() / 60
    sched = None if (leg.sched is None or not leg.floor_sched) else (leg.sched - now).total_seconds() / 60
    beta = cfg.fog_minutes_per_hour * leg.fog_hours * fog_intensity
    out = []
    for i in range(n):
        centre = unpushed if (st.missed_shift_min > 0 and u[i] < cfg.unreported_prob) else likely
        e = st.sigma_min * (cfg.late_scale * z[i] if z[i] > 0 else cfg.early_scale * z[i])
        t = centre + e + (beta * fog[i] if (fog and beta) else 0.0)
        if best is not None:
            t = max(t, best)
        if sched is not None:
            t = max(t, sched)
        out.append(max(t, 0.0))          # it hasn't happened yet, so it can't be in the past
    return out


def transfer_samples(journey_key: str, lo: float, mode: float, hi: float, n: int, seed: int) -> list[float]:
    """Triangular(lo, mode, hi) transfer durations (minutes), common random numbers per journey."""
    u = uniforms(f"{journey_key}:transfer", n, seed)
    if hi <= lo:
        return [mode] * n
    c = (mode - lo) / (hi - lo)
    out = []
    for x in u:
        out.append(lo + math.sqrt(x * (hi - lo) * (mode - lo)) if x < c
                   else hi - math.sqrt((1 - x) * (hi - lo) * (hi - mode)))
    return out


# ───────────────────────────── small helpers ─────────────────────────────

def percentile(values: list[float], pct: float) -> float:
    if not values:
        raise ValueError("no values")
    s = sorted(values)
    k = (len(s) - 1) * pct / 100
    f = math.floor(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def at(now: datetime, minutes: float) -> datetime:
    return (now + timedelta(minutes=minutes)).replace(microsecond=0)


def minutes(a: datetime, b: datetime) -> float:
    """b − a in minutes."""
    return (b - a).total_seconds() / 60
