"""Mocked reference data, past journeys, and the demo (see README "What is mocked").

Timetables are realistic but not official. "Fastest run" and "shortest halt" values are
estimates (about 90-95% of the scheduled run, plus known slack such as Chandrapur -> Ballarshah).
Past journeys (HISTORY_DAYS per train) are simulated so the engine has something to learn
typical section times from; in production that history is simply the journeys crews reported.

The demo: every reviewer gets a private sandbox (their own copy of every journey). Journeys run on
a journey clock (see clock.py): some wait for the reviewer to drive them, some are driven by a
simulated crew (autopilot.py) at 1 real minute = 2 or 4 journey hours.
"""
from __future__ import annotations

import json
import random
import secrets
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .autopilot import Story, build_script
from .clock import set_clock
from .config import settings
from .db import aware, utcnow
from .engine import StopPlan, recompute, with_learned
from .models import (ACTUAL, ADMIN, OPERATOR, OVERRIDE, PASSENGER, DemoRefresh, RouteStop, RunEvent, Sandbox,
                     Station, StationTransferProfile, Train, TrainRun, User)
from .security import hash_password
from .services import AUTOPILOT_EMAIL, IST, apply_event, learned_for, plan_for, route_stops, write_revisions

DEMO_PASSWORD = "railpulse123"
DEFAULT_SANDBOX = "DEMO"          # used when a request names no sandbox (API clients, tests)

STATIONS = {
    "NZM": ("Hazrat Nizamuddin", "Delhi"), "AGC": ("Agra Cantt", "Agra"),
    "VGLJ": ("Jhansi", "Jhansi"), "ET": ("Itarsi Jn", "Itarsi"), "NGP": ("Nagpur", "Nagpur"),
    "CD": ("Chandrapur", "Chandrapur"), "BPQ": ("Ballarshah", "Ballarshah"),
    "KZJ": ("Kazipet Jn", "Warangal"), "SC": ("Secunderabad", "Hyderabad"),
    "MMCT": ("Mumbai Central", "Mumbai"), "BVI": ("Borivali", "Mumbai"), "ST": ("Surat", "Surat"),
    "BRC": ("Vadodara", "Vadodara"), "RTM": ("Ratlam Jn", "Ratlam"), "KOTA": ("Kota Jn", "Kota"),
    "NDLS": ("New Delhi", "Delhi"),
    "CSMT": ("Mumbai CSMT", "Mumbai"), "KYN": ("Kalyan Jn", "Kalyan"), "NK": ("Nashik Road", "Nashik"),
    "BSL": ("Bhusaval Jn", "Bhusaval"), "AK": ("Akola Jn", "Akola"), "BD": ("Badnera Jn", "Amravati"),
    "WR": ("Wardha Jn", "Wardha"), "G": ("Gondia Jn", "Gondia"),
    "MTJ": ("Mathura Jn", "Mathura"), "GWL": ("Gwalior", "Gwalior"), "BPL": ("Bhopal Jn", "Bhopal"),
    "RKMP": ("Rani Kamlapati", "Bhopal"), "DURG": ("Durg Jn", "Durg"), "R": ("Raipur Jn", "Raipur"),
    "BSP": ("Bilaspur Jn", "Bilaspur"), "JSG": ("Jharsuguda Jn", "Jharsuguda"), "ROU": ("Rourkela", "Rourkela"),
    "CKP": ("Chakradharpur", "Chakradharpur"), "TATA": ("Tatanagar Jn", "Jamshedpur"),
    "KGP": ("Kharagpur Jn", "Kharagpur"), "HWH": ("Howrah Jn", "Kolkata"),
    "BZU": ("Betul", "Betul"), "BRD": ("Bhandara Road", "Bhandara"), "TMR": ("Tumsar Road", "Tumsar"),
}

# (code, arr_offset, dep_offset, fastest_run_from_previous, shortest_halt[, passengers_board])
ROUTES = {
    ("12722", "Dakshin Express"): [
        ("NZM", None, 0, 0, 0), ("AGC", 150, 155, 140, 2), ("VGLJ", 310, 320, 145, 3),
        ("ET", 600, 610, 260, 3), ("NGP", 900, 910, 275, 3), ("CD", 1045, 1047, 130, 1),
        ("BPQ", 1080, 1090, 13, 3),           # scheduled 33 min, really ~10-13: the classic slack
        ("KZJ", 1300, 1302, 195, 1), ("SC", 1440, None, 125, 0),
    ],
    ("12951", "Mumbai Rajdhani"): [
        ("MMCT", None, 0, 0, 0), ("BVI", 22, 24, 19, 1), ("ST", 163, 168, 128, 2),
        ("BRC", 246, 256, 70, 3), ("RTM", 425, 428, 155, 1), ("KOTA", 615, 625, 170, 3),
        ("NDLS", 932, None, 280, 0),
    ],
    ("12105", "Vidarbha Express"): [
        ("CSMT", None, 0, 0, 0), ("KYN", 52, 55, 46, 1), ("NK", 195, 200, 128, 2),
        ("BSL", 375, 385, 160, 3), ("AK", 520, 525, 122, 2), ("BD", 610, 615, 77, 2),
        ("WR", 705, 708, 82, 1), ("NGP", 790, 805, 75, 3), ("G", 935, None, 118, 0),
    ],
    ("12002", "Bhopal Shatabdi"): [
        ("NDLS", None, 0, 0, 0), ("MTJ", 112, 114, 104, 1), ("AGC", 150, 155, 34, 2),
        ("GWL", 230, 233, 70, 1), ("VGLJ", 290, 298, 52, 3), ("BPL", 490, 495, 180, 2),
        ("RKMP", 520, None, 22, 0),
    ],
    ("12859", "Gitanjali Express"): [
        ("CSMT", None, 0, 0, 0), ("KYN", 50, 53, 44, 1), ("NK", 190, 195, 125, 2),
        ("BSL", 375, 380, 165, 2), ("AK", 510, 513, 120, 1), ("BD", 600, 605, 80, 2),
        ("NGP", 755, 765, 140, 3), ("G", 905, 907, 128, 1), ("DURG", 1020, 1025, 105, 2),
        ("R", 1060, 1065, 30, 2), ("BSP", 1180, 1195, 105, 5), ("JSG", 1390, 1395, 180, 2),
        ("ROU", 1460, 1468, 60, 3),
        ("CKP", 1560, 1565, 85, 2, False),    # technical halt (crew change): no passengers board
        ("TATA", 1640, 1650, 68, 3), ("KGP", 1760, 1765, 100, 2), ("HWH", 1860, None, 85, 0),
    ],
    # ── Fog Mode simulation trains. Numbers in the 098xx range and "(sim)" names: these are NOT real
    #    services, they exist so the connection scenarios have a Train 1 and alternatives to compare.
    ("09801", "Delhi–Nagpur Express (sim)"): [
        ("NZM", None, 0, 0, 0), ("MTJ", 118, 120, 105, 1), ("AGC", 165, 170, 40, 2),
        ("GWL", 250, 253, 72, 1), ("VGLJ", 315, 323, 55, 3), ("BPL", 545, 555, 200, 3),
        ("ET", 640, 650, 75, 3), ("BZU", 760, 762, 98, 1), ("NGP", 900, None, 125, 0),
    ],
    ("09811", "Nagpur–Gondia Intercity (sim)"): [
        ("NGP", None, 0, 0, 0), ("BRD", 55, 57, 48, 1), ("TMR", 85, 86, 25, 1), ("G", 125, None, 35, 0),
    ],
    ("09815", "Delhi–Gondia Fog Special (sim)"): [
        ("NDLS", None, 0, 0, 0), ("AGC", 180, 185, 160, 2), ("VGLJ", 345, 355, 145, 3),
        ("ET", 640, 650, 265, 3), ("NGP", 900, 915, 235, 3), ("G", 1040, None, 112, 0),
    ],
    ("09817", "Nagpur–Gondia Night Passenger (sim)"): [
        ("NGP", None, 0, 0, 0), ("BRD", 65, 67, 50, 1), ("TMR", 100, 101, 28, 1), ("G", 150, None, 40, 0),
    ],
}
NO_HISTORY = {"09817"}        # a brand-new service: the engine must cope with no learned figures

# Transfer time at interchanges (simulated, not verified station data): typical, fastest, slowest minutes.
TRANSFER_PROFILES = {"NGP": (12, 8, 20, 8), "G": (8, 5, 14, 5), "ET": (10, 6, 16, 7)}

USERS = [
    ("admin@railpulse.demo", "Control Room Admin", ADMIN),
    ("op.dakshin@railpulse.demo", "R. Sharma (Train Manager, 12722)", OPERATOR),
    ("op.rajdhani@railpulse.demo", "S. Iyer (Train Manager, 12951)", OPERATOR),
    ("op.vidarbha@railpulse.demo", "A. Khan (Train Manager, 12105)", OPERATOR),
    ("op.shatabdi@railpulse.demo", "K. Verma (Train Manager, 12002)", OPERATOR),
    ("op.gitanjali@railpulse.demo", "P. Das (Train Manager, 12859)", OPERATOR),
    ("passenger@railpulse.demo", "Priya (Passenger)", PASSENGER),
    ("op.fogsim@railpulse.demo", "Fog Lab crew (simulated trains)", OPERATOR),
]
OPERATOR_FOR = {"12722": "op.dakshin@railpulse.demo", "12951": "op.rajdhani@railpulse.demo",
                "12105": "op.vidarbha@railpulse.demo", "12002": "op.shatabdi@railpulse.demo",
                "12859": "op.gitanjali@railpulse.demo",
                "09801": "op.fogsim@railpulse.demo", "09811": "op.fogsim@railpulse.demo",
                "09815": "op.fogsim@railpulse.demo", "09817": "op.fogsim@railpulse.demo"}
AUTOPILOT_NAME = "Auto crew (simulated)"


def seed_reference(db: Session) -> None:
    for code, (name, city) in STATIONS.items():
        if db.get(Station, code) is None:
            db.add(Station(code=code, name=name, city=city))
    for (number, name), rows in ROUTES.items():
        if db.get(Train, number) is None:
            db.add(Train(number=number, name=name))
            for seq, row in enumerate(rows, start=1):
                code, arr, dep, run, halt = row[:5]
                commercial = row[5] if len(row) > 5 else True
                db.add(RouteStop(train_number=number, seq=seq, station_code=code, arr_offset_min=arr,
                                 dep_offset_min=dep, min_run_min=run, min_halt_min=halt, is_commercial=commercial))
    for email, name, role in USERS:
        if db.execute(select(User).where(User.email == email)).scalar_one_or_none() is None:
            db.add(User(email=email, name=name, role=role, password_hash=hash_password(DEMO_PASSWORD)))
    db.flush()                                    # stations exist before profiles point at them
    for code, (typical, lo, hi, platforms) in TRANSFER_PROFILES.items():
        if db.get(StationTransferProfile, code) is None:
            db.add(StationTransferProfile(station_code=code, transfer_min=typical, lo_min=lo, hi_min=hi,
                                          platforms=platforms, source="simulation", verified=False))
    if db.execute(select(User).where(User.email == AUTOPILOT_EMAIL)).scalar_one_or_none() is None:
        # The simulated crew can't log in: its password is random and never stored anywhere.
        db.add(User(email=AUTOPILOT_EMAIL, name=AUTOPILOT_NAME, role=OPERATOR,
                    password_hash=hash_password(secrets.token_urlsafe(24))))
    db.commit()
    mark_legacy_runs(db)
    seed_history(db)


def mark_legacy_runs(db: Session) -> None:
    """Journeys from before private demos existed were demo taps, not real crew reports: label them once so
    the engine never learns from them (they stay in the database, untouched otherwise)."""
    key = "legacy-runs-marked-v1"
    if db.execute(select(DemoRefresh).where(DemoRefresh.replaces == key)).first():
        return
    db.add(DemoRefresh(replaces=key, created_at=utcnow()))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return
    for run in db.execute(select(TrainRun).where(TrainRun.scenario.is_(None), TrainRun.sandbox_code.is_(None))).scalars():
        run.scenario = "legacy-demo"
        if run.status != "ARCHIVED":
            run.status = "ARCHIVED"
    db.commit()


# ───────────────────────────── past journeys (history) ─────────────────────────────

HISTORY_DAYS = 10        # simulated past journeys per train (see seed_history)


def _simulate(rng: random.Random, plan: list[StopPlan], late_at_start: int,
              effort: dict[int, float]) -> list[tuple[int, str, datetime]]:
    """One plausible past journey: (seq, kind, actual time) for every arrival and departure.
    A late train runs each section `effort` of the way from its scheduled to its fastest time
    (sections differ: some always run fast, like Chandrapur -> Ballarshah); on time it keeps to
    the timetable with a minute or two of noise."""
    out: list[tuple[int, str, datetime]] = []
    t = plan[0].sched_dep + timedelta(minutes=late_at_start)
    out.append((plan[0].seq, "dep", t))
    for prev, stop in zip(plan, plan[1:]):
        sched_run = (stop.sched_arr - prev.sched_dep).total_seconds() / 60
        late = (t - prev.sched_dep).total_seconds() / 60
        if late >= 5:
            run = sched_run - effort[stop.seq] * (sched_run - stop.min_run_min) + rng.uniform(-1.5, 1.5)
        else:
            run = sched_run + rng.uniform(-1, 2)
        t = t + timedelta(minutes=round(max(run, stop.min_run_min)))
        out.append((stop.seq, "arr", t))
        if stop.sched_dep is None:
            break
        sched_halt = (stop.sched_dep - stop.sched_arr).total_seconds() / 60
        halt = stop.min_halt_min + 0.5 * (sched_halt - stop.min_halt_min) + rng.uniform(-0.5, 0.5)
        dep = t + timedelta(minutes=max(stop.min_halt_min, round(halt)))
        t = max(dep, stop.sched_dep) if stop.is_commercial else dep   # never leave passengers early
        out.append((stop.seq, "dep", t))
    return out


def seed_history(db: Session, now: datetime | None = None) -> None:
    """Simulated past journeys, once per train (a marker row makes it idempotent and race-safe).
    Stored like any reported journey (archived runs + ACTUAL events, scenario "history"), so the
    engine learns from them exactly as it would from real crew reports."""
    now = (aware(now) or utcnow()).replace(second=0, microsecond=0)
    for (number, _name) in ROUTES:
        if number in NO_HISTORY:
            continue
        key = f"history2-{number}"
        if db.execute(select(DemoRefresh).where(DemoRefresh.replaces == key)).first():
            continue
        op = db.execute(select(User).where(User.email == OPERATOR_FOR[number])).scalar_one_or_none()
        if op is None:
            continue
        db.add(DemoRefresh(replaces=key, created_at=now))
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            continue
        rng = random.Random(f"railpulse-history-{number}")
        stops = route_stops(db, number)
        # How hard crews can push on each section (1 = always the fastest time); fixed per section.
        effort = {s.seq: rng.uniform(0.35, 0.8) for s in stops}
        if number == "12722":
            effort[7] = 0.9          # Chandrapur -> Ballarshah: scheduled 33, really ~13-15
        for day in range(HISTORY_DAYS, 0, -1):
            start = now - timedelta(days=day, minutes=rng.randint(0, 30))
            run = TrainRun(train_number=number, run_date=start.astimezone(IST).date(), scheduled_start=start,
                           operator_id=op.id, status="ARCHIVED", created_at=start - timedelta(hours=6),
                           scenario="history")
            db.add(run)
            db.flush()
            late = 0 if day % 4 == 0 else rng.randint(40, 150)   # most of these journeys ran late
            for seq, kind, at in _simulate(rng, plan_for(run, stops), late, effort):
                db.add(RunEvent(run_id=run.id, stop_seq=seq, event_type=ACTUAL, kind=kind, value_time=at,
                                created_by=op.id, created_at=at + timedelta(minutes=1)))
        db.commit()


# ───────────────────────────── journeys ─────────────────────────────

def operator_for(db: Session, number: str) -> User:
    return db.execute(select(User).where(User.email == OPERATOR_FOR[number])).scalar_one()


def new_run(db: Session, number: str, start: datetime, sandbox: str | None, scenario: str | None,
            clock_at: datetime | None = None, speed: float = 0.0, real_now: datetime | None = None) -> TrainRun:
    """A journey of `number` scheduled to leave at `start`, on a simulated journey clock at
    `clock_at` (default: the real time) running at `speed` (0 = paused until the crew acts)."""
    real_now = aware(real_now) or utcnow()
    run = TrainRun(train_number=number, run_date=start.astimezone(IST).date(), scheduled_start=start,
                   operator_id=operator_for(db, number).id, status="SCHEDULED", sandbox_code=sandbox,
                   scenario=scenario)
    set_clock(run, real_now, to=clock_at or real_now, speed=speed)
    run.clock_anchor_sim = aware(clock_at or real_now).replace(microsecond=0)   # may start in the past
    db.add(run)
    db.flush()
    plan = plan_for(run, route_stops(db, number))
    write_revisions(db, run.id, recompute(plan, {}, None), None, created_at=start - timedelta(hours=6))
    db.commit()
    return run


def attach_autopilot(db: Session, run: TrainRun, story: Story) -> None:
    """Script the whole journey for the simulated crew, from the same learned plan the engine uses."""
    stops = route_stops(db, run.train_number)
    plan = with_learned(plan_for(run, stops), learned_for(db, run, stops))
    run.autopilot = json.dumps(build_script(plan, story))
    run.autopilot_next = 0
    db.commit()


def record(db: Session, run: TrainRun, kind: str, seq: int, at: datetime, etype: str = ACTUAL,
           reason: str | None = None, value: datetime | None = None, user: User | None = None) -> dict:
    """Record something on a journey at journey time `at` (used by the demo stories and the test lab)."""
    user = user or operator_for(db, run.train_number)
    return apply_event(db, run, user, etype, kind, seq, value if value is not None else at, reason, now=at)


# Demo stories: (train, title shown in the app). Each builds one journey in a sandbox.
def _story_dakshin(db: Session, sandbox: str, now: datetime) -> TrainRun:
    """Driven by the reviewer: left Delhi on time, Agra due in 10 minutes. Clock waits for the crew."""
    run = new_run(db, "12722", now - timedelta(minutes=140), sandbox, "demo:12722", real_now=now)
    s = aware(run.scheduled_start)
    record(db, run, "dep", 1, s + timedelta(seconds=30))
    return run


def _story_rajdhani(db: Session, sandbox: str, now: datetime) -> TrainRun:
    """Driven by the reviewer: 7 hours in, delays recorded, a crew estimate for Kota."""
    run = new_run(db, "12951", now - timedelta(minutes=420), sandbox, "demo:12951", real_now=now)
    s = aware(run.scheduled_start)
    for seq, kind, minute in [(1, "dep", 5), (2, "arr", 27), (2, "dep", 30), (3, "arr", 183), (3, "dep", 185),
                              (4, "arr", 261), (4, "dep", 266)]:
        record(db, run, kind, seq, s + timedelta(minutes=minute))
    try:
        record(db, run, "arr", 6, now - timedelta(minutes=20), etype=OVERRIDE,
               value=s + timedelta(minutes=640), reason="Speed restriction near Kota")
    except Exception:  # noqa: BLE001 - the demo story should never block a reset
        db.rollback()
    return run


def _story_shatabdi(db: Session, sandbox: str, now: datetime) -> TrainRun:
    """Driven by the reviewer: leaves New Delhi in 15 minutes."""
    return new_run(db, "12002", now + timedelta(minutes=15), sandbox, "demo:12002", real_now=now)


def _story_vidarbha(db: Session, sandbox: str, now: datetime) -> TrainRun:
    """Autopilot at 1 real minute = 2 hours: late start, a signal failure the crew warns about, a typo fixed."""
    run = new_run(db, "12105", now + timedelta(minutes=6), sandbox, "demo:12105", speed=0, real_now=now)
    attach_autopilot(db, run, Story(
        start_late=22, start_reason="Late arrival of the rake from the yard",
        incidents={4: (18, "Signal failure near Bhusaval")}, warned={4: 3},
        typos={5: 6}, seed=f"vidarbha-{run.id}"))
    return run


def _story_gitanjali(db: Session, sandbox: str, now: datetime) -> TrainRun:
    """Autopilot at 1 real minute = 4 hours, 31-hour journey: a delay that appears later, a crew estimate
    that becomes impossible (needs review, then accepted), a technical halt, a typo fixed."""
    run = new_run(db, "12859", now + timedelta(minutes=10), sandbox, "demo:12859", speed=0, real_now=now)
    attach_autopilot(db, run, Story(
        incidents={6: (35, "Cattle on the track near Badnera"), 8: (40, "Loco fault, assisting loco attached")},
        estimates=[(7, 10, "arr", 12, "Slow running expected after Durg (track work)")],
        confirms=[(8, 10, "arr")],
        typos={15: 8}, seed=f"gitanjali-{run.id}"))
    return run


# Simulated-crew journeys wait until someone first opens them, then play at this speed
# (1 real minute = 2 or 4 journey hours), so a reviewer never finds them already finished.
AUTOPILOT_SPEED = {"12105": 120, "12859": 240}

DEMO_STORIES = {
    "12722": _story_dakshin, "12951": _story_rajdhani, "12002": _story_shatabdi,
    "12105": _story_vidarbha, "12859": _story_gitanjali,
}


def create_demo_runs(db: Session, now: datetime | None = None, sandbox: str = DEFAULT_SANDBOX) -> list[int]:
    """Archive this sandbox's journeys (history is kept) and start the demo stories again,
    relative to the real time. Other sandboxes are not touched."""
    now = (aware(now) or utcnow()).replace(second=0, microsecond=0)
    for email, name, _role in USERS:          # keep demo display names in line with USERS
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is not None and user.name != name:
            user.name = name
    for run in db.execute(select(TrainRun).where(TrainRun.status != "ARCHIVED",
                                                 TrainRun.sandbox_code == sandbox)).scalars():
        run.status = "ARCHIVED"
    db.commit()
    seed_history(db, now)          # databases created before history existed get it here
    get_sandbox(db, sandbox)
    return [story(db, sandbox, now).id for story in DEMO_STORIES.values()]


GUIDE_SCENARIO = "guide:12722"


def start_guide(db: Session, sandbox: str, now: datetime | None = None) -> TrainRun:
    """The guided demo's own journey of 12722 (the same starting point as the train manager's), so the
    walkthrough always starts fresh and never touches the journey in the loco pilot app.
    Any earlier walkthrough journey in this sandbox is archived (kept, never deleted)."""
    now = (aware(now) or utcnow()).replace(second=0, microsecond=0)
    for old in db.execute(select(TrainRun).where(TrainRun.sandbox_code == sandbox, TrainRun.scenario == GUIDE_SCENARIO,
                                                 TrainRun.status != "ARCHIVED")).scalars():
        old.status = "ARCHIVED"
    db.commit()
    get_sandbox(db, sandbox)
    run = new_run(db, "12722", now - timedelta(minutes=140), sandbox, GUIDE_SCENARIO, real_now=now)
    record(db, run, "dep", 1, aware(run.scheduled_start) + timedelta(seconds=30))
    return run


def restart_demo_story(db: Session, run: TrainRun, now: datetime | None = None) -> TrainRun:
    """Start this demo journey again from the beginning (the old one is archived)."""
    if run.scenario == GUIDE_SCENARIO:
        return start_guide(db, run.sandbox_code or DEFAULT_SANDBOX, now)
    now = (aware(now) or utcnow()).replace(second=0, microsecond=0)
    number = (run.scenario or "").split(":", 1)[-1]
    if number not in DEMO_STORIES:
        number = run.train_number
    run.status = "ARCHIVED"
    db.commit()
    return DEMO_STORIES[number](db, run.sandbox_code or DEFAULT_SANDBOX, now)


# ───────────────────────────── sandboxes ─────────────────────────────

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"     # no 0/O, 1/I/L: easy to read out


def normal_code(code: str | None) -> str:
    code = "".join(ch for ch in (code or "").upper() if ch.isalnum())[:12]
    return code or DEFAULT_SANDBOX


def get_sandbox(db: Session, code: str, create: bool = True) -> Sandbox | None:
    sb = db.get(Sandbox, code)
    if sb is None and create:
        sb = Sandbox(code=code, created_at=utcnow(), last_active_at=utcnow())
        db.add(sb)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            sb = db.get(Sandbox, code)
    return sb


def new_sandbox(db: Session, now: datetime | None = None) -> Sandbox:
    for _ in range(20):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if db.get(Sandbox, code) is None:
            sb = get_sandbox(db, code)
            create_demo_runs(db, now, code)
            return sb
    raise RuntimeError("Could not create a demo code.")


def touch(db: Session, code: str, now: datetime | None = None) -> None:
    """Remember that someone is using this demo (only written every couple of minutes)."""
    now = aware(now) or utcnow()
    sb = get_sandbox(db, code)
    if sb is not None and now - aware(sb.last_active_at) > timedelta(minutes=2):
        sb.last_active_at = now
        db.commit()


def refresh_demo_if_stale(db: Session, sandbox: str = DEFAULT_SANDBOX, now: datetime | None = None) -> bool:
    """Make sure the sandbox has its demo journeys. If nobody used it for `DEMO_AUTO_RESET_MINUTES`,
    start fresh ones (old ones are archived, never deleted). Returns True if this call started them.
    A unique demo_refreshes row lets exactly one of several concurrent requests do it."""
    now = aware(now) or utcnow()
    sb = get_sandbox(db, sandbox)
    active = db.execute(select(func.count(TrainRun.id)).where(TrainRun.sandbox_code == sandbox,
                                                              TrainRun.status != "ARCHIVED",
                                                              TrainRun.scenario.like("demo:%"))).scalar()
    stale = (settings.demo_auto_reset_min > 0 and sb is not None
             and now - aware(sb.last_active_at) >= timedelta(minutes=settings.demo_auto_reset_min))
    if active and not stale:
        touch(db, sandbox, now)
        return False
    newest = db.execute(select(func.max(TrainRun.id)).where(TrainRun.sandbox_code == sandbox)).scalar() or 0
    db.add(DemoRefresh(replaces=f"{sandbox}-after-run-{newest}", created_at=now))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    create_demo_runs(db, now, sandbox)
    sb = get_sandbox(db, sandbox)
    sb.last_active_at = now
    db.commit()
    return True


def seed_all(db: Session) -> None:
    seed_reference(db)
    refresh_demo_if_stale(db, DEFAULT_SANDBOX)
