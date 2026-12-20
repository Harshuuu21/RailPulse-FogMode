"""Fog Mode API: protected journeys, alerts, the Fog Lab, Judge Mode, the connection backtest and family links.

Who owns a journey: a signed-in account, or a guest browser (a random key the app keeps in the browser and
sends as X-Guest-Key; only its hash is stored). Journeys are addressed by an unguessable public id.
"""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import fog_lab, journeys, notify
from ..db import aware, get_db, utcnow
from ..deps import sandbox_code
from ..engine.baselines import run_backtest
from ..models import JourneyAlert, ProtectedJourney, User
from ..security import optional_user

router = APIRouter(prefix="/api", tags=["fog"])


def guest_key(x_guest_key: str | None = Header(default=None)) -> str | None:
    k = (x_guest_key or "").strip()
    if k and not (16 <= len(k) <= 128):
        raise HTTPException(400, "Invalid guest key.")
    return k or None


def _owner(user: User | None, gk: str | None) -> None:
    if user is None and not gk:
        raise HTTPException(401, "Sign in or continue as a guest to protect journeys.")


# ───────────── journeys ─────────────

class JourneyIn(BaseModel):
    t1_run_id: int
    t2_run_id: int
    interchange: str = Field(min_length=1, max_length=10)
    destination: str = Field(min_length=1, max_length=10)
    arr_platform: str | None = Field(default=None, max_length=8)
    dep_platform: str | None = Field(default=None, max_length=8)
    transfer_preset: str = "LIGHT"
    walking_min: float | None = None
    buffer_min: float = 10
    home_by: datetime | None = None


class JourneyPatch(BaseModel):
    arr_platform: str | None = Field(default=None, max_length=8)
    dep_platform: str | None = Field(default=None, max_length=8)
    transfer_preset: str | None = None
    walking_min: float | None = None
    buffer_min: float | None = None
    home_by: datetime | None = None
    clear_home_by: bool = False
    clear_walking: bool = False


@router.get("/journeys/candidates")
def journey_candidates(db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code)):
    return journeys.candidates(db, sandbox)


@router.get("/journeys")
def list_journeys(db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
                  user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    out = []
    for j in journeys.my_journeys(db, user, gk, sandbox):
        try:
            v = journeys.evaluate(db, j) if j.journey_status in journeys.ACTIVE else None
        except HTTPException:
            v = None
        out.append({"id": j.public_id, "label": j.label, "journey_status": j.journey_status,
                    "connection_outcome": j.connection_outcome, "risk_level": j.risk_level,
                    "p_miss": j.p_miss, "fog_mode": j.fog_mode, "data_confidence": j.data_confidence,
                    "action": j.recommended_action, "scenario_id": j.scenario_id,
                    "now": v["now"] if v else None,
                    "action_text": v["decision"]["action_text"] if v else None,
                    "interchange": j.interchange_code, "destination": j.destination_code,
                    "unread": journeys.unread_count(db, [j.id])})
    return out


@router.post("/journeys")
def create(body: JourneyIn, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
           user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    _owner(user, gk)
    j = journeys.create_journey(db, user=user, guest_key=gk, sandbox=sandbox, t1_run_id=body.t1_run_id,
                                t2_run_id=body.t2_run_id, interchange=body.interchange.upper(),
                                destination=body.destination.upper(), arr_platform=body.arr_platform,
                                dep_platform=body.dep_platform, transfer_preset=body.transfer_preset,
                                walking_min=body.walking_min, buffer_min=body.buffer_min,
                                home_by=aware(body.home_by))
    return journeys.evaluate(db, j, force=True)


@router.get("/journeys/{public_id}")
def view(public_id: str, db: Session = Depends(get_db), user: User | None = Depends(optional_user),
         gk: str | None = Depends(guest_key)):
    return journeys.evaluate(db, journeys.get_journey(db, public_id, user, gk))


@router.patch("/journeys/{public_id}")
def update(public_id: str, body: JourneyPatch, db: Session = Depends(get_db),
           user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    j = journeys.get_journey(db, public_id, user, gk)
    changed = []
    for f in ("arr_platform", "dep_platform"):
        v = getattr(body, f)
        if v is not None:
            setattr(j, f, v.strip() or None)
            changed.append(f.replace("_", " "))
    if body.transfer_preset is not None:
        if body.transfer_preset not in journeys.CFG.presets:
            raise HTTPException(422, "Unknown transfer preset.")
        j.transfer_preset = body.transfer_preset
        changed.append("travelling with")
    if body.buffer_min is not None:
        if not 0 <= body.buffer_min <= 120:
            raise HTTPException(422, "Safety buffer must be between 0 and 120 minutes.")
        j.buffer_min = body.buffer_min
        changed.append("safety buffer")
    if body.clear_walking:
        j.walking_min = None
        changed.append("walking time")
    elif body.walking_min is not None:
        if not 1 <= body.walking_min <= 90:
            raise HTTPException(422, "Walking time must be between 1 and 90 minutes.")
        j.walking_min = body.walking_min
        changed.append("walking time")
    if body.clear_home_by:
        j.home_by = None
        changed.append("home-by time")
    elif body.home_by is not None:
        j.home_by = aware(body.home_by)
        changed.append("home-by time")
    if changed:
        j.updated_at = utcnow()
        journeys.activity(db, j, "SETTINGS", "Changed " + ", ".join(changed) + ".", journeys.journey_clock(db, j))
        db.commit()
    return journeys.evaluate(db, j, force=True)


class SwitchIn(BaseModel):
    run_id: int


@router.post("/journeys/{public_id}/switch")
def switch(public_id: str, body: SwitchIn, db: Session = Depends(get_db),
           user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    """The passenger chose Plan B: RailPulse now protects the change to that train instead."""
    j = journeys.get_journey(db, public_id, user, gk)
    if j.journey_status not in journeys.ACTIVE:
        raise HTTPException(409, "This journey is no longer being monitored.")
    v = journeys.evaluate(db, j, force=True)
    opt = next((o for o in v["plan_b"]["options"] if o["run_id"] == body.run_id), None)
    if opt is None or opt["is_current"]:
        raise HTTPException(422, "That train isn't one of your alternatives.")
    if not opt["feasible"]:
        raise HTTPException(409, f"{opt['number']} is not an option any more: {opt['reason'] or 'not reachable'}.")
    old = j.t2_run_id
    j.original_t2_run_id = j.original_t2_run_id or old
    j.t2_run_id = body.run_id
    j.connection_outcome = "SWITCHED"
    j.recommended_alt_run_id = None
    j.risk_level = "UNKNOWN"
    j.snapshot = None
    now = journeys.journey_clock(db, j)
    journeys.activity(db, j, "SWITCHED", f"Switched to {opt['number']} {opt['name']}. RailPulse now protects this "
                                         "connection instead.", now)
    db.add(JourneyAlert(journey_id=j.id, type="SWITCH_CONFIRMED", severity="SUCCESS",
                        title=f"Now protecting {opt['number']}",
                        message=f"You switched to {opt['number']} {opt['name']}. We'll watch this connection now.",
                        action="CONTINUE_MONITORING", push=True,
                        idempotency_key=f"{j.public_id}:switch:{old}->{body.run_id}", journey_time=now,
                        created_at=utcnow()))
    db.commit()
    return journeys.evaluate(db, j, force=True)


@router.get("/journeys/{public_id}/timeline")
def journey_timeline(public_id: str, db: Session = Depends(get_db), user: User | None = Depends(optional_user),
                     gk: str | None = Depends(guest_key)):
    j = journeys.get_journey(db, public_id, user, gk)
    journeys.evaluate(db, j)
    return {"id": j.public_id, "label": j.label, "items": journeys.timeline(db, j)}


@router.post("/journeys/{public_id}/share")
def share(public_id: str, db: Session = Depends(get_db), user: User | None = Depends(optional_user),
          gk: str | None = Depends(guest_key)):
    j = journeys.get_journey(db, public_id, user, gk)
    return {"token": journeys.create_share(db, j), "expires_in_hours": 24}


@router.delete("/journeys/{public_id}/share")
def unshare(public_id: str, db: Session = Depends(get_db), user: User | None = Depends(optional_user),
            gk: str | None = Depends(guest_key)):
    j = journeys.get_journey(db, public_id, user, gk)
    return {"revoked": journeys.revoke_shares(db, j)}


@router.get("/share/{token}")
def shared(token: str, db: Session = Depends(get_db)):
    """Read-only family view. No sign-in; the token is the only key."""
    return journeys.shared_view(db, token)


# ───────────── alerts ─────────────

def _my_ids(db, user, gk, sandbox) -> list[int]:
    return [j.id for j in journeys.my_journeys(db, user, gk, sandbox)]


@router.get("/alerts")
def alerts(include_silent: bool = True, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
           user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    """Notification centre. Watched journeys are re-evaluated first (the in-app stand-in for the worker)."""
    mine = journeys.my_journeys(db, user, gk, sandbox)
    for j in mine:
        if j.journey_status in journeys.ACTIVE:
            try:
                journeys.evaluate(db, j)
            except HTTPException:
                db.rollback()
    ids = [j.id for j in mine]
    if not ids:
        return {"unread": 0, "items": []}
    labels = {j.id: (j.public_id, j.label) for j in mine}
    q = select(JourneyAlert).where(JourneyAlert.journey_id.in_(ids)).order_by(JourneyAlert.id.desc()).limit(100)
    if not include_silent:
        q = q.where(JourneyAlert.push.is_(True))
    items = [{"id": a.id, "journey_id": labels[a.journey_id][0], "journey": labels[a.journey_id][1], "type": a.type,
              "severity": a.severity, "title": a.title, "message": a.message, "push": a.push,
              "action": a.action, "journey_time": journeys.iso(a.journey_time), "created_at": journeys.iso(a.created_at),
              "read": a.read_at is not None} for a in db.execute(q).scalars()]
    sent: dict[int, list] = {}
    for d, c in notify.deliveries(db, ids):
        if d.alert_id is not None:
            sent.setdefault(d.alert_id, []).append({"channel": d.channel, "status": d.status, "provider": d.provider,
                                                    "to": c.masked})
    for it in items:
        it["deliveries"] = sent.get(it["id"], [])
    return {"unread": journeys.unread_count(db, ids), "items": items}


@router.post("/alerts/{alert_id}/read")
def read_alert(alert_id: int, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
               user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    a = db.get(JourneyAlert, alert_id)
    if a is None or a.journey_id not in _my_ids(db, user, gk, sandbox):
        raise HTTPException(404, "Notification not found.")
    if a.read_at is None:
        a.read_at = utcnow()
        db.commit()
    return {"ok": True}


@router.post("/alerts/read-all")
def read_all(db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
             user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    ids = _my_ids(db, user, gk, sandbox)
    n = 0
    for a in db.execute(select(JourneyAlert).where(JourneyAlert.journey_id.in_(ids or [0]),
                                                   JourneyAlert.read_at.is_(None))).scalars():
        a.read_at = utcnow()
        n += 1
    db.commit()
    return {"marked": n}


# ───────────── Fog Lab & Judge Mode (simulation) ─────────────

def _scenario_journey(db, sc, user, gk) -> ProtectedJourney:
    j = db.execute(select(ProtectedJourney).where(ProtectedJourney.scenario_id == sc.id)
                   .order_by(ProtectedJourney.id)).scalars().first()
    if j is None:
        raise HTTPException(404, "This scenario has no journey.")
    journeys.get_journey(db, j.public_id, user, gk)          # must be yours
    return j


@router.post("/fog/scenarios")
def start_scenario(kind: Literal["LAB", "JUDGE"] = "LAB", db: Session = Depends(get_db),
                   sandbox: str = Depends(sandbox_code), user: User | None = Depends(optional_user),
                   gk: str | None = Depends(guest_key)):
    _owner(user, gk)
    sc, j = fog_lab.create_scenario(db, sandbox, user, gk, kind)
    v = journeys.evaluate(db, j, force=True)
    if kind == "JUDGE":
        fog_lab._log(sc, {"step": 0, "at": v["now"], "title": fog_lab.JUDGE_SCRIPT[0]["title"],
                          "text": fog_lab.JUDGE_SCRIPT[0]["text"], "did": [],
                          "p_miss": v["connection"]["p_miss"], "risk_level": v["connection"]["risk_level"],
                          "action": v["decision"]["action"], "action_text": v["decision"]["action_text"],
                          "fog_mode": v["fog"]["fog_mode"], "data_confidence": v["fog"]["data_confidence"],
                          "deadline": v["decision"]["deadline"], "recommended_id": v["plan_b"]["recommended_id"],
                          "alerts": [], "baseline": fog_lab._baseline_row(v, [])})
        sc.step = 1
        db.commit()
    return {"scenario": fog_lab.scenario_view(db, sc), "view": v,
            "compare": fog_lab.compare(sc) if kind == "JUDGE" else None}


@router.get("/fog/scenarios/current")
def current_scenario(kind: Literal["LAB", "JUDGE"] = "LAB", db: Session = Depends(get_db),
                     sandbox: str = Depends(sandbox_code), user: User | None = Depends(optional_user),
                     gk: str | None = Depends(guest_key)):
    sc = fog_lab.active_scenario(db, sandbox, kind)
    if sc is None:
        return {"scenario": None}
    try:
        j = _scenario_journey(db, sc, user, gk)
    except HTTPException:
        return {"scenario": None}
    return {"scenario": fog_lab.scenario_view(db, sc), "view": journeys.evaluate(db, j),
            "compare": fog_lab.compare(sc) if kind == "JUDGE" else None}


class LabAction(BaseModel):
    action: Literal["advance", "report_next", "fog", "delay", "cancel", "correct"]
    params: dict = {}


@router.post("/fog/scenarios/{scenario_id}/act")
def lab_act(scenario_id: int, body: LabAction, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
            user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    sc = db.get(fog_lab.FogScenario, scenario_id)
    if sc is None or sc.sandbox_code != sandbox:
        raise HTTPException(404, "Scenario not found.")
    j = _scenario_journey(db, sc, user, gk)
    did = fog_lab.act(db, sc, body.action, body.params)
    fog_lab._log(sc, {"at": journeys.iso(sc.clock_now), "title": did, "text": "", "lab": body.action})
    db.commit()
    return {"did": did, "scenario": fog_lab.scenario_view(db, sc), "view": journeys.evaluate(db, j, force=True)}


@router.post("/fog/judge/{scenario_id}/next")
def judge_next(scenario_id: int, db: Session = Depends(get_db), sandbox: str = Depends(sandbox_code),
               user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    sc = db.get(fog_lab.FogScenario, scenario_id)
    if sc is None or sc.sandbox_code != sandbox:
        raise HTTPException(404, "Scenario not found.")
    j = _scenario_journey(db, sc, user, gk)
    return fog_lab.judge_next(db, sc, j)


@router.get("/fog/backtest")
def connection_backtest(n: int = 120):
    """Three warning policies scored on identical seeded synthetic scenarios (cached)."""
    if not 20 <= n <= 300:
        raise HTTPException(422, "n must be between 20 and 300.")
    return run_backtest(n=n)


@router.get("/fog/config")
def fog_config():
    """The tunable figures behind every number (thresholds, weights), so nothing is hidden."""
    from dataclasses import asdict
    c = asdict(journeys.CFG)
    c["presets"] = {k: {"multiplier": v[0], "label": v[1]} for k, v in journeys.CFG.presets.items()}
    return c


@router.post("/fog/monitor")
def monitor(db: Session = Depends(get_db), _: User | None = Depends(optional_user)):
    """Run one monitoring pass now (what scripts/monitor_journeys.py does on a schedule)."""
    return fog_lab.monitor_once(db)


# ───────────── SMS / email alerts (Amazon SNS) ─────────────

class ContactIn(BaseModel):
    channel: Literal["SMS", "EMAIL"]
    address: str = Field(min_length=3, max_length=254)


@router.get("/notify/status")
def notify_status():
    """Which delivery driver is active: Amazon SNS, or the local log that sends nothing."""
    return notify.status()


@router.get("/journeys/{public_id}/contacts")
def list_contacts(public_id: str, db: Session = Depends(get_db), user: User | None = Depends(optional_user),
                  gk: str | None = Depends(guest_key)):
    j = journeys.get_journey(db, public_id, user, gk)
    cs = notify.contacts(db, j)
    by_id = {c.id: c for c in cs}
    recent = [notify.delivery_view(d, c) for d, c in notify.deliveries(db, [j.id]) if c.id in by_id][-20:]
    return {"status": notify.status(), "contacts": [notify.contact_view(c) for c in cs], "recent": recent[::-1]}


@router.post("/journeys/{public_id}/contacts")
def add_contact(public_id: str, body: ContactIn, db: Session = Depends(get_db),
                user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    j = journeys.get_journey(db, public_id, user, gk)
    c = notify.add_contact(db, j, body.channel, body.address)
    now = journeys.journey_clock(db, j)
    journeys.activity(db, j, "CONTACT_ADDED", f"Alerts will also go to {c.masked} by "
                                              f"{'SMS' if c.channel == 'SMS' else 'email'}.", now)
    db.commit()
    return notify.contact_view(c)


@router.delete("/journeys/{public_id}/contacts/{contact_id}")
def remove_contact(public_id: str, contact_id: int, db: Session = Depends(get_db),
                   user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    j = journeys.get_journey(db, public_id, user, gk)
    notify.remove_contact(db, j, contact_id)
    return {"ok": True}


@router.post("/journeys/{public_id}/contacts/{contact_id}/test")
def test_contact(public_id: str, contact_id: int, db: Session = Depends(get_db),
                 user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    j = journeys.get_journey(db, public_id, user, gk)
    return notify.send_test(db, j, contact_id)


# Declared last: this catch-all path would otherwise swallow /switch and /share.
@router.post("/journeys/{public_id}/{action}")
def control(public_id: str, action: Literal["pause", "resume", "stop"], db: Session = Depends(get_db),
            user: User | None = Depends(optional_user), gk: str | None = Depends(guest_key)):
    """Pause = keep tracking, no notifications. Resume = notify again (changes during the pause are reported
    once). Stop = stop watching this journey (kept in your list, nothing is deleted)."""
    j = journeys.get_journey(db, public_id, user, gk)
    now = journeys.journey_clock(db, j)
    if action == "pause":
        if j.journey_status != "MONITORING":
            raise HTTPException(409, "Only a journey being monitored can be paused.")
        j.journey_status = "PAUSED"
        journeys.activity(db, j, "PAUSED", "Paused notifications. RailPulse keeps tracking both trains.", now)
    elif action == "resume":
        if j.journey_status != "PAUSED":
            raise HTTPException(409, "This journey isn't paused.")
        j.journey_status = "MONITORING"
        journeys.activity(db, j, "RESUMED", "Resumed notifications.", now)
    else:
        if j.journey_status not in journeys.ACTIVE:
            raise HTTPException(409, "This journey is no longer being monitored.")
        j.journey_status = "STOPPED"
        journeys.activity(db, j, "STOPPED", "Stopped monitoring this journey.", now)
    j.updated_at = utcnow()
    db.commit()
    return journeys.evaluate(db, j, force=True)
