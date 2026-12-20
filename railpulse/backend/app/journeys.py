"""Fog Mode services: turn database rows into engine inputs, evaluate a protected journey, and store
what changed (assessments, alerts). The maths is in engine/ (pure); this file only gathers facts.

One evaluation:
  1. "now" = the scenario clock (both trains share it) or Train 1's journey clock
  2. Train 1 arrival and Train 2 departure as LegStates (likely, best case, unpushed, silence, history...)
  3. connection risk -> Fog Score -> Plan B (+ Home-By) -> decision deadline / Wait-or-Act
  4. alert policy against the previous snapshot -> journey_alerts (idempotency key, unique)
  5. an assessment row when the outcome changed (the journey's timeline)
"""
from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import asdict, dataclass, is_dataclass, replace
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import aware, utcnow
from .engine import StopFacts, backtest, best_case, recompute
from .engine.alert_policy import Context, Snapshot, plan_alerts
from .engine.alternatives import ServiceOption, evaluate_plan_b
from .engine.connection import assess_connection
from .engine.decision_time import decide
from .engine.fog_config import DEFAULT, RISK_LABEL, FogConfig
from .engine.fog_score import CLASS_LABEL, assess_fog
from .engine.transfer import StationProfile, estimate_transfer
from .engine.uncertainty import LegState, at, fog_draws, minutes, percentile, sample_leg
from .models import (ACTUAL, OVERRIDE, ConnectionAssessment, FogScenario, JourneyActivity, JourneyAlert,
                     JourneyShareLink, ProtectedJourney, Station, StationTransferProfile, TrainRun, User)
from .services import IST, compute, get_run, hhmm, history_filter, past_journeys, route_stops, run_now

CFG = DEFAULT
ACTIVE = ("MONITORING", "PAUSED")


def iso(d: datetime | None) -> str | None:
    return aware(d).isoformat() if d else None


def _ser(obj):
    """Engine dataclasses -> JSON-ready dicts (sample arrays are internal and dropped)."""
    if is_dataclass(obj):
        obj = {k: v for k, v in asdict(obj).items() if k not in ("a1", "d2", "tr")}
    if isinstance(obj, dict):
        return {k: _ser(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_ser(v) for v in obj]
    if isinstance(obj, datetime):
        return iso(obj)
    return obj


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


# ───────────────────────────── clocks ─────────────────────────────

def scenario_of(db: Session, j: ProtectedJourney) -> FogScenario | None:
    return db.get(FogScenario, j.scenario_id) if j.scenario_id else None


def journey_clock(db: Session, j: ProtectedJourney, real_now: datetime | None = None) -> datetime:
    sc = scenario_of(db, j)
    if sc is not None:
        return aware(sc.clock_now)
    return run_now(get_run(db, j.t1_run_id), real_now)


# ───────────────────────────── learned figures and spread ─────────────────────────────

_LEARNED: dict[tuple, dict] = {}
_SIGMA: dict[tuple, tuple[dict, int]] = {}


def _history_count(db: Session, number: str) -> int:
    return db.execute(select(func.count(TrainRun.id)).where(TrainRun.train_number == number,
                                                            history_filter())).scalar() or 0


def learned_cached(db: Session, run: TrainRun, stops) -> dict:
    from .services import learned_for
    key = (run.id, _history_count(db, run.train_number))
    if key not in _LEARNED:
        if len(_LEARNED) > 400:
            _LEARNED.clear()
        _LEARNED[key] = learned_for(db, run, stops)
    return _LEARNED[key]


def sigma_profile(db: Session, number: str, stops) -> tuple[dict[str, float], int]:
    """Spread of the LIKELY forecast by distance ahead, from a leave-one-out backtest of this train's
    own past journeys (σ ≈ 1.25 × mean absolute error for a normal error). Empty with < 3 journeys."""
    count = _history_count(db, number)
    key = (number, count)
    if key not in _SIGMA:
        journeys = past_journeys(db, number, stops) if count else []
        prof: dict[str, float] = {}
        if len(journeys) >= CFG.min_history_samples:
            likely = backtest(journeys)["methods"]["likely"]
            prof = {b: round(1.25 * v, 1) for b, v in likely.items() if b != "all" and v is not None}
        _SIGMA[key] = (prof, len(journeys))
    return _SIGMA[key]


def _bucket(ahead: int) -> str:
    return "next station" if ahead <= 1 else ("2-4 stations ahead" if ahead <= 4 else "5+ stations ahead")


# ───────────────────────────── one train, as the engine needs it ─────────────────────────────

@dataclass
class RunCtx:
    run: TrainRun
    stops: list
    plan: list
    events: list
    facts: dict
    preds: dict          # seq -> StopPrediction (likely, clock-pushed)
    best: dict           # seq -> best case
    unpushed: dict       # seq -> likely without the clock push ("as if it is on its way as last reported")
    names: dict
    sigma: dict
    hist_runs: int
    now: datetime


def load(db: Session, run: TrainRun, now: datetime) -> RunCtx:
    stops = route_stops(db, run.train_number)
    learned = learned_cached(db, run, stops)
    stops, plan, events, facts, preds, learned = compute(db, run, now, learned=learned)
    events = [e for e in events if aware(e.created_at) <= now]          # what was known at `now`
    from .services import facts_from
    facts = facts_from(events)
    preds = recompute(plan, facts, now)
    sigma, n = sigma_profile(db, run.train_number, stops)
    return RunCtx(run, stops, plan, events, facts, {p.seq: p for p in preds},
                  {p.seq: p for p in best_case(plan, facts, now)},
                  {p.seq: p for p in recompute(plan, facts, None)},
                  {s.seq: s.station.name for s in stops}, sigma, n, now)


def _last_actual_index(ctx: RunCtx) -> tuple[int, str | None]:
    """Index (in plan order) of the furthest station with an actual time, and which kind."""
    idx, kind = -1, None
    for i, s in enumerate(ctx.plan):
        f = ctx.facts.get(s.seq) or StopFacts()
        if f.actual_dep is not None:
            idx, kind = i, "dep"
        elif f.actual_arr is not None:
            idx, kind = i, "arr"
    return idx, kind


def pending_events(ctx: RunCtx, target: int, kind: str) -> list[tuple[int, int, str]]:
    """(plan index, seq, kind) of every event still to come, in order, up to and including the target."""
    last_i, last_kind = _last_actual_index(ctx)
    out = []
    for i, s in enumerate(ctx.plan[:target + 1]):
        for k in ("arr", "dep"):
            if (k == "arr" and i == 0) or (k == "dep" and s.sched_dep is None):
                continue
            if i == target and k != kind:
                continue
            if i < last_i or (i == last_i and (k == "arr" or last_kind == "dep")):
                continue
            if getattr(ctx.facts.get(s.seq) or StopFacts(), f"actual_{k}") is not None:
                continue
            out.append((i, s.seq, k))
    return out


def leg(ctx: RunCtx, seq: int, kind: str, key: str, fog_region: set[str], with_next: bool = True,
        cfg: FogConfig = CFG, fog_intensity: float = 0.0) -> LegState:
    now = ctx.now
    plan = ctx.plan
    target = next(i for i, s in enumerate(plan) if s.seq == seq)
    stop = plan[target]
    p, b, u = ctx.preds[seq], ctx.best[seq], ctx.unpushed[seq]
    f = ctx.facts.get(seq) or StopFacts()
    actual = getattr(f, f"actual_{kind}")
    sched = stop.sched_arr if kind == "arr" else stop.sched_dep
    cancelled = ctx.run.status == "CANCELLED"

    last_i, last_kind = _last_actual_index(ctx)
    started = last_i >= 0
    obs = ctx.events[-1] if ctx.events else None
    last_obs_at = aware(obs.created_at) if obs else None
    src = {"ACTUAL": "ACTUAL", "OVERRIDE": "OPERATOR", "CONFIRM": "OPERATOR_REPORT"}
    last_source = src.get(obs.event_type, "UNKNOWN") if obs else "TIMETABLE"
    label = None
    if obs:
        verb = {"ACTUAL": "Arrived at" if obs.kind == "arr" else "Left",
                "OVERRIDE": "Crew estimate for", "CONFIRM": "Crew confirmed time at"}[obs.event_type]
        label = f"{verb} {ctx.names.get(obs.stop_seq, '')}"
    missed_station, overdue = None, 0.0
    origin_dep = plan[0].sched_dep
    if not started and origin_dep is not None and now > origin_dep + timedelta(minutes=10):
        # It should have left by now and nobody said so: silence counts from the scheduled departure.
        last_obs_at = last_obs_at or origin_dep
        missed_station, overdue = f"departure from {ctx.names[plan[0].seq]}", minutes(origin_dep, now)

    pending = pending_events(ctx, target, kind)
    if actual is None and missed_station is None:
        for i, s_seq, k in pending:
            t = getattr(ctx.unpushed[s_seq], k).value
            if t is not None and now - t > timedelta(minutes=cfg.report_lag_min):
                word = "" if k == "arr" else "departure from "
                missed_station, overdue = f"{word}{ctx.names[s_seq]}", minutes(t, now)
            break
    ahead = max(1, len({i for i, _, _ in pending}))
    fog_h = 0.0
    if fog_region:
        for i, _s, k in pending:
            if k == "arr" and plan[i].station_code in fog_region:      # sections running INTO the fog region
                fog_h += max(0.0, (plan[i].sched_arr - plan[i - 1].sched_dep).total_seconds() / 3600)
    sigma = ctx.sigma.get(_bucket(ahead))
    samples = ctx.hist_runs
    origin_here = target == 0 and kind == "dep"

    nxt_station = nxt50 = nxt25 = nxt75 = None
    if with_next and actual is None and not cancelled and pending:
        _i, s_seq, k = pending[0]
        sub = leg(ctx, s_seq, k, f"{key}:next", fog_region, with_next=False, cfg=cfg)
        if sub.likely is not None:
            xs = sample_leg(sub, now, 300, cfg, fog_draws(f"{key}:next", 300, cfg.seed), fog_intensity)
            nxt_station = ctx.names[s_seq] if k == "arr" else f"departure from {ctx.names[s_seq]}"
            nxt50, nxt25, nxt75 = (at(now, percentile(xs, q)) for q in (50, 25, 75))

    corrections = sum(1 for e in ctx.events if e.event_type == ACTUAL and e.supersedes_event_id is not None
                      and now - aware(e.created_at) < timedelta(hours=3))
    needs_review = any(getattr(ctx.preds[s.seq], k).needs_review for s in plan for k in ("arr", "dep"))
    return LegState(
        key=key, event=kind, likely=getattr(p, kind).value, sched=sched, best=getattr(b, kind).value,
        unpushed=getattr(u, kind).value, actual=actual, floor_sched=(kind == "dep" and stop.is_commercial),
        started=started, last_obs_at=last_obs_at, last_obs_label=label, last_source=last_source,
        stations_ahead=ahead, hist_sigma_min=sigma, hist_samples=samples, originates_here=origin_here,
        fog_hours=round(fog_h, 2), missed_station=missed_station, missed_overdue_min=round(overdue, 1),
        next_obs_station=nxt_station, next_obs_p50=nxt50, next_obs_p25=nxt25, next_obs_p75=nxt75,
        cancelled=cancelled, corrections=corrections, needs_review=needs_review)


def seq_of(ctx_stops, code: str, kind: str) -> int | None:
    for s in ctx_stops:
        if s.station_code == code and ((kind == "arr" and s.arr_offset_min is not None)
                                       or (kind == "dep" and s.dep_offset_min is not None)):
            return s.seq
    return None


def train_card(ctx: RunCtx, seq: int, kind: str) -> dict:
    """What the passenger sees about one train: where it is and its latest report."""
    run = ctx.run
    last_i, last_kind = _last_actual_index(ctx)
    p = ctx.preds[seq]
    tp = getattr(p, kind)
    sched = p.sched_arr if kind == "arr" else p.sched_dep
    if run.status == "CANCELLED":
        pos = "Cancelled"
    elif last_i < 0:
        pos = f"Not started (leaves {ctx.names[ctx.plan[0].seq]} {hhmm(ctx.plan[0].sched_dep)})"
    else:
        s = ctx.plan[last_i]
        pos = (f"Left {ctx.names[s.seq]}" if last_kind == "dep" else f"At {ctx.names[s.seq]}")
        if last_i == len(ctx.plan) - 1:
            pos = f"Arrived at {ctx.names[s.seq]}"
    last_delay = None
    if last_i >= 0:
        s = ctx.plan[last_i]
        f = ctx.facts[s.seq]
        v = f.actual_dep if last_kind == "dep" else f.actual_arr
        sv = s.sched_dep if last_kind == "dep" else s.sched_arr
        last_delay = round(minutes(sv, v))
    return {
        "run_id": run.id, "number": run.train_number, "name": run.train.name, "status": run.status,
        "from": ctx.names[ctx.plan[0].seq], "to": ctx.names[ctx.plan[-1].seq], "position": pos,
        "last_delay_min": last_delay, "station": ctx.names[seq], "kind": kind,
        "scheduled": iso(sched), "likely": iso(tp.value), "source": tp.source.value if tp.source else None,
        "delay_min": round(minutes(sched, tp.value)) if (sched and tp.value) else None,
        "clock_adjusted": tp.clock_adjusted,
        "stops": [{"seq": s.seq, "name": ctx.names[s.seq], "code": s.station_code,
                   "sched_arr": iso(s.sched_arr), "sched_dep": iso(s.sched_dep),
                   "arr": iso(ctx.preds[s.seq].arr.value), "dep": iso(ctx.preds[s.seq].dep.value),
                   "arr_actual": (ctx.facts.get(s.seq) or StopFacts()).actual_arr is not None,
                   "dep_actual": (ctx.facts.get(s.seq) or StopFacts()).actual_dep is not None,
                   "pushed": ctx.preds[s.seq].arr.clock_adjusted} for s in ctx.plan],
    }


# ───────────────────────────── alternatives ─────────────────────────────

def candidate_runs(db: Session, j: ProtectedJourney) -> list[TrainRun]:
    sc = scenario_of(db, j)
    if sc is not None:
        ids = json.loads(sc.runs or "[]")
        return [r for r in db.execute(select(TrainRun).where(TrainRun.id.in_(ids))).scalars()]
    q = select(TrainRun).where(TrainRun.status.notin_(("ARCHIVED",)))
    q = q.where(TrainRun.sandbox_code == j.sandbox_code) if j.sandbox_code else q.where(TrainRun.sandbox_code.is_(None))
    q = q.where(or_(TrainRun.scenario.is_(None), ~(TrainRun.scenario.like("lab:%") | TrainRun.scenario.like("guide:%")
                                                     | TrainRun.scenario.like("fog:%") | (TrainRun.scenario == "history"))))
    return list(db.execute(q).scalars())


def options_for(db: Session, j: ProtectedJourney, now: datetime, t1_sched_arr: datetime, region: set[str],
                ctxs: dict[int, RunCtx]) -> tuple[list[ServiceOption], datetime | None]:
    out, original_dest = [], None
    for run in candidate_runs(db, j):
        if run.id == j.t1_run_id:
            continue
        stops = route_stops(db, run.train_number)
        d = seq_of(stops, j.interchange_code, "dep")
        dest = next((s.seq for s in stops if s.station_code == j.destination_code and d is not None
                     and s.seq > d and s.arr_offset_min is not None), None)
        if d is None or dest is None:
            continue
        sched_dep = aware(run.scheduled_start) + timedelta(minutes=next(s.dep_offset_min for s in stops if s.seq == d))
        if not (t1_sched_arr - timedelta(hours=2) <= sched_dep <= t1_sched_arr + timedelta(hours=24)):
            continue
        ctx = ctxs.get(run.id) or load(db, run, now)
        ctxs[run.id] = ctx
        lg = leg(ctx, d, "dep", f"{j.public_id}:run{run.id}", region)
        dest_p = ctx.preds[dest]
        if run.id == (j.original_t2_run_id or j.t2_run_id):
            original_dest = dest_p.sched_arr
        out.append(ServiceOption(run.id, run.train_number, run.train.name, lg, dest_p.arr.value, dest_p.sched_arr,
                                 is_current=run.id == j.t2_run_id,
                                 departed=(ctx.facts.get(d) or StopFacts()).actual_dep is not None))
    return out, original_dest


# ───────────────────────────── evaluation ─────────────────────────────

def _profile(db: Session, code: str) -> StationProfile | None:
    p = db.get(StationTransferProfile, code)
    if p is None:
        return None
    return StationProfile(code, p.transfer_min, p.lo_min, p.hi_min, p.source, p.verified, not p.verified)


def _snapshot(s: dict | None) -> Snapshot | None:
    if not s:
        return None
    s = dict(s)
    s["deadline"] = datetime.fromisoformat(s["deadline"]) if s.get("deadline") else None
    s["unavailable_ids"] = tuple(s.get("unavailable_ids") or ())
    return Snapshot(**s)


def _input_hash(db: Session, j: ProtectedJourney, now: datetime, runs: list[int], fog: float) -> str:
    from .models import RunEvent
    ev = db.execute(select(func.max(RunEvent.id), func.count(RunEvent.id))
                    .where(RunEvent.run_id.in_(runs))).one()
    statuses = db.execute(select(TrainRun.id, TrainRun.status).where(TrainRun.id.in_(runs))).all()
    raw = json.dumps([now.replace(second=0, microsecond=0).isoformat(), list(ev), sorted(map(list, statuses)), fog,
                      j.t2_run_id, j.arr_platform, j.dep_platform, j.transfer_preset, j.walking_min, j.buffer_min,
                      iso(j.home_by), j.journey_status, j.connection_outcome], default=str)
    return hash_key(raw)


def evaluate(db: Session, j: ProtectedJourney, real_now: datetime | None = None, force: bool = False,
             cfg: FogConfig = CFG) -> dict:
    real_now = aware(real_now) or utcnow()
    sc = scenario_of(db, j)
    now = journey_clock(db, j, real_now)
    region = set(json.loads(sc.fog_region or "[]")) if sc else set()
    intensity = sc.fog_intensity if sc else 0.0
    member = json.loads(sc.runs) if sc else [j.t1_run_id, j.t2_run_id]
    h = _input_hash(db, j, now, member, intensity)
    if not force and h == j.input_hash and j.view_cache:
        view = json.loads(j.view_cache)
        view["alerts_unread"] = unread_count(db, [j.id])
        return view

    t1run, t2run = get_run(db, j.t1_run_id), get_run(db, j.t2_run_id)
    ctx1, ctx2 = load(db, t1run, now), load(db, t2run, now)
    a_seq = seq_of(ctx1.stops, j.interchange_code, "arr")
    d_seq = seq_of(ctx2.stops, j.interchange_code, "dep")
    if a_seq is None or d_seq is None:
        raise HTTPException(422, "These trains don't connect at that station.")
    l1 = leg(ctx1, a_seq, "arr", f"{j.public_id}:t1", region, fog_intensity=intensity)
    l2 = leg(ctx2, d_seq, "dep", f"{j.public_id}:run{t2run.id}", region, fog_intensity=intensity)
    inter = db.get(Station, j.interchange_code)
    dest = db.get(Station, j.destination_code)
    transfer = estimate_transfer(_profile(db, j.interchange_code), j.arr_platform, j.dep_platform,
                                 j.transfer_preset, j.walking_min, cfg)
    n1, n2 = f"{t1run.train_number} {t1run.train.name}", f"{t2run.train_number} {t2run.train.name}"
    names = {"t1": n1, "t2": n2, "interchange": inter.name, "t1_next": l1.next_obs_station, "fmt": hhmm}
    prev_level = j.risk_level if j.risk_level not in (None, "UNKNOWN") else None
    conn = assess_connection(l1, l2, transfer, j.buffer_min, now, cfg, journey_key=j.public_id,
                             fog_intensity=intensity, previous_level=prev_level, names=names)
    fog = assess_fog(l1, l2, now, cfg, intensity, previous_fog_mode=j.fog_mode,
                     platform_known=bool(j.arr_platform and j.dep_platform), names=names, fmt=hhmm)
    ctxs = {t1run.id: ctx1, t2run.id: ctx2}
    options, original_dest = options_for(db, j, now, ctx1.plan[[s.seq for s in ctx1.plan].index(a_seq)].sched_arr,
                                         region, ctxs)
    if conn.a1:
        plan = evaluate_plan_b(conn.a1, conn.tr, j.buffer_min, options, now, cfg,
                               fog=fog_draws(j.public_id, cfg.samples, cfg.seed), fog_intensity=intensity,
                               arrival_p50=conn.arr_p50, original_dest_sched=original_dest,
                               previous_recommended=j.recommended_alt_run_id, timetable_complete=True, fmt=hhmm)
    else:
        from .engine.alternatives import PlanBResult
        plan = PlanBResult([], None, False, None, None, None, None, True,
                           "Plan B needs a predicted arrival for Train 1.")
    decision = decide(conn, plan, l1, now, j.buffer_min, cfg, t2_departed=l2.actual is not None, fmt=hhmm)

    # ── outcome evidence ──
    if j.connection_outcome not in ("SWITCHED",):
        if conn.evidence_outcome == "MISSED_CONFIRMED":
            j.connection_outcome = "MISSED_CONFIRMED"
        elif conn.evidence_outcome == "LIKELY_MADE":
            j.connection_outcome = "LIKELY_MADE"
            if j.journey_status in ACTIVE:
                j.journey_status = "COMPLETED"
                activity(db, j, "COMPLETED", "Both trains reported at the interchange with enough time to change. "
                                            "Monitoring finished.", now)

    rec = next((o for o in plan.options if o.run_id == plan.recommended_id), None)
    home_by_view = None
    if j.home_by:
        home_by_view = {"target": iso(j.home_by),
                        "likely_ok": bool(plan.home_p50 and plan.home_p50 <= aware(j.home_by)),
                        "safe_ok": bool(plan.home_p90 and plan.home_p90 <= aware(j.home_by))}

    snap = Snapshot(decision.action, decision.wait_or_act, conn.risk_level, conn.p_miss, fog.fog_mode,
                    fog.data_confidence, plan.recommended_id, decision.deadline, l2.cancelled, conn.evidence_outcome,
                    tuple(o.run_id for o in plan.options if not o.feasible and o.reason in ("Cancelled", "Already left")))
    created = []
    if j.journey_status == "MONITORING":
        created = _store_alerts(db, j, snap, now, conn, fog, plan, decision, transfer, names, inter.name, n2, rec, cfg)
        j.snapshot = json.dumps(_ser(asdict(snap)))
    _store_assessment(db, j, now, conn, fog, decision, plan)

    j.risk_level, j.p_miss, j.fog_mode = conn.risk_level, conn.p_miss, fog.fog_mode
    j.data_confidence, j.decision_state = fog.data_confidence, decision.state
    j.wait_or_act, j.recommended_action = decision.wait_or_act, decision.action
    j.recommended_alt_run_id = plan.recommended_id
    j.last_evaluated_at = real_now
    view = {
        "id": j.public_id, "label": j.label, "journey_status": j.journey_status,
        "connection_outcome": j.connection_outcome, "now": iso(now), "evaluated_at": iso(real_now),
        "scenario": None if sc is None else {"id": sc.id, "kind": sc.kind, "title": sc.title,
                                             "fog_intensity": sc.fog_intensity, "fog_region": sorted(region),
                                             "step": sc.step},
        "interchange": {"code": inter.code, "name": inter.name},
        "destination": {"code": dest.code, "name": dest.name},
        "t1": train_card(ctx1, a_seq, "arr"), "t2": train_card(ctx2, d_seq, "dep"),
        "switched": j.original_t2_run_id is not None,
        "settings": {"arr_platform": j.arr_platform, "dep_platform": j.dep_platform,
                     "transfer_preset": j.transfer_preset, "walking_min": j.walking_min,
                     "buffer_min": j.buffer_min, "home_by": iso(j.home_by)},
        "presets": {k: v[1] for k, v in cfg.presets.items()},
        "connection": {**_ser(conn), "risk_label": RISK_LABEL.get(conn.risk_level, conn.risk_level)},
        "transfer": _ser(transfer),
        "fog": {**_ser(fog), "classification_label": CLASS_LABEL[fog.classification]},
        "plan_b": _ser(plan),
        "decision": _ser(decision),
        "home_by": home_by_view,
        "new_alerts": [a["title"] for a in created],
        "legs": {"t1": _ser(replace(l1)), "t2": _ser(replace(l2))},
        "model_note": "Probabilities come from a seeded simulation model (1,000 scenarios) using learned history "
                      "where available. They are estimates, not validated real-world accuracy.",
    }
    j.view_cache = json.dumps(view, default=str)
    j.input_hash = h
    db.commit()
    if created:                      # new push alerts go out by SMS / email; failures are recorded, never raised
        from . import notify
        try:
            view["deliveries"] = notify.deliver_pending(db, j)
        except Exception:  # noqa: BLE001
            db.rollback()
    view["alerts_unread"] = unread_count(db, [j.id])
    return view


def _store_alerts(db, j, snap, now, conn, fog, plan, decision, transfer, names, inter_name, t2_label, rec, cfg):
    prev = _snapshot(json.loads(j.snapshot)) if j.snapshot else None
    budget = conn.delay_budget_min
    if budget is None:
        budget_line = ""
    elif budget >= 0:
        budget_line = f"Delay budget: Train 1 can lose about {round(budget)} more min before this becomes At risk."
    else:
        budget_line = f"Over the safe limit by about {round(-budget)} min."
    conn_text = (f"{names['t1']} is expected at {inter_name} around {hhmm(conn.arr_p50)}; "
                 f"{t2_label} leaves around {hhmm(conn.dep_p50)}." if conn.arr_p50 else "")
    rec_label = f"{rec.number} {rec.name}" if rec else None
    prev_rec = None
    if prev and prev.recommended_id:
        r = db.get(TrainRun, prev.recommended_id)
        prev_rec = f"{r.train_number} {r.train.name}" if r else None
    ctx = Context(decision.action_text, conn_text, fog.explanation,
                  f"Data confidence {fog.data_confidence}/100.", plan.explanation, budget_line, inter_name,
                  t2_label, rec_label, prev_rec)
    recent = [(a.type, a.action, aware(a.journey_time)) for a in db.execute(
        select(JourneyAlert).where(JourneyAlert.journey_id == j.id, JourneyAlert.push.is_(True),
                                   JourneyAlert.journey_time >= now - timedelta(minutes=cfg.cooldown_min))).scalars()]
    created = []
    for it in plan_alerts(prev, snap, now, j.public_id, ctx, cfg, recent):
        if db.execute(select(JourneyAlert.id).where(JourneyAlert.idempotency_key == it.key)).first():
            continue
        sp = db.begin_nested()
        try:
            db.add(JourneyAlert(journey_id=j.id, type=it.type, severity=it.severity, title=it.title,
                                message=it.message, action=snap.action, push=it.push, idempotency_key=it.key,
                                journey_time=now, created_at=utcnow()))
            db.flush()
            sp.commit()
            created.append({"type": it.type, "title": it.title, "push": it.push})
        except IntegrityError:
            sp.rollback()
    return created


def _store_assessment(db, j, now, conn, fog, decision, plan) -> None:
    last = db.execute(select(ConnectionAssessment).where(ConnectionAssessment.journey_id == j.id)
                      .order_by(ConnectionAssessment.id.desc()).limit(1)).scalar_one_or_none()
    p20 = None if conn.p_miss is None else round(conn.p_miss * 20)
    sig = (conn.risk_level, decision.action, decision.wait_or_act, fog.fog_mode, plan.recommended_id, p20,
           j.connection_outcome)
    if last is not None:
        lp = None if last.p_miss is None else round(last.p_miss * 20)
        old = (last.risk_level, last.action, last.wait_or_act, last.fog_mode, last.recommended_alt_run_id, lp,
               (last.summary or "").split("|", 1)[0])
        if old == sig:
            return
    db.add(ConnectionAssessment(
        journey_id=j.id, journey_time=now, p_miss=conn.p_miss, risk_level=conn.risk_level, margin_min=conn.margin_min,
        delay_budget_min=conn.delay_budget_min, data_confidence=fog.data_confidence, fog_mode=fog.fog_mode,
        action=decision.action, wait_or_act=decision.wait_or_act, decision_deadline=decision.deadline,
        recommended_alt_run_id=plan.recommended_id, arr_p50=conn.arr_p50, dep_p50=conn.dep_p50,
        home_p90=plan.home_p90, summary=f"{j.connection_outcome}|{decision.action_text}", created_at=utcnow()))


# ───────────────────────────── ownership, lists, activity ─────────────────────────────

def owner_clause(user: User | None, guest_key: str | None):
    if user is not None:
        return ProtectedJourney.user_id == user.id
    if guest_key:
        return ProtectedJourney.guest_key_hash == hash_key(guest_key)
    return None


def get_journey(db: Session, public_id: str, user: User | None, guest_key: str | None) -> ProtectedJourney:
    j = db.execute(select(ProtectedJourney).where(ProtectedJourney.public_id == public_id)).scalar_one_or_none()
    if j is None:
        raise HTTPException(404, "Journey not found.")
    mine = (user is not None and j.user_id == user.id) or (
        guest_key and j.guest_key_hash and j.guest_key_hash == hash_key(guest_key))
    if not mine:
        raise HTTPException(404, "Journey not found.")
    return j


def my_journeys(db: Session, user: User | None, guest_key: str | None, sandbox: str | None) -> list[ProtectedJourney]:
    clause = owner_clause(user, guest_key)
    if clause is None:
        return []
    q = select(ProtectedJourney).where(clause).order_by(ProtectedJourney.id.desc())
    if sandbox:
        q = q.where(or_(ProtectedJourney.sandbox_code == sandbox, ProtectedJourney.sandbox_code.is_(None)))
    return list(db.execute(q).scalars())


def unread_count(db: Session, journey_ids: list[int]) -> int:
    if not journey_ids:
        return 0
    return db.execute(select(func.count(JourneyAlert.id)).where(JourneyAlert.journey_id.in_(journey_ids),
                                                               JourneyAlert.read_at.is_(None),
                                                               JourneyAlert.push.is_(True))).scalar() or 0


def activity(db: Session, j: ProtectedJourney, kind: str, text: str, at_: datetime | None) -> None:
    db.add(JourneyActivity(journey_id=j.id, kind=kind, text=text, journey_time=at_, created_at=utcnow()))


def create_journey(db: Session, *, user: User | None, guest_key: str | None, sandbox: str | None,
                   t1_run_id: int, t2_run_id: int, interchange: str, destination: str,
                   arr_platform: str | None = None, dep_platform: str | None = None, transfer_preset: str = "LIGHT",
                   walking_min: float | None = None, buffer_min: float = 10.0, home_by: datetime | None = None,
                   scenario_id: int | None = None, label: str = "") -> ProtectedJourney:
    if user is None and not guest_key:
        raise HTTPException(401, "Sign in or continue as a guest to protect a journey.")
    t1, t2 = get_run(db, t1_run_id), get_run(db, t2_run_id)
    if t1.id == t2.id:
        raise HTTPException(422, "Choose two different trains.")
    s1, s2 = route_stops(db, t1.train_number), route_stops(db, t2.train_number)
    a, d = seq_of(s1, interchange, "arr"), seq_of(s2, interchange, "dep")
    if a is None:
        raise HTTPException(422, f"{t1.train_number} doesn't arrive at {interchange}.")
    if d is None:
        raise HTTPException(422, f"{t2.train_number} doesn't leave from {interchange}.")
    if not any(s.station_code == destination and s.seq > d for s in s2):
        raise HTTPException(422, f"{t2.train_number} doesn't go on to {destination} after {interchange}.")
    if transfer_preset not in CFG.presets:
        raise HTTPException(422, "Unknown transfer preset.")
    if not (0 <= buffer_min <= 120):
        raise HTTPException(422, "Safety buffer must be between 0 and 120 minutes.")
    if walking_min is not None and not (1 <= walking_min <= 90):
        raise HTTPException(422, "Walking time must be between 1 and 90 minutes.")
    j = ProtectedJourney(public_id=secrets.token_urlsafe(12), user_id=user.id if user else None,
                         guest_key_hash=None if user else hash_key(guest_key), sandbox_code=sandbox,
                         scenario_id=scenario_id, t1_run_id=t1.id, t2_run_id=t2.id, interchange_code=interchange,
                         destination_code=destination, arr_platform=(arr_platform or None),
                         dep_platform=(dep_platform or None), transfer_preset=transfer_preset,
                         walking_min=walking_min, buffer_min=buffer_min, home_by=home_by,
                         label=label or f"{t1.train_number} → {t2.train_number} at {interchange}",
                         created_at=utcnow(), updated_at=utcnow())
    db.add(j)
    db.flush()
    activity(db, j, "CREATED", f"Started protecting the connection {t1.train_number} → {t2.train_number} "
                               f"at {interchange}.", journey_clock(db, j))
    db.commit()
    return j


def candidates(db: Session, sandbox: str | None) -> list[dict]:
    """Connections a passenger could protect right now: Train 1 arriving somewhere Train 2 leaves from
    later (within 6 hours of the timetable), with the stations Train 2 goes on to."""
    q = select(TrainRun).where(TrainRun.status.notin_(("ARCHIVED", "COMPLETED")))
    q = q.where(TrainRun.sandbox_code == sandbox) if sandbox else q.where(TrainRun.sandbox_code.is_(None))
    q = q.where(or_(TrainRun.scenario.is_(None), ~(TrainRun.scenario.like("lab:%") | TrainRun.scenario.like("guide:%")
                                                     | TrainRun.scenario.like("fog:%"))))
    runs = list(db.execute(q).scalars())
    stops = {r.id: route_stops(db, r.train_number) for r in runs}
    out = []
    for r1 in runs:
        start1 = aware(r1.scheduled_start)
        for s in stops[r1.id][1:]:
            arr = start1 + timedelta(minutes=s.arr_offset_min)
            for r2 in runs:
                if r2.id == r1.id:
                    continue
                s2 = next((x for x in stops[r2.id] if x.station_code == s.station_code and x.dep_offset_min is not None), None)
                if s2 is None:
                    continue
                dep = aware(r2.scheduled_start) + timedelta(minutes=s2.dep_offset_min)
                if not (timedelta(minutes=10) <= dep - arr <= timedelta(hours=6)):
                    continue
                dests = [{"code": x.station_code, "name": x.station.name} for x in stops[r2.id] if x.seq > s2.seq]
                out.append({"t1": {"run_id": r1.id, "number": r1.train_number, "name": r1.train.name,
                                   "arrives": iso(arr)},
                            "t2": {"run_id": r2.id, "number": r2.train_number, "name": r2.train.name,
                                   "leaves": iso(dep)},
                            "interchange": {"code": s.station_code, "name": s.station.name},
                            "scheduled_gap_min": round((dep - arr).total_seconds() / 60), "destinations": dests})
    return sorted(out, key=lambda c: (c["t1"]["arrives"], c["scheduled_gap_min"]))


# ───────────────────────────── timeline, share ─────────────────────────────

def timeline(db: Session, j: ProtectedJourney) -> list[dict]:
    now = journey_clock(db, j)
    items = []
    for a in db.execute(select(ConnectionAssessment).where(ConnectionAssessment.journey_id == j.id)).scalars():
        items.append({"at": iso(a.journey_time), "type": "ASSESSMENT", "risk_level": a.risk_level,
                      "risk_label": RISK_LABEL.get(a.risk_level, a.risk_level), "p_miss": a.p_miss,
                      "fog_mode": a.fog_mode, "data_confidence": a.data_confidence, "action": a.action,
                      "wait_or_act": a.wait_or_act, "deadline": iso(a.decision_deadline),
                      "arr_p50": iso(a.arr_p50), "dep_p50": iso(a.dep_p50), "delay_budget_min": a.delay_budget_min,
                      "text": (a.summary or "").split("|", 1)[-1]})
    for al in db.execute(select(JourneyAlert).where(JourneyAlert.journey_id == j.id)).scalars():
        items.append({"at": iso(al.journey_time), "type": "ALERT", "alert_type": al.type, "severity": al.severity,
                      "title": al.title, "text": al.message, "push": al.push})
    from . import notify
    alert_time = {al.id: al.journey_time for al in db.execute(
        select(JourneyAlert).where(JourneyAlert.journey_id == j.id)).scalars()}
    for d, c in notify.deliveries(db, [j.id]):
        how = "SMS" if d.channel == "SMS" else "Email"
        via = "Amazon SNS" if d.provider == "sns" else "local log, not sent"
        verb = {"SENT": "sent" if d.provider == "sns" else "logged", "FAILED": "failed", "SKIPPED": "skipped"}[d.status]
        items.append({"at": iso(alert_time.get(d.alert_id) or d.created_at), "type": "DELIVERY", "status": d.status,
                      "text": f"{how} {verb} to {c.masked} ({via})" + (f": {d.detail}" if d.detail else "")
                              + (" · test message" if d.alert_id is None else "")})
    for ac in db.execute(select(JourneyActivity).where(JourneyActivity.journey_id == j.id)).scalars():
        items.append({"at": iso(ac.journey_time or ac.created_at), "type": "ACTIVITY", "kind": ac.kind, "text": ac.text})
    for rid, label in ((j.t1_run_id, "Train 1"), (j.t2_run_id, "Train 2")):
        run = get_run(db, rid)
        names = {s.seq: s.station.name for s in route_stops(db, run.train_number)}
        from .services import run_events
        for e in run_events(db, rid):
            if aware(e.created_at) > now:
                continue
            what = {"ACTUAL": ("Arrived at" if e.kind == "arr" else "Left"),
                    "OVERRIDE": "Crew estimate for", "CONFIRM": "Crew confirmed"}[e.event_type]
            text = f"{run.train_number}: {what} {names.get(e.stop_seq)} {hhmm(e.value_time)}"
            if e.supersedes_event_id:
                text += " (correction)"
            if e.reason:
                text += f" · {e.reason}"
            items.append({"at": iso(e.created_at), "type": "REPORT", "train": label, "text": text})
    return sorted(items, key=lambda x: x["at"] or "")


def create_share(db: Session, j: ProtectedJourney, hours: int = 24) -> str:
    token = secrets.token_urlsafe(18)
    db.add(JourneyShareLink(journey_id=j.id, token_hash=hash_key(token), expires_at=utcnow() + timedelta(hours=hours),
                            created_at=utcnow()))
    activity(db, j, "SHARED", f"Created a read-only link for family (valid {hours} h).", journey_clock(db, j))
    db.commit()
    return token


def revoke_shares(db: Session, j: ProtectedJourney) -> int:
    n = 0
    for s in db.execute(select(JourneyShareLink).where(JourneyShareLink.journey_id == j.id,
                                                       JourneyShareLink.revoked_at.is_(None))).scalars():
        s.revoked_at = utcnow()
        n += 1
    activity(db, j, "SHARE_REVOKED", "Revoked the family link.", journey_clock(db, j))
    db.commit()
    return n


def shared_view(db: Session, token: str) -> dict:
    link = db.execute(select(JourneyShareLink).where(JourneyShareLink.token_hash == hash_key(token))).scalar_one_or_none()
    if link is None or link.revoked_at is not None or aware(link.expires_at) < utcnow():
        raise HTTPException(404, "This link has expired or was revoked.")
    j = db.get(ProtectedJourney, link.journey_id)
    v = evaluate(db, j)
    rec = next((o for o in v["plan_b"]["options"] if o["run_id"] == v["plan_b"]["recommended_id"]), None)
    # Family see the essentials only: no account, settings, platform or alert details.
    return {"label": v["label"], "now": v["now"], "journey_status": v["journey_status"],
            "connection_outcome": v["connection_outcome"], "interchange": v["interchange"],
            "destination": v["destination"],
            "t1": {k: v["t1"][k] for k in ("number", "name", "position", "likely", "scheduled", "delay_min")},
            "t2": {k: v["t2"][k] for k in ("number", "name", "position", "likely", "scheduled", "delay_min")},
            "risk_level": v["connection"]["risk_level"], "risk_label": v["connection"]["risk_label"],
            "p_miss": v["connection"]["p_miss"], "fog_mode": v["fog"]["fog_mode"],
            "data_confidence": v["fog"]["data_confidence"],
            "home_p50": v["plan_b"]["home_p50"], "home_p90": v["plan_b"]["home_p90"],
            "plan_b": None if rec is None else {"number": rec["number"], "name": rec["name"],
                                                "dep_p50": rec["dep_p50"], "dest_p50": rec["dest_p50"]},
            "summary": v["decision"]["explanation"], "model_note": v["model_note"]}
