"""
RailPulse cascade engine.

Pure functions only: no database, no web framework, no clock of its own.
Give it the timetable of one train run, everything that is known so far
(actual times and operator estimates) and "now"; it returns the expected
arrival and departure at every station.

The rule, in one sentence:
    a late train can win back time only where the timetable has slack
    (a section scheduled slower than the train really needs, or a halt
    longer than it really needs), and it never leaves a passenger station
    before its scheduled departure.

Two figures per section and per halt:
    fastest  - what is physically possible. Sets the floor for crew estimates and
               gives the BEST CASE (every spare minute won back).
    typical  - what late trains really took on past journeys (learned, see learn.py).
               Gives the LIKELY time, which is the one shown and stored.
    With no history, typical = fastest, so likely and best case are the same.

Which value wins at a station:
    ACTUAL (it happened)  >  OPERATOR (crew estimate)  >  SYSTEM (calculated)  >  TIMETABLE

Because trains never block each other (assumption: infinite tracks), a change
can only affect stations *after* it, so one forward pass from origin to
terminus settles the whole journey.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import Enum

ZERO = timedelta(0)


class Source(str, Enum):
    TIMETABLE = "TIMETABLE"   # nothing has changed it yet
    SYSTEM = "SYSTEM"         # calculated by this engine from newer information
    OPERATOR = "OPERATOR"     # an estimate typed by the train operator
    ACTUAL = "ACTUAL"         # really happened, recorded by the operator


@dataclass(frozen=True)
class StopPlan:
    """One station on the route, as the timetable describes it."""
    seq: int
    station_code: str
    sched_arr: datetime | None          # None at the origin
    sched_dep: datetime | None          # None at the terminus
    min_run_min: int = 0                # fastest possible run from the previous station
    min_halt_min: int = 0               # shortest possible halt at this station
    is_commercial: bool = True          # passengers board here -> never leave early
    typical_run_min: int | None = None  # learned from past journeys (None = no history yet)
    typical_halt_min: int | None = None

    @property
    def recovery_run_min(self) -> int:
        """The run time a late train is expected to manage: typical if known, never below fastest."""
        return max(self.min_run_min, self.typical_run_min if self.typical_run_min is not None else 0)

    @property
    def recovery_halt_min(self) -> int:
        return max(self.min_halt_min, self.typical_halt_min if self.typical_halt_min is not None else 0)


@dataclass
class StopFacts:
    """What is known about one station of one run (latest value of each kind)."""
    actual_arr: datetime | None = None
    actual_dep: datetime | None = None
    override_arr: datetime | None = None
    override_dep: datetime | None = None


@dataclass(frozen=True)
class TimePoint:
    value: datetime | None
    source: Source | None
    needs_review: bool = False              # the operator's estimate is no longer possible
    override_value: datetime | None = None  # the estimate that needs review
    clock_adjusted: bool = False            # pushed to "now": it should have happened but hasn't
    faster_than_model: bool = False         # actual run beat our fastest known time (learning signal)


@dataclass(frozen=True)
class StopPrediction:
    seq: int
    station_code: str
    sched_arr: datetime | None
    sched_dep: datetime | None
    arr: TimePoint
    dep: TimePoint

    @property
    def arr_delay_min(self) -> int | None:
        return _delay(self.arr.value, self.sched_arr)

    @property
    def dep_delay_min(self) -> int | None:
        return _delay(self.dep.value, self.sched_dep)


# ───────────────────────────── helpers ─────────────────────────────

def _mins(n: int) -> timedelta:
    return timedelta(minutes=n)


def _delay(value: datetime | None, sched: datetime | None) -> int | None:
    if value is None or sched is None:
        return None
    return round((value - sched).total_seconds() / 60)


def _not_before(t: datetime, now: datetime | None) -> tuple[datetime, bool]:
    """Something that has not happened yet cannot be in the past."""
    if now is not None and t < now:
        return now, True
    return t, False


def arrival_from(prev_dep: datetime, prev_sched_dep: datetime, stop: StopPlan) -> datetime:
    """Expected arrival, given when the train left (or will leave) the previous station."""
    late = prev_dep - prev_sched_dep
    slack = (stop.sched_arr - prev_sched_dep) - _mins(stop.recovery_run_min)
    slack = max(slack, ZERO)
    if late > ZERO:
        return stop.sched_arr + max(ZERO, late - slack)   # win back up to the slack
    return stop.sched_arr + late                          # early (or on time) stays as it is


def departure_from(arr: datetime, stop: StopPlan) -> datetime:
    """Expected departure, given the arrival at this station."""
    late = arr - stop.sched_arr
    halt_slack = max((stop.sched_dep - stop.sched_arr) - _mins(stop.recovery_halt_min), ZERO)
    if late > ZERO:
        return stop.sched_dep + max(ZERO, late - halt_slack)  # shorten the halt
    if stop.is_commercial:
        return stop.sched_dep                                  # wait for passengers
    return stop.sched_dep + late                               # technical stop: may go early


def earliest_arrival(prev_dep: datetime, stop: StopPlan) -> datetime:
    return prev_dep + _mins(stop.min_run_min)


def earliest_departure(arr: datetime | None, stop: StopPlan) -> datetime:
    if arr is None:                      # origin: never before the timetable
        return stop.sched_dep
    t = arr + _mins(stop.min_halt_min)
    if stop.is_commercial:
        t = max(t, stop.sched_dep)
    return t


def _resolve(computed: datetime, earliest: datetime, override: datetime | None,
             now: datetime | None, informed: bool, sched: datetime | None) -> tuple[TimePoint, bool]:
    """Pick the value for one not-yet-happened event. Returns (point, informed)."""
    value, clocked = _not_before(computed, now)
    if override is not None:
        floor = earliest if now is None else max(earliest, now)
        if override >= floor:
            return TimePoint(override, Source.OPERATOR), True
        # the operator's estimate has become impossible -> keep it visible, flag it
        return TimePoint(value, Source.SYSTEM, needs_review=True,
                         override_value=override, clock_adjusted=clocked), True
    if clocked:
        return TimePoint(value, Source.SYSTEM, clock_adjusted=True), True
    source = Source.SYSTEM if (informed or value != sched) else Source.TIMETABLE
    return TimePoint(value, source), informed


# ───────────────────────────── the engine ─────────────────────────────

def recompute(plan: list[StopPlan], facts: dict[int, StopFacts],
              now: datetime | None = None) -> list[StopPrediction]:
    """One forward pass from origin to terminus. Returns a prediction per station."""
    plan = sorted(plan, key=lambda s: s.seq)
    out: list[StopPrediction] = []
    prev_dep: datetime | None = None
    prev_sched_dep: datetime | None = None
    prev_dep_actual = False
    informed = False   # has anything beyond the timetable shaped the times so far?

    # The train has certainly passed every station before the last one with an actual time,
    # so a missing record there is "not reported", not "hasn't happened": no clock push.
    last_actual = -1
    for i, stop in enumerate(plan):
        f = facts.get(stop.seq)
        if f and (f.actual_arr is not None or f.actual_dep is not None):
            last_actual = i

    for i, stop in enumerate(plan):
        f = facts.get(stop.seq) or StopFacts()
        now_here = None if i < last_actual else now

        # ── arrival ──
        if i == 0:
            arr = TimePoint(None, None)
        elif f.actual_arr is not None:
            fast = prev_dep_actual and f.actual_arr < earliest_arrival(prev_dep, stop)
            arr = TimePoint(f.actual_arr, Source.ACTUAL, faster_than_model=fast)
            informed = True
        else:
            computed = arrival_from(prev_dep, prev_sched_dep, stop)
            arr, informed = _resolve(computed, earliest_arrival(prev_dep, stop),
                                     f.override_arr, now_here, informed, stop.sched_arr)

        # ── departure ──
        if stop.sched_dep is None:
            dep = TimePoint(None, None)
        elif f.actual_dep is not None:
            dep = TimePoint(f.actual_dep, Source.ACTUAL)
            informed = True
        else:
            computed = stop.sched_dep if i == 0 else departure_from(arr.value, stop)
            dep, informed = _resolve(computed, earliest_departure(arr.value, stop),
                                     f.override_dep, now_here, informed, stop.sched_dep)

        out.append(StopPrediction(stop.seq, stop.station_code, stop.sched_arr, stop.sched_dep, arr, dep))
        prev_dep = dep.value
        prev_sched_dep = stop.sched_dep
        prev_dep_actual = dep.source == Source.ACTUAL

    return out


def fastest_only(plan: list[StopPlan]) -> list[StopPlan]:
    """The same timetable without learned figures: every spare minute is won back."""
    return [replace(s, typical_run_min=None, typical_halt_min=None) for s in plan]


def best_case(plan: list[StopPlan], facts: dict[int, StopFacts],
              now: datetime | None = None) -> list[StopPrediction]:
    """Best case: the train wins back every spare minute (fastest run, shortest halt everywhere)."""
    return recompute(fastest_only(plan), facts, now)


def earliest_possible(plan: list[StopPlan], facts: dict[int, StopFacts], now: datetime | None,
                      seq: int, kind: str) -> datetime:
    """The earliest time an operator may estimate for arrival ('arr') or departure ('dep') at `seq`.

    Used to validate an override before it is saved.
    """
    plan = sorted(plan, key=lambda s: s.seq)
    preds = {p.seq: p for p in recompute(plan, facts, now)}
    idx = next(i for i, s in enumerate(plan) if s.seq == seq)
    stop = plan[idx]
    if kind == "arr":
        if idx == 0:
            raise ValueError("The origin has no arrival.")
        t = earliest_arrival(preds[plan[idx - 1].seq].dep.value, stop)
    else:
        if stop.sched_dep is None:
            raise ValueError("The terminus has no departure.")
        t = earliest_departure(preds[seq].arr.value, stop)
    if now is not None:
        t = max(t, now)
    return t


@dataclass(frozen=True)
class Change:
    seq: int
    station_code: str
    kind: str                 # "arr" | "dep"
    before: datetime | None
    after: datetime | None
    source: Source | None


def diff(before: list[StopPrediction], after: list[StopPrediction]) -> list[Change]:
    """Which expected times moved (used for the impact preview and for the history)."""
    old = {p.seq: p for p in before}
    changes: list[Change] = []
    for p in after:
        o = old.get(p.seq)
        for kind in ("arr", "dep"):
            new_tp: TimePoint = getattr(p, kind)
            old_tp: TimePoint | None = getattr(o, kind) if o else None
            if new_tp.value is None:
                continue
            if old_tp is None or old_tp.value != new_tp.value or old_tp.source != new_tp.source:
                changes.append(Change(p.seq, p.station_code, kind,
                                      old_tp.value if old_tp else None, new_tp.value, new_tp.source))
    return changes
