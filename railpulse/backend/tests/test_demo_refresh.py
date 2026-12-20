"""Private demos (sandboxes): each starts its own journeys, refreshes itself after a quiet spell,
never touches another demo, and archived runs become read-only."""
from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import create_schema, make_engine, utcnow
from app.models import ACTUAL, DemoRefresh, Sandbox, TrainRun, User
from app.seed import DEMO_STORIES, create_demo_runs, new_sandbox, refresh_demo_if_stale, seed_reference, touch
from app.services import apply_event


@pytest.fixture()
def db(monkeypatch):
    monkeypatch.setattr(settings, "demo_auto_reset_min", 60)
    eng = make_engine("sqlite://")          # its own throwaway database, separate from the API tests
    create_schema(eng)
    with sessionmaker(bind=eng, expire_on_commit=False)() as session:
        seed_reference(session)
        create_demo_runs(session)
        yield session


def active_runs(db, sandbox="DEMO"):
    return list(db.execute(select(TrainRun).where(TrainRun.status != "ARCHIVED", TrainRun.sandbox_code == sandbox)
                           .order_by(TrainRun.id)).scalars())


def test_every_demo_story_is_created(db):
    runs = active_runs(db)
    assert sorted(r.train_number for r in runs) == sorted(DEMO_STORIES)
    assert all(r.clock_mode == "SIM" for r in runs)
    auto = {r.train_number for r in runs if r.autopilot}
    assert auto == {"12105", "12859"}                      # driven by the simulated crew


def test_recent_demo_is_left_alone(db):
    before = [r.id for r in active_runs(db)]
    assert refresh_demo_if_stale(db, now=utcnow() + timedelta(minutes=30)) is False
    assert [r.id for r in active_runs(db)] == before


def test_stale_demo_starts_fresh_journeys_and_archives_old_ones(db):
    old = [r.id for r in active_runs(db)]
    later = utcnow() + timedelta(hours=3)
    assert refresh_demo_if_stale(db, now=later) is True
    new = active_runs(db)
    assert len(new) == len(DEMO_STORIES) and not set(old) & {r.id for r in new}
    assert all(db.get(TrainRun, i).status == "ARCHIVED" for i in old)     # archived, never deleted
    dakshin = next(r for r in new if r.train_number == "12722")
    # the new story is told relative to the refresh time (Dakshin left Delhi 140 min earlier)
    assert abs((later - timedelta(minutes=140)) - dakshin.scheduled_start.replace(tzinfo=later.tzinfo)) < timedelta(minutes=1)


def test_concurrent_refresh_happens_only_once(db):
    newest = max(r.id for r in active_runs(db))
    db.add(DemoRefresh(replaces=f"DEMO-after-run-{newest}"))   # another request already claimed it
    db.commit()
    before = [r.id for r in active_runs(db)]
    assert refresh_demo_if_stale(db, now=utcnow() + timedelta(hours=3)) is False
    assert [r.id for r in active_runs(db)] == before


def test_activity_keeps_the_demo_alive(db):
    later = utcnow() + timedelta(minutes=50)
    touch(db, "DEMO", later)                     # someone used it 50 minutes later
    assert refresh_demo_if_stale(db, now=later + timedelta(minutes=40)) is False


def test_turned_off_with_zero(db, monkeypatch):
    monkeypatch.setattr(settings, "demo_auto_reset_min", 0)
    assert refresh_demo_if_stale(db, now=utcnow() + timedelta(days=3)) is False


def test_archived_run_is_read_only(db):
    dakshin = next(r for r in active_runs(db) if r.train_number == "12722")
    op = db.get(User, dakshin.operator_id)
    refresh_demo_if_stale(db, now=utcnow() + timedelta(hours=3))
    db.refresh(dakshin)
    with pytest.raises(HTTPException) as e:
        apply_event(db, dakshin, op, ACTUAL, "arr", 2, None, None)
    assert e.value.status_code == 409 and "archived" in e.value.detail


def test_two_reviewers_never_see_each_others_changes(db):
    a, b = new_sandbox(db), new_sandbox(db)
    assert a.code != b.code and len(a.code) == 6
    run_a = next(r for r in active_runs(db, a.code) if r.train_number == "12722")
    run_b = next(r for r in active_runs(db, b.code) if r.train_number == "12722")
    assert run_a.id != run_b.id
    op = db.get(User, run_a.operator_id)
    apply_event(db, run_a, op, ACTUAL, "arr", 2, None, None)
    from app.services import run_view
    assert run_view(db, run_a)["stops"][1]["arr"]["source"] == "ACTUAL"
    assert run_view(db, run_b)["stops"][1]["arr"]["source"] != "ACTUAL"     # B is untouched
    # resetting A archives only A's journeys
    create_demo_runs(db, sandbox=a.code)
    assert db.get(TrainRun, run_b.id).status != "ARCHIVED"
    assert db.get(TrainRun, run_a.id).status == "ARCHIVED"
    assert db.get(Sandbox, a.code) is not None
