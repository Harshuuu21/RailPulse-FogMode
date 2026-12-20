"""The demo simulation: journey clock, autopilot, private demos, test lab, and the maths endpoints."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.autopilot import Story, build_script
from app.clock import journey_now, set_clock
from app.db import create_schema, make_engine, utcnow
from app.engine import explain, recompute
from app.main import app
from app.models import EtaRevision, RunEvent, TrainRun
from app.seed import new_sandbox, seed_reference
from app.services import run_view, sync_autopilot
from tests.test_cascade import plan_dakshin, t

PW = "railpulse123"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    eng = make_engine("sqlite://")
    create_schema(eng)
    with sessionmaker(bind=eng, expire_on_commit=False)() as session:
        seed_reference(session)
        yield session


def login(client, email):
    return {"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': email, 'password': PW}).json()['token']}"}


# ───────────── journey clock ─────────────

def test_journey_clock_runs_pauses_and_never_goes_back():
    run = TrainRun(clock_mode="LIVE")
    real = datetime(2026, 12, 6, 6, 0, tzinfo=timezone.utc)
    assert journey_now(run, real) == real                                # live: the real clock
    set_clock(run, real, to=real, speed=120)
    assert journey_now(run, real + timedelta(minutes=1)) == real + timedelta(hours=2)   # 1 min = 2 h
    set_clock(run, real + timedelta(minutes=1), speed=0)                 # pause
    assert journey_now(run, real + timedelta(minutes=30)) == real + timedelta(hours=2)
    set_clock(run, real + timedelta(minutes=31), to=real)                # asking to go back is ignored
    assert journey_now(run, real + timedelta(minutes=40)) == real + timedelta(hours=2)


def test_skip_moves_to_just_before_the_next_event(client):
    code = client.post("/api/sandbox").json()["code"]
    h = {"X-Sandbox": code}
    dak = next(r for r in client.get("/api/runs", headers=h).json() if r["train"]["number"] == "12722")
    v = client.post(f"/api/runs/{dak['id']}/clock", headers=h, json={"action": "skip"}).json()
    agra = v["stops"][1]["arr"]["value"]
    assert datetime.fromisoformat(v["clock"]["now"]) == datetime.fromisoformat(agra) - timedelta(minutes=2)
    v = client.post(f"/api/runs/{dak['id']}/clock", headers=h, json={"action": "play", "speed": 240}).json()
    assert v["clock"]["speed"] == 240 and not v["clock"]["paused"]
    v = client.post(f"/api/runs/{dak['id']}/clock", headers=h, json={"action": "pause"}).json()
    assert v["clock"]["paused"]


def test_tapping_a_later_time_moves_a_simulated_clock_but_never_a_live_one(client):
    code = client.post("/api/sandbox").json()["code"]
    h = {"X-Sandbox": code, **login(client, "op.dakshin@railpulse.demo")}
    dak = next(r for r in client.get("/api/runs", headers=h).json() if r["train"]["number"] == "12722")
    v = client.get(f"/api/runs/{dak['id']}", headers=h).json()
    late = (datetime.fromisoformat(v["stops"][1]["sched_arr"]) + timedelta(minutes=30)).isoformat()
    r = client.post(f"/api/operator/runs/{dak['id']}/events", headers=h,
                    json={"event_type": "ACTUAL", "kind": "arr", "stop_seq": 2, "value_time": late})
    assert r.status_code == 200, r.text
    v = r.json()["run"]
    assert v["stops"][1]["arr"]["delay_min"] == 30 and v["clock"]["now"] == late


# ───────────── autopilot ─────────────

def test_autopilot_script_is_valid_and_ordered():
    plan = plan_dakshin()
    script = build_script(plan, Story(start_late=20, start_reason="Late rake", incidents={3: (15, "Signal")},
                                      warned={3: 2}, typos={4: 5}, seed="x"))
    times = [r["t"] for r in script]
    assert times == sorted(times)
    kinds = [(r["type"], r["kind"], r["seq"]) for r in script]
    assert ("OVERRIDE", "dep", 1) in kinds and ("OVERRIDE", "arr", 3) in kinds
    assert kinds.count(("ACTUAL", "arr", 4)) == 2                    # wrong, then corrected
    assert all(r["value"] <= r["t"] for r in script if r["type"] == "ACTUAL")   # never reports the future


def test_autopilot_plays_the_whole_journey_through_the_normal_validation(db):
    sb = new_sandbox(db)
    for number in ("12105", "12859"):
        run = db.execute(select(TrainRun).where(TrainRun.sandbox_code == sb.code, TrainRun.train_number == number,
                                                TrainRun.status != "ARCHIVED")).scalar_one()
        script = json.loads(run.autopilot)
        real = utcnow()
        assert not run.clock_speed                              # waits until someone opens it
        set_clock(run, real, speed=240)
        db.commit()
        for k in range(1, 60):                                  # polling every 30 s while it runs
            sync_autopilot(db, run, real + timedelta(seconds=30 * k))
        events = list(db.execute(select(RunEvent).where(RunEvent.run_id == run.id)).scalars())
        assert len(events) == len(script) and run.status == "COMPLETED"
        assert all(e.created_by != run.operator_id for e in events)     # posted by the simulated crew
    gitanjali = db.execute(select(TrainRun).where(TrainRun.sandbox_code == sb.code,
                                                  TrainRun.train_number == "12859")).scalar_one()
    flagged = db.execute(select(EtaRevision).where(EtaRevision.run_id == gitanjali.id,
                                                   EtaRevision.needs_review.is_(True))).first()
    assert flagged is not None                                          # the story includes a needs-review


def test_autopilot_reports_are_never_posted_twice(db):
    sb = new_sandbox(db)
    run = db.execute(select(TrainRun).where(TrainRun.sandbox_code == sb.code, TrainRun.train_number == "12105")).scalar_one()
    set_clock(run, utcnow(), speed=120)
    db.commit()
    later = utcnow() + timedelta(minutes=3)
    sync_autopilot(db, run, later)
    n = db.query(RunEvent).filter(RunEvent.run_id == run.id).count()
    run.autopilot_next = 0                                    # as if another request had not seen it yet
    db.commit()
    sync_autopilot(db, run, later)
    assert db.query(RunEvent).filter(RunEvent.run_id == run.id).count() == n


def test_crew_can_take_over_from_the_autopilot(client):
    code = client.post("/api/sandbox").json()["code"]
    h = {"X-Sandbox": code, **login(client, "op.vidarbha@railpulse.demo")}
    vid = next(r for r in client.get("/api/runs", headers=h).json() if r["train"]["number"] == "12105")
    v = client.post(f"/api/operator/runs/{vid['id']}/takeover", headers=h).json()
    assert v["autopilot"] is None and v["clock"]["paused"]


# ───────────── private demos ─────────────

def test_changes_are_refused_from_another_demo(client):
    mine = client.post("/api/sandbox").json()["code"]
    other = client.post("/api/sandbox").json()["code"]
    h = login(client, "op.dakshin@railpulse.demo")
    dak = next(r for r in client.get("/api/runs", headers={"X-Sandbox": mine}).json()
               if r["train"]["number"] == "12722")
    r = client.post(f"/api/operator/runs/{dak['id']}/events", headers={**h, "X-Sandbox": other},
                    json={"event_type": "ACTUAL", "kind": "arr", "stop_seq": 2})
    assert r.status_code == 403 and "another demo" in r.json()["detail"]
    assert client.get(f"/api/runs/{dak['id']}", headers={"X-Sandbox": other}).status_code == 200   # reading is fine
    assert client.get(f"/api/sandbox/{mine}").json()["journeys"] >= 5
    assert client.get("/api/sandbox/NOPE99").status_code == 404


def test_restart_gives_a_fresh_journey(client):
    code = client.post("/api/sandbox").json()["code"]
    h = {"X-Sandbox": code}
    vid = next(r for r in client.get("/api/runs", headers=h).json() if r["train"]["number"] == "12105")
    new_id = client.post(f"/api/runs/{vid['id']}/restart", headers=h).json()["run_id"]
    assert new_id != vid["id"]
    assert client.get(f"/api/runs/{vid['id']}").json()["status"] == "ARCHIVED"


def test_guided_demo_gets_its_own_fresh_journey_hidden_from_passengers(client):
    code = client.post("/api/sandbox").json()["code"]
    h = {"X-Sandbox": code}
    official = next(r for r in client.get("/api/runs", headers=h).json() if r["train"]["number"] == "12722")
    first = client.post("/api/guide", headers=h).json()["run_id"]
    second = client.post("/api/guide", headers=h).json()["run_id"]
    assert len({official["id"], first, second}) == 3
    # Starting again archives the earlier walkthrough, never the loco pilot app's own journey.
    assert client.get(f"/api/runs/{first}", headers=h).json()["status"] == "ARCHIVED"
    assert client.get(f"/api/runs/{official['id']}", headers=h).json()["status"] != "ARCHIVED"
    # Same starting point as the train manager's journey: left Delhi on time, Agra next.
    v = client.get(f"/api/runs/{second}", headers=h).json()
    assert v["scenario"] == "guide:12722" and v["stops"][0]["dep"]["source"] == "ACTUAL"
    assert v["stops"][1]["arr"]["source"] != "ACTUAL"
    # Passengers and station boards see only the real journey, once.
    assert [r["id"] for r in client.get("/api/runs", headers=h).json() if r["train"]["number"] == "12722"] == [official["id"]]
    board = [r["run_id"] for r in client.get("/api/stations/AGC/board", headers=h).json()["trains"]]
    assert official["id"] in board and second not in board
    # The train manager can report on it, and Restart gives another fresh walkthrough.
    op = {**h, **login(client, "op.dakshin@railpulse.demo")}
    assert any(r["id"] == second for r in client.get("/api/operator/runs", headers=op).json())
    r = client.post(f"/api/operator/runs/{second}/events", headers=op,
                    json={"event_type": "ACTUAL", "kind": "arr", "stop_seq": 2, "value_time": v["stops"][1]["arr"]["value"]})
    assert r.status_code == 200, r.text
    third = client.post(f"/api/runs/{second}/restart", headers=h).json()["run_id"]
    assert client.get(f"/api/runs/{third}", headers=h).json()["scenario"] == "guide:12722"


# ───────────── test lab ─────────────

def test_every_lab_case_passes_its_own_checks(client):
    code = client.post("/api/sandbox").json()["code"]
    h = {"X-Sandbox": code}
    cases = client.get("/api/lab").json()
    assert len(cases) >= 20
    for case in cases:
        r = client.post(f"/api/lab/{case['id']}", headers=h)
        assert r.status_code == 200, (case["id"], r.text)
        res = r.json()
        assert res["checks"] and res["passed"], (case["id"], [c for c in res["checks"] if not c["ok"]])
    # lab journeys stay out of the main lists
    assert all(not (r["scenario"] or "").startswith("lab:") for r in client.get("/api/runs", headers=h).json())


# ───────────── the maths ─────────────

def test_whatif_gives_likely_and_best_with_working(client):
    w = client.post("/api/whatif", json={"train": "12722", "seq": 2, "kind": "arr", "delay": 50}).json()
    by = {s["code"]: s for s in w["stops"]}
    assert by["AGC"]["likely"]["arr"]["delay_min"] == 50
    assert by["NGP"]["best"]["arr"]["delay_min"] == 0 < by["NGP"]["likely"]["arr"]["delay_min"]
    assert by["BPQ"]["likely"]["arr"]["delay_min"] == 0
    assert "won back" in by["VGLJ"]["why"]["arr"]["text"]
    assert client.post("/api/whatif", json={"train": "12722", "seq": 99, "delay": 5}).status_code == 422


def test_insights_backtest_scores_each_method(client):
    j = client.get("/api/insights/12722").json()
    assert j["journeys"] >= 3 and len(j["sections"]) == 8
    m = j["backtest"]["methods"]
    assert m["likely"]["all"] < m["best"]["all"] < m["timetable"]["all"]
    assert client.get("/api/trains").json()[0]["stops"]


def test_explain_redoes_each_step():
    plan = plan_dakshin()
    from app.engine import StopFacts
    preds = recompute(plan, {1: StopFacts(actual_dep=t(0, 18, 30))}, None)
    why = explain(plan, preds, {p.seq: p.station_code for p in plan})
    assert why[2]["arr"]["rule"] == "recover" and why[2]["arr"]["won_back"] == 10
    assert why[1]["dep"]["rule"] == "actual"


def test_export_has_the_raw_data(client):
    run = client.get("/api/runs").json()[0]
    data = client.get(f"/api/runs/{run['id']}/export").json()
    assert data["timetable"] and "events" in data and "eta_revisions" in data


def test_old_demo_journeys_never_teach_the_model(db):
    from app.models import ACTUAL as A, TrainRun as TR
    from app.seed import mark_legacy_runs, operator_for
    from app.services import history_filter
    old = TR(train_number="12722", run_date=utcnow().date(), scheduled_start=utcnow() - timedelta(days=2),
             operator_id=operator_for(db, "12722").id, status="RUNNING")
    db.add(old)
    db.commit()
    # mark_legacy_runs already ran once at seeding; a run created before it (as on production) gets labelled
    from app.models import DemoRefresh
    db.query(DemoRefresh).filter(DemoRefresh.replaces == "legacy-runs-marked-v1").delete()
    db.commit()
    mark_legacy_runs(db)
    db.refresh(old)
    assert old.scenario == "legacy-demo" and old.status == "ARCHIVED"
    learnable = db.execute(select(TR.id).where(history_filter(), TR.train_number == "12722")).scalars().all()
    assert old.id not in learnable and len(learnable) == 10


def test_simulated_crew_journey_starts_when_first_opened(client):
    code = client.post("/api/sandbox").json()["code"]
    h = {"X-Sandbox": code}
    vid = next(r for r in client.get("/api/runs", headers=h).json() if r["train"]["number"] == "12105")
    assert vid["clock"]["paused"]                                   # nobody has opened it yet
    v = client.get(f"/api/runs/{vid['id']}", headers=h).json()
    assert v["clock"]["speed"] == 120 and not v["clock"]["paused"]  # opening it starts the journey
