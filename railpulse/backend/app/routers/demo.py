"""Demo and inspection endpoints: private sandboxes, the journey clock, the test lab, and the maths.

None of these change history: the clock is a demo control (it decides what "now" is for a simulated
journey), the lab builds new journeys through the normal validated path, and the maths endpoints
only read.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import insights, lab, services
from ..clock import MAX_SPEED, set_clock
from ..db import get_db, utcnow
from ..deps import ensure_same_sandbox, sandbox_code
from ..models import SIM, Sandbox, TrainRun, User
from ..security import optional_user
from ..seed import create_demo_runs, get_sandbox, new_sandbox, normal_code, restart_demo_story, start_guide, touch

router = APIRouter(prefix="/api", tags=["demo"])


# ───────────── private demos ─────────────

@router.post("/sandbox")
def create_sandbox(db: Session = Depends(get_db)):
    """A new private demo with its own copy of every journey."""
    sb = new_sandbox(db)
    return {"code": sb.code}


@router.get("/sandbox/{code}")
def sandbox_info(code: str, db: Session = Depends(get_db)):
    sb = get_sandbox(db, normal_code(code), create=False)
    if sb is None:
        raise HTTPException(404, "No demo with that code. Check the letters and try again.")
    n = db.execute(select(func.count(TrainRun.id)).where(TrainRun.sandbox_code == sb.code,
                                                         TrainRun.status != "ARCHIVED")).scalar()
    return {"code": sb.code, "created_at": sb.created_at.isoformat(), "journeys": n}


@router.post("/sandbox/reset")
def reset_sandbox(db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
                  _: User | None = Depends(optional_user)):
    """Start every demo journey again (old ones are archived, never deleted)."""
    return {"run_ids": create_demo_runs(db, sandbox=sandbox)}


@router.post("/guide")
def guide(db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
          _: User | None = Depends(optional_user)):
    """Start the guided demo on a fresh journey of its own (an earlier walkthrough is archived)."""
    run = start_guide(db, sandbox)
    touch(db, sandbox)
    return {"run_id": run.id}


# ───────────── the journey clock ─────────────

class ClockIn(BaseModel):
    action: Literal["play", "pause", "speed", "skip"]
    speed: float | None = Field(default=None, ge=0, le=MAX_SPEED)


def _next_moment(db: Session, run: TrainRun) -> object:
    """Where 'skip' goes: the simulated crew's next report, or 2 minutes before the next expected event."""
    import json
    from datetime import datetime, timedelta
    if run.autopilot:
        script = json.loads(run.autopilot)
        if run.autopilot_next < len(script):
            return datetime.fromisoformat(script[run.autopilot_next]["t"])
    view = services.run_view(db, run)
    for s in view["stops"]:
        for side in ("arr", "dep"):
            p = s[side]
            if p["value"] and p["source"] != "ACTUAL" and not (side == "arr" and s is view["stops"][0]):
                return datetime.fromisoformat(p["value"]) - timedelta(minutes=2)
    return None


@router.post("/runs/{run_id}/clock")
def clock(run_id: int, body: ClockIn, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
          _: User | None = Depends(optional_user)):
    """Demo control: play, pause, change speed, or skip to the next moment worth seeing."""
    run = services.get_run(db, run_id, lock=True)
    ensure_same_sandbox(run, sandbox)
    if run.status == "ARCHIVED":
        raise HTTPException(409, "This journey has been archived; open today's journey instead.")
    real_now = utcnow()
    services.sync_autopilot(db, run, real_now)
    if body.action == "pause":
        set_clock(run, real_now, speed=0)
    elif body.action == "play":
        set_clock(run, real_now, speed=body.speed or (run.clock_speed if run.clock_speed else 120))
    elif body.action == "speed":
        set_clock(run, real_now, speed=body.speed if body.speed is not None else 120)
    elif body.action == "skip":
        target = _next_moment(db, run)
        if target is not None:
            set_clock(run, real_now, to=target, speed=run.clock_speed if run.clock_mode == SIM else 0)
    db.commit()
    touch(db, sandbox, real_now)
    services.sync_autopilot(db, run, utcnow())
    return services.run_view(db, run)


@router.post("/runs/{run_id}/restart")
def restart(run_id: int, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
            _: User | None = Depends(optional_user)):
    """Run this journey again from the start (the old one is archived)."""
    run = services.get_run(db, run_id)
    ensure_same_sandbox(run, sandbox)
    if (run.scenario or "").startswith("lab:"):
        res = lab.run_case(db, run.scenario.split(":", 1)[1], run.sandbox_code or sandbox)
        return {"run_id": res["run_id"]}
    return {"run_id": restart_demo_story(db, run).id}


# ───────────── test lab ─────────────

@router.get("/lab")
def lab_cases():
    return [lab.case_meta(c) for c in lab.CASES]


@router.post("/lab/{case_id}")
def lab_run(case_id: str, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
            _: User | None = Depends(optional_user)):
    get_sandbox(db, sandbox)
    res = lab.run_case(db, case_id, sandbox)
    touch(db, sandbox)
    return res


# ───────────── the maths ─────────────

class WhatIfIn(BaseModel):
    train: str = Field(max_length=10)
    seq: int
    kind: Literal["arr", "dep"] = "arr"
    delay: int


@router.get("/trains")
def list_trains(db: Session = Depends(get_db)):
    return insights.trains(db)


@router.post("/whatif")
def what_if(body: WhatIfIn, db: Session = Depends(get_db)):
    return insights.whatif(db, body.train, body.seq, body.kind, body.delay)


@router.get("/insights/{number}")
def train_insights(number: str, db: Session = Depends(get_db)):
    return insights.insights(db, number)


__all__ = ["router", "Sandbox"]
