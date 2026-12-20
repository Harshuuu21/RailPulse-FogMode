"""Autopilot (demo): a simulated crew that reports a whole journey by itself.

Pure: no database, no clock. Given the timetable (with learned figures) and a story (late start,
incidents, crew estimates, a correction...), it plays the journey forward with the real engine and
returns the reports a crew would send, each with the journey time it is posted at. The server posts
each report through the normal validated path (services.apply_event) once the journey clock reaches
it, so the autopilot can never do anything a real crew couldn't.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .engine import StopFacts, StopPlan, recompute
from .models import ACTUAL, CONFIRM, OVERRIDE

MIN = timedelta(minutes=1)


@dataclass
class Story:
    start_late: int = 0                       # minutes late leaving the origin
    start_reason: str | None = None           # posted as a crew estimate 20 min before departure
    # an unexpected delay on the run INTO a station: {seq: (extra minutes, reason)}
    incidents: dict[int, tuple[int, str]] = field(default_factory=dict)
    # incidents the crew sees coming: posted as an estimate right after leaving `warn_from`
    warned: dict[int, int] = field(default_factory=dict)          # {incident seq: warn_from seq}
    # extra crew estimates not tied to an incident: (after leaving seq, for seq, kind, minutes vs forecast, reason)
    estimates: list[tuple[int, int, str, int, str]] = field(default_factory=list)
    # "Looks right" after leaving seq for (seq, kind): accepts the calculated time
    confirms: list[tuple[int, int, str]] = field(default_factory=list)
    # arrivals first typed wrong (minutes too early) and then corrected with a reason
    typos: dict[int, int] = field(default_factory=dict)
    seed: str = "autopilot"


def _report(t: datetime, etype: str, kind: str, seq: int, value: datetime | None, reason: str | None = None) -> dict:
    return {"t": t.isoformat(), "type": etype, "kind": kind, "seq": seq,
            "value": value.isoformat() if value else None, "reason": reason}


def build_script(plan: list[StopPlan], story: Story) -> list[dict]:
    """All crew reports for the journey, in the order they are posted."""
    plan = sorted(plan, key=lambda s: s.seq)
    rng = random.Random(story.seed)
    facts: dict[int, StopFacts] = {}
    out: list[dict] = []

    def fact(seq: int) -> StopFacts:
        return facts.setdefault(seq, StopFacts())

    def forecast(seq: int, kind: str) -> datetime:
        p = next(p for p in recompute(plan, facts, None) if p.seq == seq)
        return getattr(p, kind).value

    def after_departure(seq: int, t: datetime) -> None:
        """What the crew posts right after leaving `seq`: warnings, estimates, confirmations."""
        k = 3
        for inc_seq, warn_from in story.warned.items():
            if warn_from == seq and inc_seq in story.incidents:
                extra, reason = story.incidents[inc_seq]
                value = forecast(inc_seq, "arr") + extra * MIN
                out.append(_report(t + k * MIN, OVERRIDE, "arr", inc_seq, value, reason))
                fact(inc_seq).override_arr = value
                k += 1
        for after, est_seq, kind, minutes, reason in story.estimates:
            if after == seq:
                value = forecast(est_seq, kind) + minutes * MIN
                out.append(_report(t + k * MIN, OVERRIDE, kind, est_seq, value, reason))
                setattr(fact(est_seq), f"override_{kind}", value)
                k += 1
        for after, c_seq, kind in story.confirms:
            if after == seq:
                out.append(_report(t + k * MIN, CONFIRM, kind, c_seq, None))
                setattr(fact(c_seq), f"override_{kind}", None)
                k += 1

    first = plan[0]
    dep = first.sched_dep + story.start_late * MIN
    if story.start_late and story.start_reason:
        out.append(_report(first.sched_dep - 20 * MIN, OVERRIDE, "dep", first.seq, dep, story.start_reason))
    dep = dep + timedelta(seconds=rng.randint(5, 40))
    out.append(_report(dep + timedelta(seconds=20), ACTUAL, "dep", first.seq, dep))
    fact(first.seq).actual_dep = dep
    after_departure(first.seq, dep)

    for prev, stop in zip(plan, plan[1:]):
        prev_dep = fact(prev.seq).actual_dep
        arr = forecast(stop.seq, "arr")
        if stop.seq in story.incidents and stop.seq not in story.warned:
            arr += story.incidents[stop.seq][0] * MIN
        arr += timedelta(minutes=rng.choice([-1, 0, 0, 1, 2]), seconds=rng.randint(0, 50))
        arr = max(arr, prev_dep + max(stop.min_run_min - 1, 1) * MIN)
        if stop.seq in story.typos:
            wrong = arr - story.typos[stop.seq] * MIN
            out.append(_report(arr + 20 * timedelta(seconds=1), ACTUAL, "arr", stop.seq, wrong))
            out.append(_report(arr + 2 * MIN, ACTUAL, "arr", stop.seq, arr,
                               "Typed the wrong time, correcting it"))
        else:
            out.append(_report(arr + timedelta(seconds=20), ACTUAL, "arr", stop.seq, arr))
        f = fact(stop.seq)
        f.actual_arr, f.override_arr = arr, None
        if stop.sched_dep is None:
            break
        dep = forecast(stop.seq, "dep") + timedelta(minutes=rng.choice([0, 0, 1]), seconds=rng.randint(0, 40))
        dep = max(dep, arr + max(stop.min_halt_min, 1) * MIN)
        if stop.is_commercial:
            dep = max(dep, stop.sched_dep)
        if stop.seq in story.typos:
            dep = max(dep, arr + 3 * MIN)            # the correction is posted before leaving
        out.append(_report(dep + timedelta(seconds=20), ACTUAL, "dep", stop.seq, dep))
        f.actual_dep, f.override_dep = dep, None
        after_departure(stop.seq, dep)

    out.sort(key=lambda r: r["t"])
    return out
