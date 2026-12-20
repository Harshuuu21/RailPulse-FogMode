"""Learn how long each section and halt really takes, from journeys the crew already reported.

Pure functions, like cascade.py: no database, no clock.

Why: the timetable says Chandrapur -> Ballarshah takes 33 minutes and crews know it takes
about 13. That knowledge usually lives in people's heads. Every "Arrived" and "Departed" tap
records a real section time, so the app can learn it instead.

Only journeys that were running LATE count. A train on time has no reason to hurry, so its
section time says nothing about how much a late train can win back. The typical figure is the
median of the most recent late runs (robust to one odd night), and never below the fastest
possible run. With fewer than MIN_SAMPLES runs there is no typical figure yet, and the engine
falls back to the fastest figure (best case).
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from statistics import median

from .cascade import StopFacts, StopPlan

MIN_SAMPLES = 3        # fewer than this: not enough history to trust
KEEP = 30              # use only the most recent observations per section / halt
LATE_FROM_MIN = 5      # a train this late (or more) is trying to win time back


@dataclass(frozen=True)
class Learned:
    typical_min: int | None     # None until there are MIN_SAMPLES observations
    samples: int


@dataclass(frozen=True)
class StopLearned:
    run: Learned                 # section from the previous station
    halt: Learned                # halt at this station


def _minutes(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 60


def _typical(values: list[float], floor: int) -> Learned:
    if len(values) < MIN_SAMPLES:
        return Learned(None, len(values))
    return Learned(max(floor, round(median(values))), len(values))


def learn(journeys: list[tuple[list[StopPlan], dict[int, StopFacts]]]) -> dict[int, StopLearned]:
    """`journeys`: past runs of the same train, newest first, each as (its plan, its facts).

    Returns, for every station, the learned section time from the previous station and halt here.
    """
    if not journeys:
        return {}
    template = sorted(journeys[0][0], key=lambda s: s.seq)
    runs: dict[int, list[float]] = {s.seq: [] for s in template}
    halts: dict[int, list[float]] = {s.seq: [] for s in template}

    for plan, facts in journeys:
        plan = sorted(plan, key=lambda s: s.seq)
        for prev, stop in zip([None, *plan], plan):
            f = facts.get(stop.seq) or StopFacts()
            # section prev -> stop, if the train left prev late and both times were recorded
            if prev is not None and f.actual_arr is not None and len(runs[stop.seq]) < KEEP:
                left = (facts.get(prev.seq) or StopFacts()).actual_dep
                if left is not None and prev.sched_dep is not None and \
                        _minutes(prev.sched_dep, left) >= LATE_FROM_MIN and left < f.actual_arr:
                    runs[stop.seq].append(_minutes(left, f.actual_arr))
            # halt at stop, if it arrived late and both times were recorded
            if f.actual_arr is not None and f.actual_dep is not None and stop.sched_arr is not None \
                    and _minutes(stop.sched_arr, f.actual_arr) >= LATE_FROM_MIN \
                    and len(halts[stop.seq]) < KEEP and f.actual_arr <= f.actual_dep:
                halts[stop.seq].append(_minutes(f.actual_arr, f.actual_dep))

    return {s.seq: StopLearned(_typical(runs[s.seq], s.min_run_min), _typical(halts[s.seq], s.min_halt_min))
            for s in template}


def with_learned(plan: list[StopPlan], learned: dict[int, StopLearned]) -> list[StopPlan]:
    """The plan with typical figures filled in wherever there is enough history."""
    out = []
    for s in plan:
        k = learned.get(s.seq)
        out.append(s if k is None else replace(s, typical_run_min=k.run.typical_min,
                                               typical_halt_min=k.halt.typical_min))
    return out
