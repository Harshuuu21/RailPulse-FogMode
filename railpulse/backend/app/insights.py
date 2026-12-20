"""The maths, open for inspection: a what-if calculator, the learned figures, and how accurate each
forecasting method has been on past journeys. Read-only, nothing is written."""
from __future__ import annotations

from datetime import datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .db import utcnow
from .engine import StopFacts, backtest, explain, fastest_only, learn, recompute, with_learned
from .models import Train, TrainRun
from .services import IST, past_journeys, plan_for, route_stops

MIN = timedelta(minutes=1)


def trains(db: Session) -> list[dict]:
    out = []
    for t in db.execute(select(Train).options(selectinload(Train.stops)).order_by(Train.number)).scalars():
        stops = route_stops(db, t.number)
        out.append({"number": t.number, "name": t.name, "from": stops[0].station.name, "to": stops[-1].station.name,
                    "hours": round((stops[-1].arr_offset_min or 0) / 60, 1),
                    "stops": [{"seq": s.seq, "code": s.station_code, "name": s.station.name,
                               "is_commercial": s.is_commercial} for s in stops]})
    return out


def _nominal_start() -> datetime:
    today = utcnow().astimezone(IST).date()
    return datetime.combine(today, time(6, 0), tzinfo=IST)


def whatif(db: Session, number: str, seq: int, kind: str, delay: int) -> dict:
    """If the train is `delay` minutes late at one station (on time before it), what happens later?
    Returns the likely and best-case times at every station, with the working for each step."""
    stops = route_stops(db, number)
    if not stops:
        raise HTTPException(404, "Train not found.")
    if not any(s.seq == seq for s in stops):
        raise HTTPException(422, "That station is not on this train's route.")
    if kind == "arr" and seq == stops[0].seq:
        kind = "dep"
    if kind == "dep" and seq == stops[-1].seq:
        kind = "arr"
    if not -60 <= delay <= 600:
        raise HTTPException(422, "Choose a delay between 60 min early and 600 min late.")
    run = TrainRun(train_number=number, scheduled_start=_nominal_start())
    base = plan_for(run, stops)
    learned = learn(past_journeys(db, number, stops))
    likely_plan, best_plan = with_learned(base, learned), fastest_only(base)

    facts: dict[int, StopFacts] = {}
    for p in base:
        if p.seq > seq:
            break
        f = facts.setdefault(p.seq, StopFacts())
        if p.sched_arr is not None:
            f.actual_arr = p.sched_arr + (delay * MIN if (p.seq == seq and kind == "arr") else timedelta(0))
        if p.sched_dep is not None and not (p.seq == seq and kind == "arr"):
            f.actual_dep = p.sched_dep + (delay * MIN if (p.seq == seq and kind == "dep") else timedelta(0))
    likely, best = recompute(likely_plan, facts, None), recompute(best_plan, facts, None)
    names = {s.seq: s.station.name for s in stops}
    why_l, why_b = explain(likely_plan, likely, names), explain(best_plan, best, names)
    by_l, by_b = {p.seq: p for p in likely}, {p.seq: p for p in best}

    def tp(p, side):
        t = getattr(p, side)
        return {"value": t.value.isoformat() if t.value else None,
                "delay_min": getattr(p, f"{side}_delay_min"), "source": t.source.value if t.source else None}

    rows = []
    for s, pl in zip(stops, likely_plan):
        rows.append({
            "seq": s.seq, "code": s.station_code, "name": s.station.name, "is_commercial": s.is_commercial,
            "sched_arr": pl.sched_arr.isoformat() if pl.sched_arr else None,
            "sched_dep": pl.sched_dep.isoformat() if pl.sched_dep else None,
            "likely": {"arr": tp(by_l[s.seq], "arr"), "dep": tp(by_l[s.seq], "dep")},
            "best": {"arr": tp(by_b[s.seq], "arr"), "dep": tp(by_b[s.seq], "dep")},
            "why": why_l[s.seq], "why_best": why_b[s.seq],
            "fastest_run_min": pl.min_run_min, "typical_run_min": pl.typical_run_min,
            "shortest_halt_min": pl.min_halt_min, "typical_halt_min": pl.typical_halt_min,
        })
    return {"train": number, "seq": seq, "kind": kind, "delay": delay, "stops": rows}


def insights(db: Session, number: str) -> dict:
    """The figures behind the forecast, and a backtest: how far off each method was on past journeys."""
    stops = route_stops(db, number)
    if not stops:
        raise HTTPException(404, "Train not found.")
    journeys = past_journeys(db, number, stops)
    learned = learn(journeys)
    sections, halts = [], []
    for prev, s in zip(stops, stops[1:]):
        k = learned.get(s.seq)
        sched = s.arr_offset_min - prev.dep_offset_min
        sections.append({"from": prev.station.name, "to": s.station.name, "to_code": s.station_code,
                         "scheduled_min": sched, "fastest_min": s.min_run_min,
                         "typical_min": k.run.typical_min if k else None, "samples": k.run.samples if k else 0})
        if s.arr_offset_min is not None and s.dep_offset_min is not None:
            halts.append({"station": s.station.name, "code": s.station_code, "is_commercial": s.is_commercial,
                          "scheduled_min": s.dep_offset_min - s.arr_offset_min, "shortest_min": s.min_halt_min,
                          "typical_min": k.halt.typical_min if k else None, "samples": k.halt.samples if k else 0})
    return {"train": number, "journeys": len(journeys), "sections": sections, "halts": halts,
            "backtest": backtest(journeys)}
