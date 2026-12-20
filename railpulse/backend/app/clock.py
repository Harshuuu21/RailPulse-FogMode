"""The journey clock (demo simulation). Pure functions of a run's clock fields and the real time.

LIVE: "now" is the real clock, exactly how the product runs for real.
SIM:  now = anchor_sim + (real_now - anchor_real) * speed. Speed 0 = paused, 1 = real time,
      120 = one real minute is two journey hours. Changing speed or skipping re-anchors at the
      current journey time, so the clock never jumps backwards.
The cascade engine never knows about any of this: it only ever receives "now".
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .db import aware
from .models import LIVE, SIM, TrainRun

SPEEDS = (0, 1, 30, 60, 120, 240, 480)   # offered in the UI; anything 0..1000 is accepted
MAX_SPEED = 1000


def journey_now(run: TrainRun, real_now: datetime) -> datetime:
    if run.clock_mode != SIM or run.clock_anchor_sim is None or run.clock_anchor_real is None:
        return real_now
    elapsed = (real_now - aware(run.clock_anchor_real)).total_seconds()
    t = aware(run.clock_anchor_sim) + timedelta(seconds=max(0.0, elapsed) * (run.clock_speed or 0))
    return t.replace(microsecond=0)


def set_clock(run: TrainRun, real_now: datetime, to: datetime | None = None, speed: float | None = None) -> None:
    """Re-anchor the journey clock at `to` (default: where it is now), optionally with a new speed.
    Never moves backwards."""
    current = journey_now(run, real_now)
    target = current if to is None else max(aware(to), current)
    run.clock_mode = SIM
    run.clock_anchor_real = real_now
    run.clock_anchor_sim = target
    if speed is not None:
        run.clock_speed = float(min(max(speed, 0), MAX_SPEED))


def use_live_clock(run: TrainRun) -> None:
    run.clock_mode = LIVE
    run.clock_anchor_real = None
    run.clock_anchor_sim = None
    run.clock_speed = 1.0


def clock_view(run: TrainRun, real_now: datetime) -> dict:
    now = journey_now(run, real_now)
    sim = run.clock_mode == SIM
    return {
        "mode": run.clock_mode or LIVE,
        "now": now.isoformat(),
        "real_now": real_now.isoformat(),
        "speed": (run.clock_speed if sim else 1.0) or 0.0,
        "paused": sim and not run.clock_speed,
    }
