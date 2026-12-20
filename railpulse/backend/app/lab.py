"""Test lab: every case the product handles, as a one-click journey with a self-check.

Each case builds a real journey in the reviewer's private demo (through the same validated path a
crew uses), then checks the result. The checks recompute the numbers independently, from the
published rule and the timetable figures shown on screen, and compare them with what the engine
produced. "Run every case" on the Test lab page runs them all on the live system.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .clock import set_clock
from .db import aware, utcnow
from .deps import ensure_same_sandbox
from .models import ACTUAL, CONFIRM, OVERRIDE, PASSENGER, RunEvent, TrainRun, User
from .security import current_user, ensure_can_operate
from .seed import new_run, operator_for, record
from .services import apply_event, hhmm, plan_for, route_stops, run_view

MIN = timedelta(minutes=1)


# ───────────────────────────── helpers for checks ─────────────────────────────

def st(view: dict, code: str) -> dict:
    return next(s for s in view["stops"] if s["code"] == code)


def spare_run(s: dict, best: bool = False) -> int:
    sec = s["section"] or {}
    if not best and sec.get("likely_slack_min") is not None:
        return sec["likely_slack_min"]
    return s["run_slack_min"] or 0


def spare_halt(s: dict, best: bool = False) -> int:
    h = s["halt"] or {}
    if not best and h.get("likely_slack_min") is not None:
        return h["likely_slack_min"]
    return s["halt_slack_min"] or 0


def next_arr(prev_dep_late: int, s: dict, best: bool = False) -> int:
    """The published rule, written out again independently of the engine."""
    return prev_dep_late if prev_dep_late <= 0 else max(0, prev_dep_late - spare_run(s, best))


def next_dep(arr_late: int, s: dict, best: bool = False) -> int:
    if arr_late > 0:
        return max(0, arr_late - spare_halt(s, best))
    return 0 if s["is_commercial"] else arr_late


def check(label: str, expected, actual, working: str = "", ok: bool | None = None) -> dict:
    return {"label": label, "expected": expected, "actual": actual,
            "ok": (expected == actual) if ok is None else ok, "working": working}


def _delay(point: dict, best: bool) -> int:
    return point["best_delay_min"] if (best and point["best"]) else point["delay_min"]


def chain_checks(view: dict, from_code: str, best: bool = False) -> list[dict]:
    """Recompute every calculated time from `from_code` onwards with the published rule, written out
    independently of the engine, and compare. Reported and crew-estimated times are inputs, not checked."""
    out = []
    stops = view["stops"]
    i0 = next(i for i, s in enumerate(stops) if s["code"] == from_code)
    tag = " (best case)" if best else ""
    for i in range(i0, len(stops)):
        s = stops[i]
        if i > i0 and s["arr"]["source"] in ("SYSTEM", "TIMETABLE") and not s["arr"]["clock_adjusted"]:
            prev = stops[i - 1]
            pd = _delay(prev["dep"], best)
            exp = next_arr(pd, s, best)
            sp = spare_run(s, best)
            out.append(check(f"{s['name']} arrival{tag}", exp, _delay(s["arr"], best),
                             f"left {prev['name']} {pd:+d} min; spare on this section {sp} min → "
                             f"max(0, {pd} − {sp}) = {exp:+d}" if pd > 0 else
                             f"left {prev['name']} {pd:+d} min: nothing to win back → {exp:+d}"))
        if s["sched_dep"] and i > 0 and s["dep"]["source"] in ("SYSTEM", "TIMETABLE") and not s["dep"]["clock_adjusted"]:
            ad = _delay(s["arr"], best)
            exp_d = next_dep(ad, s, best)
            sp = spare_halt(s, best)
            why = (f"arrives {ad:+d}; spare in the halt {sp} min → max(0, {ad} − {sp}) = {exp_d:+d}" if ad > 0 else
                   f"arrives {ad:+d}: " + ("waits for the timetable time (passengers board)" if s["is_commercial"]
                                           else "technical halt, may leave early") + f" → {exp_d:+d}")
            out.append(check(f"{s['name']} departure{tag}", exp_d, _delay(s["dep"], best), why))
    return out


def refused(fn: Callable[[], object]) -> tuple[int | None, str]:
    try:
        fn()
    except HTTPException as e:
        d = e.detail
        return e.status_code, d if isinstance(d, str) else d.get("message", str(d))
    return None, "accepted"


# ───────────────────────────── building journeys ─────────────────────────────

def sched(run: TrainRun, db: Session, seq: int, kind: str) -> datetime:
    p = next(p for p in plan_for(run, route_stops(db, run.train_number)) if p.seq == seq)
    return p.sched_arr if kind == "arr" else p.sched_dep


def at(run: TrainRun, db: Session, seq: int, kind: str, late: int = 0) -> datetime:
    return sched(run, db, seq, kind) + late * MIN


def pause_at(db: Session, run: TrainRun, t: datetime) -> None:
    set_clock(run, utcnow(), to=t, speed=0)
    run.clock_anchor_sim = aware(t).replace(microsecond=0)
    db.commit()


def fresh(db: Session, number: str, sandbox: str, case: str, start_offset_min: int) -> TrainRun:
    """A new journey for a lab case (any earlier journey of the same case in this demo is archived)."""
    for old in db.execute(select(TrainRun).where(TrainRun.sandbox_code == sandbox, TrainRun.scenario == f"lab:{case}",
                                                 TrainRun.status != "ARCHIVED")).scalars():
        old.status = "ARCHIVED"
    db.commit()
    now = utcnow().replace(second=0, microsecond=0)
    return new_run(db, number, now - start_offset_min * MIN, sandbox, f"lab:{case}", real_now=now)


def run_through(db: Session, run: TrainRun, upto_seq: int, late: int = 0) -> None:
    """Report every arrival and departure up to and including the departure from `upto_seq`."""
    for p in plan_for(run, route_stops(db, run.train_number)):
        if p.seq > upto_seq:
            break
        if p.sched_arr is not None:
            record(db, run, "arr", p.seq, p.sched_arr + late * MIN)
        if p.sched_dep is not None:
            record(db, run, "dep", p.seq, p.sched_dep + late * MIN)


# ───────────────────────────── the cases ─────────────────────────────

@dataclass
class Case:
    id: str
    group: str
    title: str
    story: str          # what happens in this journey
    look: str           # what to look at on screen
    train: str
    open: str           # "passenger" | "operator"
    focus: str | None   # station code to open the passenger view at
    build: Callable     # (db, sandbox) -> (run, ctx)
    verify: Callable    # (db, run, view, ctx) -> list[check]


def b_on_time(db, sb):
    run = fresh(db, "12722", sb, "on-time", 20)
    t = at(run, db, 1, "dep")
    record(db, run, "dep", 1, t)
    pause_at(db, run, t + 5 * MIN)
    return run, {}


def v_on_time(db, run, v, ctx):
    upcoming = [s for s in v["stops"][1:]]
    return [check("Every later time equals the timetable time", True,
                  all(s["arr"]["delay_min"] == 0 and (s["dep"]["delay_min"] in (0, None)) for s in upcoming),
                  "left on time, so there is nothing to win back and nothing to lose: 0 min everywhere"),
            check("Secunderabad arrival", 0, st(v, "SC")["arr"]["delay_min"], "on time")]


def b_absorbed(db, sb):
    run = fresh(db, "12722", sb, "absorbed", 20)
    spare = spare_run(st(run_view(db, run), "AGC"))
    late = max(1, spare)
    t = at(run, db, 1, "dep", late)
    record(db, run, "dep", 1, t)
    pause_at(db, run, t + 2 * MIN)
    return run, {"late": late, "spare": spare}


def v_absorbed(db, run, v, ctx):
    agc = st(v, "AGC")
    return [check("Agra Cantt arrival", 0, agc["arr"]["delay_min"],
                  f"left {ctx['late']} min late; Delhi → Agra: timetable {agc['section']['scheduled_min']} min, "
                  f"late trains need {agc['section']['typical_min'] or agc['section']['fastest_min']} min, "
                  f"so {ctx['spare']} min spare → max(0, {ctx['late']} − {ctx['spare']}) = 0")]


def b_partly(db, sb):
    run = fresh(db, "12722", sb, "partly", 20)
    t = at(run, db, 1, "dep", 120)
    record(db, run, "dep", 1, t)
    pause_at(db, run, t + 2 * MIN)
    return run, {}


def v_partly(db, run, v, ctx):
    delays = [s["arr"]["delay_min"] for s in v["stops"][1:]]
    return [check("Lateness never grows on its own", True, all(a >= b for a, b in zip(delays, delays[1:])),
                  " → ".join(f"{d:+d}" for d in delays))] + chain_checks(v, "NZM")


def b_later(db, sb):
    run = fresh(db, "12722", sb, "later", 320)
    run_through(db, run, 2)
    t = at(run, db, 3, "arr", 45)
    record(db, run, "arr", 3, t)
    pause_at(db, run, t + MIN)
    return run, {}


def v_later(db, run, v, ctx):
    return [check("Agra Cantt (before the delay) stays on time", 0, st(v, "AGC")["dep"]["delay_min"]),
            check("Jhansi arrival (reported)", 45, st(v, "VGLJ")["arr"]["delay_min"], "reported by the crew")] \
        + chain_checks(v, "VGLJ")


def b_likely_best(db, sb):
    run = fresh(db, "12722", sb, "likely-best", 140)
    record(db, run, "dep", 1, at(run, db, 1, "dep"))
    t = at(run, db, 2, "arr", 50)
    record(db, run, "arr", 2, t)
    pause_at(db, run, t + MIN)
    return run, {}


def v_likely_best(db, run, v, ctx):
    ngp = st(v, "NGP")["arr"]
    best = ngp["best_delay_min"] if ngp["best"] else ngp["delay_min"]
    return [check("Nagpur: likely is later than the best case", True, ngp["delay_min"] > best,
                  f"likely {ngp['delay_min']:+d} min (what late trains really won back) vs best case "
                  f"{best:+d} min (every spare minute won back)")] \
        + chain_checks(v, "AGC") + chain_checks(v, "AGC", best=True)


def b_early_commercial(db, sb):
    run = fresh(db, "12722", sb, "early-commercial", 140)
    record(db, run, "dep", 1, at(run, db, 1, "dep"))
    t = at(run, db, 2, "arr", -10)
    record(db, run, "arr", 2, t)
    pause_at(db, run, t + MIN)
    return run, {}


def v_early_commercial(db, run, v, ctx):
    agc = st(v, "AGC")
    return [check("Agra Cantt arrival (reported)", -10, agc["arr"]["delay_min"]),
            check("Agra Cantt departure waits for the timetable", 0, agc["dep"]["delay_min"],
                  "passengers board at the printed time, so an early train never leaves early"),
            check("Jhansi arrival", 0, st(v, "VGLJ")["arr"]["delay_min"])]


def b_early_technical(db, sb):
    run = fresh(db, "12859", sb, "early-technical", 1550)
    run_through(db, run, 13)
    t = at(run, db, 14, "arr", -10)
    record(db, run, "arr", 14, t)
    pause_at(db, run, t + MIN)
    return run, {}


def v_early_technical(db, run, v, ctx):
    ckp = st(v, "CKP")
    return [check("Chakradharpur is a technical halt", False, ckp["is_commercial"], "crew change, no passengers"),
            check("Chakradharpur departure leaves early", -10, ckp["dep"]["delay_min"],
                  "nobody boards here, so an early train may go early"),
            check("Tatanagar arrival stays early", -10, st(v, "TATA")["arr"]["delay_min"]),
            check("Tatanagar departure waits (passengers board)", 0, st(v, "TATA")["dep"]["delay_min"])]


def b_faster(db, sb):
    run = fresh(db, "12722", sb, "faster", 140)
    dep = at(run, db, 1, "dep")
    record(db, run, "dep", 1, dep)
    fastest = st(run_view(db, run), "AGC")["section"]["fastest_min"]
    t = dep + (fastest - 6) * MIN
    record(db, run, "arr", 2, t)
    pause_at(db, run, t + MIN)
    return run, {"fastest": fastest}


def v_faster(db, run, v, ctx):
    return [check("Flagged: faster than our fastest figure", True, st(v, "AGC")["arr"]["faster_than_model"],
                  f"ran Delhi → Agra in {ctx['fastest'] - 6} min; our fastest figure is {ctx['fastest']} min. "
                  "Accepted (it happened) and flagged so the model can learn")]


def b_estimate(db, sb):
    run = fresh(db, "12722", sb, "estimate-cascades", 160)
    run_through(db, run, 2)
    t = at(run, db, 2, "dep") + 10 * MIN
    record(db, run, "arr", 3, t, etype=OVERRIDE, value=at(run, db, 3, "arr", 60), reason="Signal failure")
    pause_at(db, run, t)
    return run, {}


def v_estimate(db, run, v, ctx):
    j = st(v, "VGLJ")
    return [check("Jhansi uses the crew estimate", "OPERATOR", j["arr"]["source"], "+60 min, reason: Signal failure"),
            check("Jhansi arrival", 60, j["arr"]["delay_min"])] + chain_checks(v, "VGLJ")


def b_too_early(db, sb):
    run = fresh(db, "12722", sb, "estimate-too-early", 330)
    run_through(db, run, 3)
    t = at(run, db, 3, "dep") + 5 * MIN
    pause_at(db, run, t)
    code, msg = refused(lambda: apply_event(db, run, operator_for(db, "12722"), OVERRIDE, "arr", 4,
                                            at(run, db, 4, "arr", -120), "Making up time", preview=True))
    return run, {"code": code, "msg": msg}


def v_too_early(db, run, v, ctx):
    return [check("Impossible estimate refused", 422, ctx["code"], ctx["msg"]),
            check("The message gives the earliest possible time", True, "earliest" in ctx["msg"], ctx["msg"])]


def b_needs_review(db, sb):
    run = fresh(db, "12951", sb, "needs-review", 200)
    run_through(db, run, 2)
    t = at(run, db, 2, "dep") + 5 * MIN
    record(db, run, "arr", 6, t, etype=OVERRIDE, value=at(run, db, 6, "arr", 5), reason="Clear run expected")
    t2 = at(run, db, 3, "arr", 90)
    record(db, run, "arr", 3, t2)
    pause_at(db, run, t2 + MIN)
    return run, {}


def v_needs_review(db, run, v, ctx):
    k = st(v, "KOTA")["arr"]
    return [check("Kota estimate flagged for review", True, k["needs_review"],
                  f"crew said {hhmm(datetime.fromisoformat(k['override_value'])) if k['override_value'] else '?'}"
                  f" (5 min late), but the train is now 90 min late at Surat: that is no longer possible"),
            check("The calculated time is shown meanwhile", "SYSTEM", k["source"],
                  f"shown: {hhmm(datetime.fromisoformat(k['value']))}; the estimate is kept, never silently erased")]


def b_kept(db, sb):
    run = fresh(db, "12951", sb, "estimate-kept", 200)
    run_through(db, run, 2)
    t = at(run, db, 2, "dep") + 5 * MIN
    record(db, run, "arr", 6, t, etype=OVERRIDE, value=at(run, db, 6, "arr", 40), reason="Speed restriction near Kota")
    run_through_from(db, run, 3, 4)
    pause_at(db, run, at(run, db, 4, "dep") + MIN)
    return run, {}


def run_through_from(db, run, first_seq, last_seq):
    for p in plan_for(run, route_stops(db, run.train_number)):
        if first_seq <= p.seq <= last_seq:
            record(db, run, "arr", p.seq, p.sched_arr)
            record(db, run, "dep", p.seq, p.sched_dep)


def v_kept(db, run, v, ctx):
    k = st(v, "KOTA")["arr"]
    return [check("Kota keeps the crew estimate", "OPERATOR", k["source"],
                  "the train is running on time, so the estimate is still possible: the crew knows something "
                  "the timetable doesn't"),
            check("Kota arrival", 40, k["delay_min"])]


def b_actual_wins(db, sb):
    run = fresh(db, "12722", sb, "actual-wins", 140)
    dep = at(run, db, 1, "dep")
    record(db, run, "dep", 1, dep)
    record(db, run, "arr", 2, dep + 30 * MIN, etype=OVERRIDE, value=at(run, db, 2, "arr", 20), reason="Slow freight ahead")
    t = at(run, db, 2, "arr", 12)
    record(db, run, "arr", 2, t)
    pause_at(db, run, t + MIN)
    return run, {}


def v_actual_wins(db, run, v, ctx):
    a = st(v, "AGC")["arr"]
    return [check("Agra Cantt shows the actual time", "ACTUAL", a["source"], "estimate was +20, actual +12"),
            check("Agra Cantt arrival", 12, a["delay_min"])]


def b_confirm(db, sb):
    run = fresh(db, "12951", sb, "confirm", 200)
    run_through(db, run, 2)
    t = at(run, db, 2, "dep") + 5 * MIN
    record(db, run, "arr", 6, t, etype=OVERRIDE, value=at(run, db, 6, "arr", 40), reason="Speed restriction near Kota")
    record(db, run, "arr", 6, t + 10 * MIN, etype=CONFIRM)
    pause_at(db, run, t + 11 * MIN)
    return run, {}


def v_confirm(db, run, v, ctx):
    k = st(v, "KOTA")["arr"]
    return [check("'Looks right' withdrew the estimate", True, k["source"] in ("SYSTEM", "TIMETABLE"),
                  f"source is now {k['source']}"),
            check("Kota arrival back to the calculated time", 0, k["delay_min"])]


def b_no_report(db, sb):
    run = fresh(db, "12722", sb, "no-report", 200)
    record(db, run, "dep", 1, at(run, db, 1, "dep"))
    t = at(run, db, 2, "arr", 40)
    pause_at(db, run, t)
    return run, {"now": t}


def v_no_report(db, run, v, ctx):
    a = st(v, "AGC")["arr"]
    return [check("Agra Cantt marked 'No update yet'", True, a["clock_adjusted"],
                  "40 min past the expected time and nobody reported it"),
            check("Agra Cantt moved to now", hhmm(ctx["now"]), hhmm(datetime.fromisoformat(a["value"])),
                  "a time that hasn't happened can't be in the past"),
            check("Later stations move with it", True, st(v, "VGLJ")["arr"]["delay_min"] > 0)]


def b_correction(db, sb):
    run = fresh(db, "12722", sb, "correction", 140)
    record(db, run, "dep", 1, at(run, db, 1, "dep"))
    t = at(run, db, 2, "arr", 8)
    record(db, run, "arr", 2, t - 20 * MIN)
    record(db, run, "arr", 2, t, reason="Typed the wrong time")
    pause_at(db, run, t + MIN)
    return run, {}


def v_correction(db, run, v, ctx):
    evs = [e for e in db.execute(select(RunEvent).where(RunEvent.run_id == run.id, RunEvent.stop_seq == 2,
                                                         RunEvent.kind == "arr")).scalars()]
    return [check("Both records are kept", 2, len(evs), "the wrong one is never erased"),
            check("The correction points to the record it replaces", evs[0].id if evs else None,
                  evs[-1].supersedes_event_id if evs else None),
            check("Agra Cantt uses the corrected time", 8, st(v, "AGC")["arr"]["delay_min"])]


def b_double_tap(db, sb):
    run = fresh(db, "12722", sb, "double-tap", 20)
    t = at(run, db, 1, "dep")
    op = operator_for(db, "12722")
    first = apply_event(db, run, op, ACTUAL, "dep", 1, t, None, client_event_id=f"lab-tap-{run.id}", now=t)
    second = apply_event(db, run, op, ACTUAL, "dep", 1, t, None, client_event_id=f"lab-tap-{run.id}", now=t)
    pause_at(db, run, t + MIN)
    return run, {"second": second}


def v_double_tap(db, run, v, ctx):
    n = len(list(db.execute(select(RunEvent).where(RunEvent.run_id == run.id)).scalars()))
    return [check("Same tap sent twice is stored once", 1, n),
            check("The second one is recognised as a duplicate", True, bool(ctx["second"].get("duplicate")))]


def b_midnight(db, sb):
    run = fresh(db, "12859", sb, "midnight", 30)
    t = at(run, db, 1, "dep", 5)
    record(db, run, "dep", 1, t)
    pause_at(db, run, t + MIN)
    return run, {}


def v_midnight(db, run, v, ctx):
    from .services import IST
    first = datetime.fromisoformat(v["stops"][0]["sched_dep"]).astimezone(IST)
    last = datetime.fromisoformat(v["stops"][-1]["sched_arr"]).astimezone(IST)
    return [check("Journey length", "31 h 0 min", f"{int((last - first).total_seconds() // 3600)} h "
                  f"{int((last - first).total_seconds() // 60 % 60)} min",
                  "times are stored as minutes after departure, so midnight needs no special case"),
            check("Crosses midnight", True, last.date() > first.date(), f"{first:%a %d %b} → {last:%a %d %b}")]


def b_order(db, sb):
    run = fresh(db, "12722", sb, "wrong-order", 140)
    t = at(run, db, 1, "dep")
    record(db, run, "dep", 1, t)
    pause_at(db, run, t + 30 * MIN)
    code, msg = refused(lambda: apply_event(db, run, operator_for(db, "12722"), ACTUAL, "arr", 3, t + 20 * MIN,
                                            None, preview=True))
    return run, {"code": code, "msg": msg}


def v_order(db, run, v, ctx):
    return [check("Arriving at Jhansi before leaving Agra is refused", 422, ctx["code"], ctx["msg"])]


def b_append_only(db, sb):
    run = fresh(db, "12722", sb, "append-only", 20)
    t = at(run, db, 1, "dep")
    record(db, run, "dep", 1, t)
    pause_at(db, run, t + MIN)
    results = {}
    for name, sql in [("update", "UPDATE run_events SET reason = 'tampered' WHERE run_id = :r"),
                      ("delete", "DELETE FROM eta_revisions WHERE run_id = :r")]:
        nested = db.begin_nested()
        try:
            db.execute(text(sql), {"r": run.id})
            nested.commit()
            results[name] = "allowed"
        except Exception as e:  # noqa: BLE001 - the database trigger is supposed to refuse
            nested.rollback()
            results[name] = str(getattr(e, "orig", e)).split("\n")[0][:160]
    db.commit()
    return run, results


def v_append_only(db, run, v, ctx):
    return [check("Changing a recorded event is refused by the database", True, "append-only" in ctx["update"],
                  ctx["update"]),
            check("Deleting expected-time history is refused by the database", True, "append-only" in ctx["delete"],
                  ctx["delete"])]


def b_roles(db, sb):
    run = fresh(db, "12722", sb, "roles", 20)
    pause_at(db, run, at(run, db, 1, "dep") - 5 * MIN)
    passenger = db.execute(select(User).where(User.role == PASSENGER)).scalars().first()
    other = operator_for(db, "12951")
    return run, {
        "anon": refused(lambda: current_user(None, db)),
        "passenger": refused(lambda: ensure_can_operate(passenger, run)),
        "other": refused(lambda: ensure_can_operate(other, run)),
        "own": refused(lambda: ensure_can_operate(operator_for(db, "12722"), run)),
    }


def v_roles(db, run, v, ctx):
    return [check("No login: can read, can't write", 401, ctx["anon"][0], ctx["anon"][1]),
            check("Passenger account can't write", 403, ctx["passenger"][0], ctx["passenger"][1]),
            check("Another train's manager can't write", 403, ctx["other"][0], ctx["other"][1]),
            check("This train's manager can", None, ctx["own"][0], "allowed")]


def b_private(db, sb):
    run = fresh(db, "12722", sb, "private-demo", 20)
    pause_at(db, run, at(run, db, 1, "dep") - 5 * MIN)
    return run, {"other": refused(lambda: ensure_same_sandbox(run, "SOMEONEELSE"))}


def v_private(db, run, v, ctx):
    return [check("Another reviewer's demo can't change your journeys", 403, ctx["other"][0], ctx["other"][1])]


def b_archived(db, sb):
    run = fresh(db, "12722", sb, "archived", 20)
    run.status = "ARCHIVED"
    db.commit()
    return run, {"try": refused(lambda: apply_event(db, run, operator_for(db, "12722"), ACTUAL, "dep", 1, None, None))}


def v_archived(db, run, v, ctx):
    return [check("An archived journey is read-only", 409, ctx["try"][0], ctx["try"][1])]


CASES: list[Case] = [
    Case("on-time", "The maths", "On time: nothing to recalculate",
         "Dakshin Express leaves Delhi exactly on time.", "Every station shows its timetable time: 0 min late everywhere.",
         "12722", "passenger", "NGP", b_on_time, v_on_time),
    Case("absorbed", "The maths", "A small delay is won back completely",
         "Leaves Delhi a few minutes late: exactly the spare time late trains win back before Agra.",
         "Agra Cantt is back on time. The route shows the spare minutes on that section.",
         "12722", "passenger", "AGC", b_absorbed, v_absorbed),
    Case("partly", "The maths", "A big delay shrinks station by station",
         "Leaves Delhi 120 min late.", "Lateness falls at every section and halt with spare time, never grows.",
         "12722", "passenger", "SC", b_partly, v_partly),
    Case("later", "The maths", "A delay that appears later",
         "On time to Agra, then reaches Jhansi 45 min late (e.g. waiting for a free line).",
         "Stations before Jhansi are untouched; everything after it is recalculated.",
         "12722", "passenger", "NGP", b_later, v_later),
    Case("likely-best", "The maths", "Likely vs best case",
         "Reaches Agra 50 min late.", "Each later time shows the likely time and, in green, the best case.",
         "12722", "passenger", "NGP", b_likely_best, v_likely_best),
    Case("early-commercial", "The maths", "Early at a passenger station: it waits",
         "Reaches Agra 10 min early.", "Departure stays at the timetable time; passengers board then.",
         "12722", "passenger", "AGC", b_early_commercial, v_early_commercial),
    Case("early-technical", "The maths", "Early at a technical halt: it may leave early",
         "Gitanjali reaches Chakradharpur (crew change, no passengers) 10 min early.",
         "It leaves 10 min early; at the next passenger station it waits again.",
         "12859", "passenger", "CKP", b_early_technical, v_early_technical),
    Case("faster", "The maths", "Faster than our model: a learning signal",
         "Runs Delhi → Agra faster than our fastest figure.", "Accepted and flagged 'faster than model'.",
         "12722", "passenger", "AGC", b_faster, v_faster),
    Case("estimate-cascades", "Crew estimates", "A crew estimate cascades",
         "After leaving Agra the crew says: Jhansi 60 min late (signal failure).",
         "Jhansi shows the crew estimate; every later station is recalculated from it.",
         "12722", "operator", "VGLJ", b_estimate, v_estimate),
    Case("estimate-too-early", "Crew estimates", "An impossible estimate is refused",
         "The crew tries to say Itarsi 2 hours early.", "Refused with the earliest possible time, in plain English.",
         "12722", "operator", "ET", b_too_early, v_too_early),
    Case("needs-review", "Crew estimates", "An estimate becomes impossible: needs review",
         "Rajdhani crew says Kota 5 min late; then the train reaches Surat 90 min late.",
         "Kota is flagged 'Needs review' (never silently replaced); the crew can accept the new time or re-estimate.",
         "12951", "operator", "KOTA", b_needs_review, v_needs_review),
    Case("estimate-kept", "Crew estimates", "A good estimate is kept",
         "Crew says Kota 40 min late (speed restriction), and the train keeps running on time.",
         "Kota keeps the crew's time: the crew knows something the timetable doesn't.",
         "12951", "passenger", "KOTA", b_kept, v_kept),
    Case("actual-wins", "Crew estimates", "The actual time wins over an estimate",
         "Crew estimated Agra +20; it really arrived +12.", "Agra shows the actual time.",
         "12722", "passenger", "AGC", b_actual_wins, v_actual_wins),
    Case("confirm", "Crew estimates", "'Looks right' withdraws an estimate",
         "Crew estimated Kota +40, then pressed 'Looks right' on the calculated time.",
         "Kota is back to the calculated time; both actions are in the history.",
         "12951", "passenger", "KOTA", b_confirm, v_confirm),
    Case("no-report", "Clock & reporting", "Nobody reports: times slide with the clock",
         "Agra was due 40 min ago and nobody has tapped 'Arrived'.",
         "Agra shows 'No update yet' at the current time and pushes later stations.",
         "12722", "passenger", "AGC", b_no_report, v_no_report),
    Case("correction", "Clock & reporting", "A wrong time is corrected, nothing erased",
         "The crew typed Agra 20 min too early, then corrected it with a reason.",
         "Crew updates show both, the correction pointing to the original.",
         "12722", "passenger", "AGC", b_correction, v_correction),
    Case("double-tap", "Clock & reporting", "A double tap is stored once",
         "The same 'Departed' tap reaches the server twice (bad network).", "Only one record exists.",
         "12722", "passenger", "NZM", b_double_tap, v_double_tap),
    Case("midnight", "Clock & reporting", "Overnight, two dates, 31 hours",
         "Gitanjali runs Mumbai → Howrah through the night.", "Day separators on the route; times stay correct.",
         "12859", "passenger", "HWH", b_midnight, v_midnight),
    Case("wrong-order", "Clock & reporting", "Wrong order is refused",
         "Tapping 'Arrived at Jhansi' before Agra was reported.", "Refused with a plain-English message.",
         "12722", "operator", "VGLJ", b_order, v_order),
    Case("append-only", "Trust & security", "History can't be edited, even by us",
         "The lab tries to UPDATE and DELETE history rows directly in the database.",
         "The database itself refuses (triggers), so the trail can be trusted.",
         "12722", "passenger", "NZM", b_append_only, v_append_only),
    Case("roles", "Trust & security", "Who may change what",
         "Tries to write as nobody, as a passenger and as another train's manager.",
         "401 / 403 / 403; only the assigned train manager (or admin) can write.",
         "12722", "passenger", "NZM", b_roles, v_roles),
    Case("private-demo", "Trust & security", "Your demo is private",
         "Another reviewer's demo tries to change one of your journeys.", "Refused: reviewers never disturb each other.",
         "12722", "passenger", "NZM", b_private, v_private),
    Case("archived", "Trust & security", "A finished demo journey is read-only",
         "Tries to record on an archived journey.", "Refused with 409.",
         "12722", "passenger", "NZM", b_archived, v_archived),
]
BY_ID = {c.id: c for c in CASES}


def case_meta(c: Case) -> dict:
    return {"id": c.id, "group": c.group, "title": c.title, "story": c.story, "look": c.look,
            "train": c.train, "open": c.open, "focus": c.focus}


def run_case(db: Session, case_id: str, sandbox: str) -> dict:
    c = BY_ID.get(case_id)
    if c is None:
        raise HTTPException(404, "Unknown test case.")
    run, ctx = c.build(db, sandbox)
    view = run_view(db, run)
    checks = c.verify(db, run, view, ctx)
    focus = next((s["seq"] for s in view["stops"] if s["code"] == c.focus), None)
    return {**case_meta(c), "run_id": run.id, "focus_seq": focus, "checks": checks,
            "passed": all(ch["ok"] for ch in checks)}
