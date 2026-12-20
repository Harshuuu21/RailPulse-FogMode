"""Read-only endpoints. Open to everyone, with or without an account (writes are in operator.py)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from .. import services
from ..db import get_db
from ..deps import sandbox_code
from ..models import Station, Train, TrainRun, User
from ..security import optional_user
from ..seed import refresh_demo_if_stale

router = APIRouter(prefix="/api", tags=["read"])


def _demo_runs(db: Session, sandbox: str):
    return (select(TrainRun).join(Train)
            .where(TrainRun.status != "ARCHIVED", TrainRun.sandbox_code == sandbox,
                   or_(TrainRun.scenario.is_(None), ~(TrainRun.scenario.like("lab:%") | TrainRun.scenario.like("guide:%") | TrainRun.scenario.like("fog:%"))))
            .options(selectinload(TrainRun.train), selectinload(TrainRun.operator)))


@router.get("/runs")
def list_runs(q: str = Query("", max_length=60), db: Session = Depends(get_db),
              sandbox: str = Depends(sandbox_code), _: User | None = Depends(optional_user)):
    refresh_demo_if_stale(db, sandbox)
    query = _demo_runs(db, sandbox).order_by(TrainRun.train_number)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.where(or_(Train.number.ilike(like), Train.name.ilike(like)))
    out = []
    for r in db.execute(query).scalars():
        services.sync_autopilot(db, r)
        out.append(services.run_summary(db, r))
    return out


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db), _: User | None = Depends(optional_user)):
    run = services.get_run(db, run_id)
    autostart(db, run)
    services.sync_autopilot(db, run)
    return services.run_view(db, run)


def autostart(db: Session, run: TrainRun) -> None:
    """Demo: a simulated-crew journey starts playing the first time someone opens it."""
    from ..clock import set_clock
    from ..db import utcnow
    from ..seed import AUTOPILOT_SPEED
    if (run.autopilot and run.clock_mode == "SIM" and not run.clock_speed
            and run.status == "SCHEDULED" and (run.scenario or "").startswith("demo:")):
        set_clock(run, utcnow(), speed=AUTOPILOT_SPEED.get(run.train_number, 120))
        db.commit()


@router.get("/runs/{run_id}/trail")
def get_trail(run_id: int, db: Session = Depends(get_db), _: User | None = Depends(optional_user)):
    return services.trail(db, services.get_run(db, run_id))


@router.get("/runs/{run_id}/stops/{seq}/history")
def get_stop_history(run_id: int, seq: int, kind: str = Query("arr", pattern="^(arr|dep)$"),
                     db: Session = Depends(get_db), _: User | None = Depends(optional_user)):
    return services.stop_history(db, services.get_run(db, run_id), seq, kind)


@router.get("/runs/{run_id}/export")
def export_run(run_id: int, db: Session = Depends(get_db), _: User | None = Depends(optional_user)):
    """Everything recorded about one journey, as data (the raw material for learning)."""
    return services.export_run(db, services.get_run(db, run_id))


@router.get("/stations")
def search_stations(q: str = Query("", max_length=60), db: Session = Depends(get_db), _: User | None = Depends(optional_user)):
    query = select(Station).order_by(Station.name)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.where(or_(Station.code.ilike(like), Station.name.ilike(like), Station.city.ilike(like)))
    return [{"code": s.code, "name": s.name, "city": s.city} for s in db.execute(query.limit(40)).scalars()]


@router.get("/stations/{code}/board")
def get_board(code: str, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
              _: User | None = Depends(optional_user)):
    station = db.get(Station, code.upper())
    if station is None:
        raise HTTPException(404, "Station not found.")
    refresh_demo_if_stale(db, sandbox)
    return {"station": {"code": station.code, "name": station.name, "city": station.city},
            "trains": services.station_board(db, station.code, sandbox)}
