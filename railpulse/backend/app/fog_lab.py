"""Fog Lab and Judge Mode (simulation only).

A fog scenario is a group of train runs that share ONE paused journey clock, so Train 1 and every
possible Train 2 are always compared at the same moment. Nothing moves until someone acts:

  advance / go silent   the clock moves on, Train 1 reports nothing (missed milestones appear)
  report next station   Train 1 reports its next station (optionally later or earlier than forecast)
  fog                   fog intensity 0..1 over the fog region (shared by every train passing through it)
  delay / cancel        a connecting or alternative train runs late, or is cancelled
  correct               a contradictory report: Train 1's last time is corrected

Every report goes through services.apply_event, the same validated path a real crew uses. The other
trains are driven by a simple simulated crew: each reports exactly as forecast once the clock passes it.

The scenario (six trains) is fictional: 09801 Delhi–Nagpur Express (sim) into Nagpur, then on
to Gondia by 12105 Vidarbha, 12859 Gitanjali, or three simulated services. See README "What is mocked".
"""
from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .clock import set_clock
from .db import aware, utcnow
from .engine import StopFacts, recompute
from .engine.baselines import compare_timeline
from .journeys import create_journey, evaluate, iso, load, scenario_of
from .models import ACTUAL, OVERRIDE, FogScenario, JourneyAlert, ProtectedJourney, TrainRun, User
from .services import IST, apply_event, get_run, learned_for, plan_for, route_stops
from .seed import new_run, operator_for

FOG_REGION = ["MTJ", "AGC", "GWL", "VGLJ", "BPL", "ET"]
INTERCHANGE, DESTINATION = "NGP", "G"


def _ist(day, hh: int, mm: int) -> datetime:
    """A wall-clock time in India, stored as UTC (SQLite keeps no offset, so everything is stored in UTC)."""
    return datetime.combine(day, time(hh, mm), tzinfo=IST).astimezone(timezone.utc)


def _members(db: Session, sc: FogScenario) -> list[TrainRun]:
    ids = json.loads(sc.runs or "[]")
    return [get_run(db, i) for i in ids]


def _log(sc: FogScenario, entry: dict) -> None:
    log = json.loads(sc.log or "[]")
    log.append(entry)
    sc.log = json.dumps(log, default=str)


# ───────────────────────────── the simulated crew for every train except Train 1 ─────────────────────────────

def drive_others(db: Session, sc: FogScenario) -> int:
    """Post, for every member run except Train 1, each event whose forecast time has passed, exactly at the
    forecast time. Cancelled trains report nothing."""
    now = aware(sc.clock_now)
    posted = 0
    for run in _members(db, sc):
        if run.id == sc.t1_run_id or run.status in ("CANCELLED", "ARCHIVED", "COMPLETED"):
            continue
        stops = route_stops(db, run.train_number)
        learned = learned_for(db, run, stops)
        crew = operator_for(db, run.train_number)
        for _ in range(2 * len(stops)):
            from .services import compute
            _s, plan, _e, facts, _p, _l = compute(db, run, now, learned=learned)
            preds = recompute(plan, facts, None)
            nxt = None
            for p in preds:
                f = facts.get(p.seq) or StopFacts()
                for k in ("arr", "dep"):
                    tp = getattr(p, k)
                    if tp.value is None or getattr(f, f"actual_{k}") is not None:
                        continue
                    nxt = (p.seq, k, tp.value)
                    break
                if nxt:
                    break
            if nxt is None or nxt[2] > now:
                break
            seq, k, value = nxt
            apply_event(db, run, crew, ACTUAL, k, seq, value, None, now=value, learned=learned)
            posted += 1
    return posted


def move_clock(db: Session, sc: FogScenario, to: datetime, real_now: datetime | None = None) -> None:
    real_now = aware(real_now) or utcnow()
    to = max(aware(to), aware(sc.clock_now)).replace(microsecond=0)
    sc.clock_now = to
    for run in _members(db, sc):
        set_clock(run, real_now, to=to, speed=0)
    db.commit()
    drive_others(db, sc)
    db.commit()


# ───────────────────────────── creating a scenario ─────────────────────────────

def create_scenario(db: Session, sandbox: str | None, owner: User | None, guest_key: str | None,
                    kind: str = "LAB", real_now: datetime | None = None) -> tuple[FogScenario, ProtectedJourney]:
    """Train 1 (09801, sim) left Delhi at 18:00 and is past Jhansi, 8 min late, at 00:30. The passenger changes at
    Nagpur (due 09:00) to 12105 Vidarbha (09:45) for Gondia. Alternatives: 09811 Intercity (10:10, starts
    at Nagpur), 12859 Gitanjali (10:45), 09815 Fog Special (12:00, through the same fog), 09817 Night
    Passenger (23:55, starts at Nagpur, no history)."""
    real_now = aware(real_now) or utcnow()
    for old in db.execute(select(FogScenario).where(FogScenario.sandbox_code == sandbox, FogScenario.kind == kind,
                                                    FogScenario.status == "ACTIVE")).scalars():
        old.status = "ARCHIVED"
        for run in _members(db, old):
            run.status = "ARCHIVED"
        for j in db.execute(select(ProtectedJourney).where(ProtectedJourney.scenario_id == old.id)).scalars():
            if j.journey_status in ("MONITORING", "PAUSED"):
                j.journey_status = "STOPPED"
    db.commit()

    day = (real_now.astimezone(IST) - timedelta(days=1)).date()
    nxt = day + timedelta(days=1)
    clock = _ist(nxt, 0, 30)
    sc = FogScenario(sandbox_code=sandbox, kind=kind, status="ACTIVE", clock_now=clock, fog_intensity=0.0,
                     fog_region=json.dumps(FOG_REGION), created_at=real_now,
                     title="Judge Mode: Delhi → Nagpur → Gondia in winter fog" if kind == "JUDGE"
                     else "Fog Lab: Delhi → Nagpur → Gondia")
    db.add(sc)
    db.flush()
    tag = f"fog:{sc.id}"

    def mk(number: str, start: datetime) -> TrainRun:
        return new_run(db, number, start, sandbox, tag, clock_at=clock, speed=0, real_now=real_now)

    t1 = mk("09801", _ist(day, 18, 0))
    vid = mk("12105", _ist(nxt, 9, 45) - timedelta(minutes=805))
    git = mk("12859", _ist(nxt, 10, 45) - timedelta(minutes=765))
    inter = mk("09811", _ist(nxt, 10, 10))
    special = mk("09815", _ist(nxt, 12, 0) - timedelta(minutes=915))
    night = mk("09817", _ist(nxt, 23, 55))
    sc.t1_run_id, sc.t2_run_id = t1.id, vid.id
    sc.runs = json.dumps([t1.id, vid.id, git.id, inter.id, special.id, night.id])
    db.commit()

    # Train 1's journey so far (as the crew reported it): a few minutes late, 8 min late out of Jhansi.
    crew = operator_for(db, "09801")
    s = aware(t1.scheduled_start)
    for seq, kind_, m in [(1, "dep", 3), (2, "arr", 123), (2, "dep", 125), (3, "arr", 169), (3, "dep", 174),
                          (4, "arr", 255), (4, "dep", 258), (5, "arr", 318), (5, "dep", 331)]:
        when = s + timedelta(minutes=m)
        apply_event(db, t1, crew, ACTUAL, kind_, seq, when, None, now=when)
    drive_others(db, sc)
    db.commit()
    j = create_journey(db, user=owner, guest_key=guest_key, sandbox=sandbox, t1_run_id=t1.id, t2_run_id=vid.id,
                       interchange=INTERCHANGE, destination=DESTINATION, buffer_min=10.0, scenario_id=sc.id,
                       label="Delhi → Nagpur → Gondia (simulated)")
    if kind == "LAB":                       # Judge Mode logs its own first moment
        _log(sc, {"at": iso(sc.clock_now), "title": "Scenario started: 09801 left Jhansi 8 min late; "
                                                    "connection at Nagpur 12105 Vidarbha 09:45", "text": ""})
    db.commit()
    return sc, j


# ───────────────────────────── lab actions ─────────────────────────────

def _t1_pending(db: Session, sc: FogScenario):
    run = get_run(db, sc.t1_run_id)
    ctx = load(db, run, aware(sc.clock_now))
    for p in sorted(ctx.unpushed.values(), key=lambda p: p.seq):
        f = ctx.facts.get(p.seq) or StopFacts()
        for k in ("arr", "dep"):
            tp = getattr(p, k)
            if tp.value is not None and getattr(f, f"actual_{k}") is None:
                return run, ctx, p.seq, k, tp.value
    return run, ctx, None, None, None


def report_next(db: Session, sc: FogScenario, delay: float = 0.0, late: float | None = None) -> str:
    """Train 1 reports its next station: arrival (and departure, unless it is the interchange).
    `delay`: minutes later (+) or earlier (−) than the current forecast; `late`: minutes vs the timetable."""
    run, ctx, seq, k, forecast = _t1_pending(db, sc)
    if seq is None:
        raise HTTPException(409, "Train 1 has already reported every station.")
    crew = operator_for(db, run.train_number)
    stop = next(s for s in ctx.plan if s.seq == seq)
    if late is not None:
        sched = stop.sched_arr if k == "arr" else stop.sched_dep
        when = sched + timedelta(minutes=late)
    else:
        when = forecast + timedelta(minutes=delay)
    # never faster than physically possible from the last report
    idx = [s.seq for s in ctx.plan].index(seq)
    if k == "arr" and idx > 0:
        prev_dep = (ctx.facts.get(ctx.plan[idx - 1].seq) or StopFacts()).actual_dep
        if prev_dep is not None:
            when = max(when, prev_dep + timedelta(minutes=stop.min_run_min))
    when = when.replace(second=0, microsecond=0)
    if when > aware(sc.clock_now):
        move_clock(db, sc, when)
    apply_event(db, run, crew, ACTUAL, k, seq, when, None, now=max(when, aware(sc.clock_now)))
    text = f"{run.train_number} {'arrived at' if k == 'arr' else 'left'} {ctx.names[seq]} at {when.astimezone(IST):%H:%M}"
    if k == "arr" and stop.sched_dep is not None:
        _r, ctx2, seq2, k2, dep = _t1_pending(db, sc)
        if seq2 == seq and k2 == "dep":
            dep = dep.replace(second=0, microsecond=0)
            if dep > aware(sc.clock_now):
                move_clock(db, sc, dep)
            apply_event(db, run, crew, ACTUAL, "dep", seq, dep, None, now=max(dep, aware(sc.clock_now)))
            text += f", left at {dep.astimezone(IST):%H:%M}"
    drive_others(db, sc)
    db.commit()
    return text + "."


def correct_last(db: Session, sc: FogScenario, minutes_: float) -> str:
    """A contradictory report: Train 1's latest actual time is corrected (with a reason)."""
    run = get_run(db, sc.t1_run_id)
    ctx = load(db, run, aware(sc.clock_now))
    last = next((e for e in reversed(ctx.events) if e.event_type == ACTUAL), None)
    if last is None:
        raise HTTPException(409, "Train 1 has no report to correct yet.")
    value = aware(last.value_time) + timedelta(minutes=minutes_)
    apply_event(db, run, operator_for(db, run.train_number), ACTUAL, last.kind, last.stop_seq, value,
                "Correction: the earlier time was typed wrong (simulated)", now=aware(sc.clock_now))
    db.commit()
    return f"{run.train_number}'s time at {ctx.names[last.stop_seq]} corrected by {minutes_:+.0f} min."


def delay_run(db: Session, sc: FogScenario, run_id: int, minutes_: float) -> str:
    """A connecting or alternative train is running late: a crew estimate for its departure from the interchange
    (or its arrival there, for a train coming from elsewhere). The simulated crew then runs it that way."""
    if run_id not in json.loads(sc.runs) or run_id == sc.t1_run_id:
        raise HTTPException(422, "Choose one of the scenario's connecting trains.")
    run = get_run(db, run_id)
    ctx = load(db, run, aware(sc.clock_now))
    stops = route_stops(db, run.train_number)
    d = next(s.seq for s in stops if s.station_code == INTERCHANGE)
    f = ctx.facts.get(d) or StopFacts()
    if f.actual_dep is not None:
        raise HTTPException(409, f"{run.train_number} has already left Nagpur.")
    kind = "dep"                      # the departure is what the passenger needs (a late arrival may not delay it)
    value = getattr(ctx.preds[d], kind).value + timedelta(minutes=minutes_)
    apply_event(db, run, operator_for(db, run.train_number), OVERRIDE, kind, d, value,
                "Running late (simulated)", now=aware(sc.clock_now))
    db.commit()
    return f"{run.train_number} {run.train.name} now expected {minutes_:.0f} min later at Nagpur."


def cancel_run(db: Session, sc: FogScenario, run_id: int) -> str:
    if run_id not in json.loads(sc.runs) or run_id == sc.t1_run_id:
        raise HTTPException(422, "Choose one of the scenario's connecting trains.")
    run = get_run(db, run_id)
    run.status = "CANCELLED"
    db.commit()
    return f"{run.train_number} {run.train.name} is cancelled."


def act(db: Session, sc: FogScenario, action: str, params: dict) -> str:
    if sc.status != "ACTIVE":
        raise HTTPException(409, "This scenario has ended. Start a new one.")
    p = params or {}
    if action == "advance":
        m = float(p.get("minutes", 30))
        if not 1 <= m <= 600:
            raise HTTPException(422, "Advance between 1 and 600 minutes.")
        move_clock(db, sc, aware(sc.clock_now) + timedelta(minutes=m))
        return f"Clock moved on {m:.0f} min. Train 1 reported nothing."
    if action == "report_next":
        return report_next(db, sc, float(p.get("delay", 0)), p.get("late"))
    if action == "fog":
        v = float(p.get("intensity", 1.0))
        if not 0 <= v <= 1:
            raise HTTPException(422, "Fog intensity is between 0 and 1.")
        sc.fog_intensity = v
        db.commit()
        return "Fog cleared." if v == 0 else f"Fog intensity set to {v:.1f} over {', '.join(json.loads(sc.fog_region))}."
    if action == "delay":
        return delay_run(db, sc, int(p.get("run_id") or sc.t2_run_id), float(p.get("minutes", 15)))
    if action == "cancel":
        return cancel_run(db, sc, int(p.get("run_id") or sc.t2_run_id))
    if action == "correct":
        return correct_last(db, sc, float(p.get("minutes", 10)))
    raise HTTPException(422, "Unknown lab action.")


def scenario_view(db: Session, sc: FogScenario) -> dict:
    runs = []
    for r in _members(db, sc):
        ctx = load(db, r, aware(sc.clock_now))
        d = next((s.seq for s in ctx.plan if s.station_code == INTERCHANGE), None)
        p = ctx.preds.get(d)
        runs.append({"run_id": r.id, "number": r.train_number, "name": r.train.name, "status": r.status,
                     "role": "TRAIN_1" if r.id == sc.t1_run_id else "CONNECTION",
                     "at_interchange": iso((p.arr.value if r.id == sc.t1_run_id else (p.dep.value or p.arr.value)) if p else None),
                     "scheduled": iso((p.sched_arr if r.id == sc.t1_run_id else (p.sched_dep or p.sched_arr)) if p else None)})
    j = db.execute(select(ProtectedJourney).where(ProtectedJourney.scenario_id == sc.id)
                   .order_by(ProtectedJourney.id)).scalars().first()
    return {"id": sc.id, "kind": sc.kind, "title": sc.title, "status": sc.status, "now": iso(sc.clock_now),
            "fog_intensity": sc.fog_intensity, "fog_region": json.loads(sc.fog_region), "runs": runs,
            "journey_id": j.public_id if j else None, "step": sc.step, "log": json.loads(sc.log or "[]"),
            "judge_steps": len(JUDGE_SCRIPT), "simulated": True}


# ───────────────────────────── Judge Mode ─────────────────────────────
# A fixed, reproducible story. Each step: what happens, then the same lab actions anyone can press.

JUDGE_SCRIPT = [
    {"title": "All normal",
     "text": "09801 left Jhansi 8 min late. RailPulse protects the change at Nagpur to 12105 Vidarbha (09:45).",
     "actions": []},
    {"title": "Dense fog settles north of Itarsi",
     "text": "Fog over Bhopal and Itarsi. No new reports yet, but fog delays every train passing through it.",
     "actions": [("fog", {"intensity": 1.0}), ("advance", {"minutes": 60})]},
    {"title": "Bhopal reports: 42 min late",
     "text": "The first report in fog. A basic tracker just carries 42 min forward; RailPulse also counts the "
             "time a late train usually wins back, and the fog still ahead.",
     "actions": [("report_next", {"late": 42})]},
    {"title": "Silence: Itarsi hasn't reported",
     "text": "Itarsi was due a while ago and nothing came in. Is the train late, or is the report just missing? "
             "RailPulse doesn't guess: Fog Mode widens the range and says why.",
     "actions": [("advance", {"minutes": 95})]},
    {"title": "Itarsi finally reports: 66 min late",
     "text": "Now the risk is clear. Is it time to act, or worth waiting for the next report?",
     "actions": [("report_next", {"late": 66})]},
    {"title": "12105 Vidarbha is also running 5 min late",
     "text": "Both trains late: the connection partly protects itself, and RailPulse counts it. A tracker that only "
             "watches Train 1 can't. Here 5 minutes is not enough to save it.",
     "actions": [("delay", {"minutes": 5})]},
    {"title": "Betul reports: fog still slowing the train",
     "text": "No time won back on this section. Anyone who acted on the earlier advice already has a seat on Plan B.",
     "actions": [("report_next", {"delay": 3})]},
    {"title": "Arrival at Nagpur",
     "text": "Both times are reported: the miss is now confirmed by evidence, not by the model. A prediction "
             "is never shown as a confirmed miss.",
     "actions": [("report_next", {"delay": 0})]},
]


def judge_next(db: Session, sc: FogScenario, j: ProtectedJourney) -> dict:
    if sc.kind != "JUDGE":
        raise HTTPException(422, "Not a Judge Mode scenario.")
    if sc.step >= len(JUDGE_SCRIPT):
        raise HTTPException(409, "The story is finished. Restart Judge Mode to play it again.")
    step = JUDGE_SCRIPT[sc.step]
    before = set(db.execute(select(JourneyAlert.id).where(JourneyAlert.journey_id == j.id)).scalars())
    did = [act(db, sc, name, params) for name, params in step["actions"]]
    view = evaluate(db, j, force=True)
    new = list(db.execute(select(JourneyAlert).where(JourneyAlert.journey_id == j.id,
                                                     JourneyAlert.id.notin_(before or {0}))).scalars())
    played = sc.step
    sc.step += 1
    _log(sc, {"step": played, "at": view["now"], "title": step["title"], "text": step["text"], "did": did,
              "p_miss": view["connection"]["p_miss"], "risk_level": view["connection"]["risk_level"],
              "action": view["decision"]["action"], "action_text": view["decision"]["action_text"],
              "fog_mode": view["fog"]["fog_mode"], "data_confidence": view["fog"]["data_confidence"],
              "deadline": view["decision"]["deadline"], "recommended_id": view["plan_b"]["recommended_id"],
              "alerts": [{"title": a.title, "push": a.push, "type": a.type} for a in new],
              "baseline": _baseline_row(view, new)})
    db.commit()
    return {"step": sc.step, "played": step, "did": did, "view": view, "scenario": scenario_view(db, sc),
            "compare": compare(sc)}


def _baseline_row(view: dict, new_alerts: list[JourneyAlert]) -> dict:
    t1, t2 = view["t1"], view["t2"]
    return {"at": view["now"], "t1_sched": t1["scheduled"], "t1_last_delay": t1["last_delay_min"] or 0,
            "t2_sched": t2["scheduled"], "required": view["connection"]["required_min"],
            "fog_push": any(a.push for a in new_alerts),
            "fog_warn": (view["connection"]["p_miss"] or 0) >= 0.20,      # first heads-up (WATCH or worse)
            "plan_b_deadline": view["decision"]["deadline"] if view["plan_b"]["recommended_id"] else None}


def compare(sc: FogScenario) -> dict:
    """Judge Mode side-by-side, on the steps played so far (same timeline for all three)."""
    rows = [e["baseline"] for e in json.loads(sc.log or "[]") if "baseline" in e]
    prev = None
    for r in rows:
        r["t1_changed"] = prev is not None and r["t1_last_delay"] != prev
        prev = r["t1_last_delay"]
    out = compare_timeline(rows) if rows else {}
    out["label"] = ("Same simulated timeline through three policies. 'Timetable' trusts the printed times; "
                    "'Delay tracker' carries Train 1's latest delay forward and pings on every change; "
                    "'RailPulse Fog Mode' is this engine. Simulation, not a real-world claim.")
    return out


def active_scenario(db: Session, sandbox: str | None, kind: str) -> FogScenario | None:
    return db.execute(select(FogScenario).where(FogScenario.sandbox_code == sandbox, FogScenario.kind == kind,
                                                FogScenario.status == "ACTIVE")
                      .order_by(FogScenario.id.desc())).scalars().first()


def monitor_once(db: Session, real_now: datetime | None = None) -> dict:
    """The worker's job: re-evaluate every journey being watched (alerts are created by evaluate)."""
    real_now = aware(real_now) or utcnow()
    from .services import sync_autopilot
    done, failed = 0, 0
    for j in db.execute(select(ProtectedJourney).where(ProtectedJourney.journey_status.in_(("MONITORING", "PAUSED"))))\
            .scalars().all():
        try:
            if not j.scenario_id:
                for rid in (j.t1_run_id, j.t2_run_id):
                    sync_autopilot(db, get_run(db, rid), real_now)
            evaluate(db, j, real_now)
            done += 1
        except Exception:  # noqa: BLE001 - one broken journey must not stop the others
            db.rollback()
            failed += 1
    return {"evaluated": done, "failed": failed, "at": iso(real_now)}
