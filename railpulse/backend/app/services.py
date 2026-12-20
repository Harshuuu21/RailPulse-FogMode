"""Business logic: turn database rows into engine input, validate operator actions,
record them (append-only), and write the resulting ETA revisions."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .config import settings
from .db import aware, utcnow
from .clock import clock_view, journey_now, set_clock
from .engine import (Source, StopFacts, StopLearned, StopPlan, StopPrediction, best_case, diff, earliest_possible,
                     explain, learn, recompute, with_learned)
from .models import ACTUAL, CONFIRM, LIVE, OVERRIDE, SIM, EtaRevision, RouteStop, RunEvent, TrainRun, User

IST = ZoneInfo("Asia/Kolkata")


# ───────────────────────────── loading ─────────────────────────────

def hhmm(dt: datetime | None) -> str:
    return aware(dt).astimezone(IST).strftime("%H:%M") if dt else "--:--"


def get_run(db: Session, run_id: int, lock: bool = False) -> TrainRun:
    q = select(TrainRun).where(TrainRun.id == run_id).options(selectinload(TrainRun.train))
    if lock:
        q = q.with_for_update()
    run = db.execute(q).scalar_one_or_none()
    if run is None:
        raise HTTPException(404, "Train run not found.")
    return run


def route_stops(db: Session, train_number: str) -> list[RouteStop]:
    q = (select(RouteStop).where(RouteStop.train_number == train_number)
         .options(selectinload(RouteStop.station)).order_by(RouteStop.seq))
    return list(db.execute(q).scalars())


def plan_for(run: TrainRun, stops: list[RouteStop]) -> list[StopPlan]:
    start = aware(run.scheduled_start)

    def at(offset: int | None) -> datetime | None:
        return None if offset is None else start + timedelta(minutes=offset)

    return [StopPlan(s.seq, s.station_code, at(s.arr_offset_min), at(s.dep_offset_min),
                     s.min_run_min, s.min_halt_min, s.is_commercial) for s in stops]


def run_events(db: Session, run_id: int) -> list[RunEvent]:
    q = (select(RunEvent).where(RunEvent.run_id == run_id)
         .options(selectinload(RunEvent.author)).order_by(RunEvent.id))
    return list(db.execute(q).scalars())


HISTORY_ROWS = 3000   # newest ACTUAL records read per train for learning (keeps the query bounded)


def history_filter():
    """Journeys the engine learns from: the stored history, and real journeys reported on the live clock.
    Demo and test-lab journeys (simulated clocks, deliberately odd cases) never teach the model."""
    return or_(TrainRun.scenario == "history",
               (TrainRun.clock_mode == LIVE) & TrainRun.sandbox_code.is_(None) & TrainRun.scenario.is_(None))


def past_journeys(db: Session, train_number: str, stops: list[RouteStop], before: datetime | None = None,
                  exclude: int | None = None) -> list[tuple[list[StopPlan], dict[int, StopFacts]]]:
    """Earlier journeys of a train as (plan, facts), newest first."""
    q = (select(RunEvent.run_id, RunEvent.stop_seq, RunEvent.kind, RunEvent.event_type, RunEvent.value_time)
         .join(TrainRun, TrainRun.id == RunEvent.run_id)
         .where(TrainRun.train_number == train_number, history_filter(), RunEvent.event_type == ACTUAL))
    if before is not None:
        q = q.where(TrainRun.scheduled_start < before)
    if exclude is not None:
        q = q.where(TrainRun.id != exclude)
    rows = db.execute(q.order_by(RunEvent.id.desc()).limit(HISTORY_ROWS)).all()
    if not rows:
        return []
    by_run: dict[int, list[dict]] = {}
    for r in reversed(rows):                                  # oldest first, so corrections win
        by_run.setdefault(r.run_id, []).append(dict(r._mapping))
    past = db.execute(select(TrainRun).where(TrainRun.id.in_(by_run))
                      .order_by(TrainRun.scheduled_start.desc())).scalars()
    return [(plan_for(p, stops), facts_from(by_run[p.id])) for p in past]


def learned_for(db: Session, run: TrainRun, stops: list[RouteStop]) -> dict[int, StopLearned]:
    """Typical section and halt times for this train, learned from its earlier journeys' actual times."""
    return learn(past_journeys(db, run.train_number, stops, before=run.scheduled_start, exclude=run.id))


def facts_from(events: list[RunEvent | dict]) -> dict[int, StopFacts]:
    """Latest value of each kind wins: a correction is simply a newer ACTUAL row.
    CONFIRM means "the system's time is right", so it withdraws any earlier crew estimate."""
    facts: dict[int, StopFacts] = {}
    for e in events:
        get = e.get if isinstance(e, dict) else lambda k, _e=e: getattr(_e, k)
        f = facts.setdefault(get("stop_seq"), StopFacts())
        kind, etype, value = get("kind"), get("event_type"), aware(get("value_time"))
        if etype == ACTUAL:
            setattr(f, f"actual_{kind}", value)
        elif etype == OVERRIDE:
            setattr(f, f"override_{kind}", value)
        elif etype == CONFIRM:
            setattr(f, f"override_{kind}", None)
    return facts


def latest_revisions(db: Session, run_id: int) -> dict[tuple[int, str], EtaRevision]:
    rows = db.execute(select(EtaRevision).where(EtaRevision.run_id == run_id).order_by(EtaRevision.id)).scalars()
    latest: dict[tuple[int, str], EtaRevision] = {}
    for r in rows:
        latest[(r.stop_seq, r.kind)] = r
    return latest


def write_revisions(db: Session, run_id: int, preds: list[StopPrediction],
                    cause_event_id: int | None, created_at: datetime | None = None) -> int:
    """Append a revision for every expected time that changed. Returns how many were written."""
    latest = latest_revisions(db, run_id)
    written = 0
    for p in preds:
        for kind in ("arr", "dep"):
            tp = getattr(p, kind)
            if tp.value is None:
                continue
            prev = latest.get((p.seq, kind))
            if (prev is None or aware(prev.eta) != tp.value or prev.source != tp.source.value
                    or prev.needs_review != tp.needs_review):
                db.add(EtaRevision(run_id=run_id, stop_seq=p.seq, kind=kind, eta=tp.value,
                                   source=tp.source.value, needs_review=tp.needs_review,
                                   caused_by_event_id=cause_event_id, created_at=created_at or utcnow()))
                written += 1
    return written


# ───────────────────────────── validation ─────────────────────────────

def _fail(message: str, **extra) -> None:
    raise HTTPException(422, {"message": message, **extra})


def _minute(t: datetime) -> datetime:
    return t.replace(second=0, microsecond=0)


def validate_event(plan: list[StopPlan], names: dict[int, str], facts: dict[int, StopFacts],
                   preds: dict[int, StopPrediction], now: datetime, etype: str, kind: str,
                   seq: int, value: datetime | None, reason: str | None) -> datetime:
    """Checks one operator action. Returns the time to store (or raises 422 with a plain message)."""
    idx = next((i for i, s in enumerate(plan) if s.seq == seq), None)
    if idx is None:
        _fail("This station is not on this train's route.")
    if kind not in ("arr", "dep"):
        _fail("Kind must be 'arr' or 'dep'.")
    if kind == "arr" and idx == 0:
        _fail("The first station has no arrival.")
    if kind == "dep" and idx == len(plan) - 1:
        _fail("The last station has no departure.")
    if etype not in (ACTUAL, OVERRIDE, CONFIRM):
        _fail("Unknown action.")

    here = facts.get(seq) or StopFacts()
    already = getattr(here, f"actual_{kind}")
    word = "arrival at" if kind == "arr" else "departure from"
    name = names[seq]

    if etype == ACTUAL:
        v = value or now
        if v > now + timedelta(minutes=settings.clock_tolerance_min):
            _fail("An actual time can't be in the future.")
        if already is not None and not (reason or "").strip():
            _fail(f"The {word} {name} is already recorded at {hhmm(already)}. "
                  "Changing a recorded time needs a reason.")
        lower, lower_msg = None, ""
        if kind == "arr":
            prev = plan[idx - 1]
            lower = (facts.get(prev.seq) or StopFacts()).actual_dep
            if lower is None:
                _fail(f"Record the departure from {names[prev.seq]} first.")
            lower_msg = f"Arrival can't be before the departure from {names[prev.seq]} ({hhmm(lower)})."
            nxt = here.actual_dep
        else:
            if idx > 0:
                lower = here.actual_arr
                if lower is None:
                    _fail(f"Record the arrival at {name} first.")
                lower_msg = f"Departure can't be before the arrival ({hhmm(lower)})."
            nxt = (facts.get(plan[idx + 1].seq) or StopFacts()).actual_arr
        # Taps are stored to the second but typed times are whole minutes: a typed time in the
        # same minute as a neighbouring record is accepted and kept in order (snapped to it).
        if lower is not None and v < lower:
            if v < _minute(lower):
                _fail(lower_msg)
            v = lower
        if nxt is not None and v > nxt:
            if _minute(v) > _minute(nxt):
                _fail(f"That is after the next recorded time ({hhmm(nxt)}).")
            v = nxt
        return v

    if already is not None:
        _fail(f"The {word} {name} already happened at {hhmm(already)}. Use Correct to fix a recorded time.")

    if etype == CONFIRM:
        return getattr(preds[seq], kind).value

    # OVERRIDE
    if value is None:
        _fail("Choose a time.")
    if not (reason or "").strip():
        _fail("Please choose a reason. It helps passengers and future predictions.")
    earliest = earliest_possible(plan, facts, now, seq, kind)
    if value < earliest - timedelta(seconds=59):
        _fail(f"Too early. Based on the fastest known running time, the earliest possible "
              f"{word} {name} is {hhmm(earliest)}.", earliest=earliest.isoformat())
    # Same minute as the earliest possible time: store the exact earliest, otherwise the
    # engine would immediately flag the estimate as impossible (needs review).
    return max(value, earliest)


# ───────────────────────────── recording ─────────────────────────────

def run_now(run: TrainRun, real_now: datetime | None = None) -> datetime:
    """The journey's "now": the real clock, or the journey's simulated clock in the demo."""
    return journey_now(run, aware(real_now) or utcnow())


def compute(db: Session, run: TrainRun, now: datetime | None = None, extra: dict | None = None,
            learned: dict[int, StopLearned] | None = None):
    """Expected times for one run. The plan carries the typical figures learned from earlier
    journeys, so `preds` is the LIKELY forecast (see engine/learn.py)."""
    now = aware(now) or run_now(run)
    stops = route_stops(db, run.train_number)
    learned = learned_for(db, run, stops) if learned is None else learned
    plan = with_learned(plan_for(run, stops), learned)
    events = run_events(db, run.id)
    facts = facts_from(events + ([extra] if extra else []))
    # An archived run is frozen: its unreported times no longer slide with the clock.
    preds = recompute(plan, facts, None if run.status == "ARCHIVED" else now)
    return stops, plan, events, facts, preds, learned


def apply_event(db: Session, run: TrainRun, user: User, etype: str, kind: str, seq: int,
                value: datetime | None, reason: str | None, client_event_id: str | None = None,
                now: datetime | None = None, preview: bool = False,
                learned: dict[int, StopLearned] | None = None) -> dict:
    """Validate, then either preview the impact or record the event and its ETA revisions.

    `now` is the journey's time (default: its clock). On a simulated clock, an actual time later than
    the journey's now means "it happened then": the journey clock moves forward to it (demo only;
    on the live clock a future actual is refused)."""
    real_now = utcnow()
    now = (aware(now) or run_now(run, real_now)).astimezone(timezone.utc)
    value = aware(value).astimezone(timezone.utc) if value else None
    moved_clock = False
    seen_at = now            # what the crew saw before this tap: the impact is measured from that view
    if run.clock_mode == SIM and etype == ACTUAL and value is not None and value > now:
        now = value
        moved_clock = True

    if run.status == "ARCHIVED":
        raise HTTPException(409, "This journey was archived when the demo restarted. "
                                 "Go back to My train and open today's journey.")

    if client_event_id and not preview:
        dup = db.execute(select(RunEvent).where(RunEvent.client_event_id == client_event_id)).scalar_one_or_none()
        if dup is not None:
            return {"duplicate": True, "event_id": dup.id, "changes": []}

    stops, plan, events, facts, before, _learned = compute(db, run, seen_at, learned=learned)
    names = {s.seq: s.station.name for s in stops}
    stored = validate_event(plan, names, facts, {p.seq: p for p in before}, now,
                            etype, kind, seq, value, reason)

    previous = next((e for e in reversed(events) if e.event_type == ACTUAL and e.kind == kind
                     and e.stop_seq == seq), None) if etype == ACTUAL else None
    new = {"stop_seq": seq, "kind": kind, "event_type": etype, "value_time": stored}
    after = recompute(plan, facts_from(events + [new]), now)
    changes = [c for c in diff(before, after) if c.before != c.after]

    result = {
        "changes": [{
            "seq": c.seq, "station": names[c.seq], "kind": c.kind,
            "before": c.before.isoformat() if c.before else None,
            "after": c.after.isoformat() if c.after else None,
            "source": c.source.value if c.source else None,
        } for c in changes],
    }
    if preview:
        return {"preview": True, **result}
    if moved_clock:
        set_clock(run, real_now, to=now)

    event = RunEvent(run_id=run.id, stop_seq=seq, event_type=etype, kind=kind, value_time=stored,
                     reason=(reason or "").strip() or None, client_event_id=client_event_id,
                     supersedes_event_id=previous.id if previous else None,
                     created_by=user.id, created_at=now)
    db.add(event)
    db.flush()
    write_revisions(db, run.id, after, event.id, created_at=now)

    last = plan[-1].seq
    final_arr = facts_from(events + [new]).get(last)
    if final_arr and final_arr.actual_arr:
        run.status = "COMPLETED"
    elif etype == ACTUAL:
        run.status = "RUNNING"
    db.commit()
    return {"event_id": event.id, **result}


# ───────────────────────────── read models ─────────────────────────────

def _tp(tp, sched: datetime | None, best=None) -> dict:
    # Best case: only shown where it is earlier than the likely time (nothing to add otherwise).
    # Compared in whole minutes, as shown: a best case only seconds earlier is not a different time.
    show_best = (best is not None and best.value is not None and tp.value is not None and sched is not None
                 and tp.source not in (Source.ACTUAL, Source.OPERATOR)
                 and round((best.value - sched).total_seconds() / 60) < round((tp.value - sched).total_seconds() / 60))
    return {
        "best": best.value.isoformat() if show_best else None,
        "best_delay_min": round((best.value - sched).total_seconds() / 60) if (show_best and sched) else None,
        "value": tp.value.isoformat() if tp.value else None,
        "source": tp.source.value if tp.source else None,
        "delay_min": round((tp.value - sched).total_seconds() / 60) if (tp.value and sched) else None,
        "needs_review": tp.needs_review,
        "override_value": tp.override_value.isoformat() if tp.override_value else None,
        "clock_adjusted": tp.clock_adjusted,
        "faster_than_model": tp.faster_than_model,
    }


def autopilot_view(run: TrainRun) -> dict | None:
    if not run.autopilot:
        return None
    script = json.loads(run.autopilot)
    nxt = script[run.autopilot_next] if run.autopilot_next < len(script) else None
    return {"total": len(script), "posted": min(run.autopilot_next, len(script)),
            "next_at": nxt["t"] if nxt else None, "done": nxt is None}


def run_view(db: Session, run: TrainRun, now: datetime | None = None, real_now: datetime | None = None) -> dict:
    real_now = aware(real_now) or utcnow()
    now = aware(now) or run_now(run, real_now)
    stops, plan, events, facts, preds, learned = compute(db, run, now)
    why = explain(plan, preds, {s.seq: s.station.name for s in stops})
    best = {p.seq: p for p in best_case(plan, facts, None if run.status == "ARCHIVED" else now)}
    names = {s.seq: s.station.name for s in stops}
    codes = {s.seq: s.station_code for s in stops}
    # Spare time in the timetable (what a late train can win back): per section from the previous
    # station, and per halt. Shown on the route so passengers can see where delays can shrink.
    by_seq = {s.seq: s for s in stops}
    prev_of = {b.seq: a for a, b in zip(stops, stops[1:])}

    def run_slack(seq: int) -> int | None:
        s, prev = by_seq[seq], prev_of.get(seq)
        if prev is None or s.arr_offset_min is None or prev.dep_offset_min is None:
            return None
        return max(0, (s.arr_offset_min - prev.dep_offset_min) - s.min_run_min)

    def halt_slack(seq: int) -> int | None:
        s = by_seq[seq]
        if s.arr_offset_min is None or s.dep_offset_min is None:
            return None
        return max(0, (s.dep_offset_min - s.arr_offset_min) - s.min_halt_min)

    def section(seq: int) -> dict | None:
        """What we know about the section from the previous station: timetable, fastest, typical."""
        s, prev = by_seq[seq], prev_of.get(seq)
        if prev is None or s.arr_offset_min is None or prev.dep_offset_min is None:
            return None
        k = learned.get(seq)
        typical = k.run.typical_min if k else None
        sched_run = s.arr_offset_min - prev.dep_offset_min
        return {"scheduled_min": sched_run, "fastest_min": s.min_run_min, "typical_min": typical,
                "samples": k.run.samples if k else 0,
                "likely_slack_min": max(0, sched_run - typical) if typical is not None else None}

    def halt(seq: int) -> dict | None:
        s = by_seq[seq]
        if s.arr_offset_min is None or s.dep_offset_min is None:
            return None
        k = learned.get(seq)
        typical = k.halt.typical_min if k else None
        sched_halt = s.dep_offset_min - s.arr_offset_min
        return {"scheduled_min": sched_halt, "shortest_min": s.min_halt_min, "typical_min": typical,
                "samples": k.halt.samples if k else 0,
                "likely_slack_min": max(0, sched_halt - typical) if typical is not None else None}
    order = [s.seq for s in stops]

    def passed(seq: int) -> bool:
        f = facts.get(seq) or StopFacts()
        return f.actual_dep is not None or (seq == order[-1] and f.actual_arr is not None)

    last_idx = max((i for i, s in enumerate(order)
                    if (facts.get(s) or StopFacts()).actual_arr or (facts.get(s) or StopFacts()).actual_dep),
                   default=-1)
    p_by = {p.seq: p for p in preds}
    # delay_at: which station the headline delay refers to (the next thing that will happen)
    if last_idx == -1:
        position = f"Not started · departs {names[order[0]]} {hhmm(p_by[order[0]].dep.value)}"
        delay, delay_at = p_by[order[0]].dep_delay_min, names[order[0]]
        state = "NOT_STARTED"
    elif passed(order[-1]):
        position, state = f"Arrived at {names[order[-1]]}", "COMPLETED"
        delay, delay_at = p_by[order[-1]].arr_delay_min, names[order[-1]]
    else:
        s = order[last_idx]
        f = facts[s]
        if f.actual_dep is not None:
            nxt = order[last_idx + 1]
            position, delay, delay_at = f"Between {names[s]} and {names[nxt]}", p_by[nxt].arr_delay_min, names[nxt]
        else:
            position, delay, delay_at = f"At {names[s]}", p_by[s].dep_delay_min, names[s]
        state = "RUNNING"

    # Next-station check: right after a departure, the operator is asked once whether the expected
    # arrival at the next station looks right (CONFIRM) or needs changing (OVERRIDE).
    next_check = None
    if state == "RUNNING" and run.status != "ARCHIVED" and facts[order[last_idx]].actual_dep is not None:
        s, nxt = order[last_idx], order[last_idx + 1]
        dep_event = next((e for e in reversed(events)
                          if e.event_type == ACTUAL and e.kind == "dep" and e.stop_seq == s), None)
        answered = any(e.event_type in (OVERRIDE, CONFIRM) and e.kind == "arr" and e.stop_seq == nxt
                       and (dep_event is None or e.id > dep_event.id) for e in events)
        p = p_by[nxt]
        # Only while that arrival is still ahead: once it's overdue (clock-adjusted), the right action
        # is the big 'Arrived' button, not confirming a time that has already passed.
        if not answered and p.arr.value is not None and not p.arr.clock_adjusted:
            next_check = {"seq": nxt, "name": names[nxt], "kind": "arr", "value": p.arr.value.isoformat(),
                          "source": p.arr.source.value if p.arr.source else None, "delay_min": p.arr_delay_min,
                          "after": names[s]}

    last_event = events[-1] if events else None
    return {
        "id": run.id,
        "train": {"number": run.train.number, "name": run.train.name},
        "run_date": run.run_date.isoformat(),
        "status": run.status,
        "state": state,
        "operator_id": run.operator_id,
        "operator_name": run.operator.name if run.operator else None,
        "from": names[order[0]], "to": names[order[-1]],
        "position": position,
        "delay_min": delay,
        "delay_at": delay_at,
        "needs_review_count": sum(p.arr.needs_review or p.dep.needs_review for p in preds),
        "next_check": next_check,
        "last_update": {
            "at": aware(last_event.created_at).isoformat(),
            "by": last_event.author.name,
        } if last_event else None,
        "now": now.isoformat(),
        "clock": clock_view(run, real_now) if now == run_now(run, real_now) else
        {**clock_view(run, real_now), "now": now.isoformat()},
        "sandbox": run.sandbox_code,
        "scenario": run.scenario,
        "autopilot": autopilot_view(run),
        "stops": [{
            "seq": p.seq,
            "code": codes[p.seq],
            "name": names[p.seq],
            "sched_arr": p.sched_arr.isoformat() if p.sched_arr else None,
            "sched_dep": p.sched_dep.isoformat() if p.sched_dep else None,
            "arr": _tp(p.arr, p.sched_arr, best[p.seq].arr),
            "dep": _tp(p.dep, p.sched_dep, best[p.seq].dep),
            "passed": passed(p.seq),
            "is_commercial": next(s.is_commercial for s in stops if s.seq == p.seq),
            "run_slack_min": run_slack(p.seq),
            "halt_slack_min": halt_slack(p.seq),
            "section": section(p.seq),
            "halt": halt(p.seq),
            "why": why.get(p.seq),
        } for p in preds],
    }


def run_summary(db: Session, run: TrainRun, now: datetime | None = None) -> dict:
    v = run_view(db, run, now)
    return {k: v[k] for k in ("id", "train", "run_date", "status", "state", "operator_id", "operator_name",
                              "from", "to", "position", "delay_min", "delay_at", "needs_review_count",
                              "last_update", "now", "clock", "scenario", "autopilot")} | {
        # Compact route for list cards: which stations are done and where the train is right now.
        "strip": [{"code": s["code"], "name": s["name"], "passed": s["passed"],
                   "here": s["arr"]["source"] == "ACTUAL" and not s["passed"]} for s in v["stops"]],
    }


def trail(db: Session, run: TrainRun) -> list[dict]:
    stops = {s.seq: s.station.name for s in route_stops(db, run.train_number)}
    revs = db.execute(select(EtaRevision).where(EtaRevision.run_id == run.id)
                      .where(EtaRevision.caused_by_event_id.is_not(None)).order_by(EtaRevision.id)).scalars()
    impact: dict[int, list[dict]] = {}
    for r in revs:
        impact.setdefault(r.caused_by_event_id, []).append(
            {"station": stops.get(r.stop_seq), "kind": r.kind, "eta": aware(r.eta).isoformat(), "source": r.source})
    out = []
    for e in reversed(run_events(db, run.id)):
        out.append({
            "id": e.id,
            "at": aware(e.created_at).isoformat(),
            "by": {"name": e.author.name, "role": e.author.role},
            "station": stops.get(e.stop_seq), "seq": e.stop_seq,
            "type": e.event_type, "kind": e.kind,
            "value": aware(e.value_time).isoformat() if e.value_time else None,
            "reason": e.reason,
            "is_correction": e.supersedes_event_id is not None,
            "impact": impact.get(e.id, []),
        })
    return out


def stop_history(db: Session, run: TrainRun, seq: int, kind: str, now: datetime | None = None) -> dict:
    now = aware(now) or run_now(run)
    stops, plan_list, _events, _facts, preds, _learned = compute(db, run, now)
    stop = next((s for s in stops if s.seq == seq), None)
    if stop is None:
        raise HTTPException(404, "Station not on this route.")
    names = {s.seq: s.station.name for s in stops}
    plan = {p.seq: p for p in plan_list}
    sched = plan[seq].sched_arr if kind == "arr" else plan[seq].sched_dep
    q = (select(EtaRevision).where(EtaRevision.run_id == run.id, EtaRevision.stop_seq == seq,
                                   EtaRevision.kind == kind)
         .options(selectinload(EtaRevision.cause).selectinload(RunEvent.author)).order_by(EtaRevision.id))
    rows = []
    for r in db.execute(q).scalars():
        c = r.cause
        rows.append({
            "at": aware(r.created_at).isoformat(),
            "eta": aware(r.eta).isoformat(),
            "source": r.source,
            "needs_review": r.needs_review,
            "delay_min": round((aware(r.eta) - sched).total_seconds() / 60) if sched else None,
            "cause": None if c is None else {
                "type": c.event_type, "kind": c.kind, "station": names.get(c.stop_seq),
                "value": aware(c.value_time).isoformat() if c.value_time else None,
                "by": c.author.name, "reason": c.reason,
            },
        })
    # Revisions are written when someone acts. If the expected time has since moved only because the
    # clock moved (nobody reported), show that as a live, unsaved last point so the history always
    # ends at the time every other screen shows.
    cur = getattr(next(p for p in preds if p.seq == seq), kind)
    last = rows[-1] if rows else None
    if cur.value is not None and (last is None or datetime.fromisoformat(last["eta"]) != cur.value
                                  or last["source"] != cur.source.value or last["needs_review"] != cur.needs_review):
        rows.append({
            "at": now.isoformat(), "eta": cur.value.isoformat(), "source": cur.source.value,
            "needs_review": cur.needs_review, "clock_adjusted": cur.clock_adjusted, "live": True,
            "delay_min": round((cur.value - sched).total_seconds() / 60) if sched else None,
            "cause": None,
        })
    return {"station": names[seq], "kind": kind, "scheduled": sched.isoformat() if sched else None,
            "revisions": rows}


def station_board(db: Session, code: str, sandbox: str | None = None, now: datetime | None = None) -> list[dict]:
    """Every train calling at a station (in this demo), each on its own journey clock."""
    real_now = aware(now) or utcnow()
    q = (select(TrainRun).join(RouteStop, RouteStop.train_number == TrainRun.train_number)
         .where(RouteStop.station_code == code, TrainRun.status != "ARCHIVED")
         .options(selectinload(TrainRun.train), selectinload(TrainRun.operator)))
    if sandbox is not None:
        q = q.where(TrainRun.sandbox_code == sandbox, or_(TrainRun.scenario.is_(None), ~(TrainRun.scenario.like("lab:%") | TrainRun.scenario.like("guide:%") | TrainRun.scenario.like("fog:%"))))
    board = []
    for run in db.execute(q).scalars().unique():
        sync_autopilot(db, run, real_now)
        v = run_view(db, run, real_now=real_now)
        stop = next(s for s in v["stops"] if s["code"] == code)
        expected = stop["arr"]["value"] or stop["dep"]["value"]
        journey = datetime.fromisoformat(v["now"])
        if expected and datetime.fromisoformat(expected) < journey - timedelta(hours=3):
            continue
        board.append({"run_id": run.id, "train": v["train"], "from": v["from"], "to": v["to"],
                      "position": v["position"], "state": v["state"], "stop": stop, "expected": expected,
                      "clock": v["clock"]})
    return sorted(board, key=lambda b: b["expected"] or "")


# ───────────────────────────── autopilot ─────────────────────────────

def sync_autopilot(db: Session, run: TrainRun, real_now: datetime | None = None) -> int:
    """Post every autopilot report whose journey time has come. Each goes through apply_event (same
    validation as a real crew). A deterministic client_event_id makes it safe when several requests
    do this at once: a report is never written twice. Returns how many were posted."""
    if not run.autopilot or run.status == "ARCHIVED":
        return 0
    script = json.loads(run.autopilot)
    if run.autopilot_next >= len(script):
        return 0
    now = run_now(run, real_now)
    if script[run.autopilot_next]["t"] > now.isoformat():
        return 0
    from .models import User as _User
    bot = db.execute(select(_User).where(_User.email == AUTOPILOT_EMAIL)).scalar_one_or_none()
    if bot is None:
        return 0
    stops = route_stops(db, run.train_number)
    learned = learned_for(db, run, stops)
    posted, i = 0, run.autopilot_next
    while i < len(script) and script[i]["t"] <= now.isoformat():
        r = script[i]
        at = datetime.fromisoformat(r["t"])
        try:
            res = apply_event(db, run, bot, r["type"], r["kind"], r["seq"],
                              datetime.fromisoformat(r["value"]) if r["value"] else None, r["reason"],
                              client_event_id=f"auto-{run.id}-{i}", now=at, learned=learned)
            posted += 0 if res.get("duplicate") else 1
        except (HTTPException, IntegrityError):
            db.rollback()                  # another request posted it, or the crew took over: skip it
        i += 1
        if run.autopilot_next < i:
            run.autopilot_next = i
            db.commit()
    return posted


AUTOPILOT_EMAIL = "autopilot@railpulse.demo"


def stop_autopilot(run: TrainRun) -> None:
    """The real crew takes over: the simulated crew posts nothing more."""
    run.autopilot = None
    run.autopilot_next = 0


def export_run(db: Session, run: TrainRun) -> dict:
    """One journey as data: timetable (with learned figures), every event, every expected-time revision."""
    stops, plan, events, _facts, _preds, learned = compute(db, run)
    revs = db.execute(select(EtaRevision).where(EtaRevision.run_id == run.id).order_by(EtaRevision.id)).scalars()
    iso = lambda d: aware(d).isoformat() if d else None  # noqa: E731
    return {
        "train": {"number": run.train_number, "name": run.train.name}, "run_id": run.id,
        "scheduled_start": iso(run.scheduled_start), "clock": clock_view(run, utcnow()),
        "timetable": [{"seq": p.seq, "station": p.station_code, "sched_arr": iso(p.sched_arr),
                       "sched_dep": iso(p.sched_dep), "fastest_run_min": p.min_run_min,
                       "typical_run_min": p.typical_run_min, "shortest_halt_min": p.min_halt_min,
                       "typical_halt_min": p.typical_halt_min, "passengers_board": p.is_commercial,
                       "learned_from_runs": learned[p.seq].run.samples if p.seq in learned else 0}
                      for p in plan],
        "events": [{"id": e.id, "type": e.event_type, "kind": e.kind, "seq": e.stop_seq,
                    "value": iso(e.value_time), "reason": e.reason, "supersedes": e.supersedes_event_id,
                    "by": e.author.name, "role": e.author.role, "at": iso(e.created_at)} for e in events],
        "eta_revisions": [{"id": r.id, "seq": r.stop_seq, "kind": r.kind, "eta": iso(r.eta), "source": r.source,
                           "needs_review": r.needs_review, "caused_by_event": r.caused_by_event_id,
                           "at": iso(r.created_at)} for r in revs],
    }


def default_now() -> datetime:
    return datetime.now(timezone.utc)
