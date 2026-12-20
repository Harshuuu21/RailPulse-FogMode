"""Write endpoints for train operators (and admins)."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from .. import services
from ..db import get_db
from ..deps import ensure_same_sandbox, sandbox_code
from ..models import ADMIN, OPERATOR, TrainRun, User
from ..security import ensure_can_operate, require_roles
from ..seed import refresh_demo_if_stale, touch

router = APIRouter(prefix="/api/operator", tags=["operator"])
operator_only = require_roles(OPERATOR, ADMIN)


class EventIn(BaseModel):
    event_type: Literal["ACTUAL", "OVERRIDE", "CONFIRM"]
    kind: Literal["arr", "dep"]
    stop_seq: int
    value_time: datetime | None = None        # ACTUAL: defaults to now; OVERRIDE: required
    reason: str | None = Field(default=None, max_length=300)
    client_event_id: str | None = Field(default=None, max_length=64)   # makes double taps harmless


@router.get("/runs")
def my_runs(db: Session = Depends(get_db), user: User = Depends(operator_only), sandbox: str = Depends(sandbox_code)):
    """Journeys this operator runs in this demo (admins see all). Test-lab journeys come after the demo ones."""
    refresh_demo_if_stale(db, sandbox)
    q = (select(TrainRun).where(TrainRun.status != "ARCHIVED", TrainRun.sandbox_code == sandbox,
                                or_(TrainRun.scenario.is_(None), ~TrainRun.scenario.like("fog:%")))   # Fog Lab drives those
         .options(selectinload(TrainRun.train), selectinload(TrainRun.operator))
         .order_by(TrainRun.scenario.like("lab:%"), TrainRun.scenario.like("guide:%"), TrainRun.train_number, TrainRun.id.desc()))
    if user.role == OPERATOR:
        q = q.where(TrainRun.operator_id == user.id)
    out = []
    for r in db.execute(q).scalars():
        services.sync_autopilot(db, r)
        out.append(services.run_summary(db, r))
    return out


def _act(run_id: int, body: EventIn, db: Session, user: User, preview: bool, sandbox: str) -> dict:
    run = services.get_run(db, run_id, lock=not preview)
    ensure_can_operate(user, run)
    ensure_same_sandbox(run, sandbox)
    if run.autopilot and not preview:
        services.stop_autopilot(run)       # the crew has taken over from the simulated crew
    result = services.apply_event(db, run, user, body.event_type, body.kind, body.stop_seq, body.value_time,
                                  body.reason, body.client_event_id, preview=preview)
    if not preview:
        touch(db, sandbox)
        result["run"] = services.run_view(db, services.get_run(db, run_id))
    return result


@router.post("/runs/{run_id}/preview")
def preview(run_id: int, body: EventIn, db: Session = Depends(get_db), user: User = Depends(operator_only),
            sandbox: str = Depends(sandbox_code)):
    """What would change if this were saved? Nothing is written."""
    return _act(run_id, body, db, user, preview=True, sandbox=sandbox)


@router.post("/runs/{run_id}/events")
def record(run_id: int, body: EventIn, db: Session = Depends(get_db), user: User = Depends(operator_only),
           sandbox: str = Depends(sandbox_code)):
    return _act(run_id, body, db, user, preview=False, sandbox=sandbox)


@router.post("/runs/{run_id}/takeover")
def takeover(run_id: int, db: Session = Depends(get_db), user: User = Depends(operator_only),
             sandbox: str = Depends(sandbox_code)):
    """Stop the simulated crew: from now on this journey is reported by you. The journey clock pauses."""
    run = services.get_run(db, run_id, lock=True)
    ensure_can_operate(user, run)
    ensure_same_sandbox(run, sandbox)
    services.sync_autopilot(db, run)
    services.stop_autopilot(run)
    from ..clock import set_clock
    from ..db import utcnow
    if run.clock_mode == "SIM":
        set_clock(run, utcnow(), speed=0)
    db.commit()
    return services.run_view(db, run)
