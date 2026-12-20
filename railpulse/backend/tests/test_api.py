"""End-to-end API tests (in-memory SQLite, demo data seeded at startup)."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import engine
from app.main import app

PW = "railpulse123"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def dakshin_id(client, headers):
    runs = client.get("/api/runs", headers=headers).json()
    return next(r["id"] for r in runs if r["train"]["number"] == "12722")


def test_guest_can_read_but_must_log_in_to_write(client):
    runs = client.get("/api/runs")
    assert runs.status_code == 200 and runs.json()                       # no account needed to read
    run_id = runs.json()[0]["id"]
    assert client.get(f"/api/runs/{run_id}").status_code == 200
    assert client.get("/api/stations/NGP/board").status_code == 200
    r = client.post(f"/api/operator/runs/{run_id}/events", json={"event_type": "ACTUAL", "kind": "arr", "stop_seq": 2})
    assert r.status_code == 401                                          # writes still need a login
    assert client.get("/api/runs", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_run_list_has_a_route_strip(client):
    dakshin = next(r for r in client.get("/api/runs").json() if r["train"]["number"] == "12722")
    strip = dakshin["strip"]
    assert [s["code"] for s in strip][:2] == ["NZM", "AGC"] and strip[-1]["code"] == "SC"
    assert strip[0]["passed"] and not strip[-1]["passed"]               # demo: left Delhi, not yet at Agra
    assert sum(s["here"] for s in strip) <= 1


def test_next_station_check_after_departure(client):
    h = login(client, "op.shatabdi@railpulse.demo")
    run = next(r for r in client.get("/api/runs", headers=h).json() if r["train"]["number"] == "12002")
    view = client.get(f"/api/runs/{run['id']}", headers=h).json()
    assert view["next_check"] is None and view["clock"]["paused"]          # not departed yet; clock waits
    sched_dep = view["stops"][0]["sched_dep"]
    # Simulated clock: "it left at the timetable time" moves the journey clock forward to then.
    r = client.post(f"/api/operator/runs/{run['id']}/events", headers=h,
                    json={"event_type": "ACTUAL", "kind": "dep", "stop_seq": 1, "value_time": sched_dep})
    assert r.status_code == 200, r.text
    v = r.json()["run"]
    assert v["stops"][0]["dep"]["delay_min"] == 0 and v["clock"]["now"] >= sched_dep
    check = v["next_check"]
    assert check["name"] == "Mathura Jn" and check["after"] == "New Delhi" and check["value"]
    r = client.post(f"/api/operator/runs/{run['id']}/events", headers=h,      # "Looks right"
                    json={"event_type": "CONFIRM", "kind": "arr", "stop_seq": check["seq"]})
    assert r.status_code == 200 and r.json()["run"]["next_check"] is None
    trail = client.get(f"/api/runs/{run['id']}/trail", headers=h).json()
    assert trail[0]["type"] == "CONFIRM" and trail[0]["station"] == "Mathura Jn"


def test_wrong_password(client):
    r = client.post("/api/auth/login", json={"email": "passenger@railpulse.demo", "password": "nope"})
    assert r.status_code == 401


def test_passenger_can_read_but_not_write(client):
    h = login(client, "passenger@railpulse.demo")
    run_id = dakshin_id(client, h)
    view = client.get(f"/api/runs/{run_id}", headers=h).json()
    assert view["train"]["name"] == "Dakshin Express" and len(view["stops"]) == 9
    bpq = next(s for s in view["stops"] if s["code"] == "BPQ")
    assert bpq["run_slack_min"] == 20            # Chandrapur -> Ballarshah: scheduled 33, fastest 13
    assert view["stops"][0]["run_slack_min"] is None and view["stops"][-1]["halt_slack_min"] is None
    r = client.post(f"/api/operator/runs/{run_id}/events", headers=h,
                    json={"event_type": "ACTUAL", "kind": "arr", "stop_seq": 2})
    assert r.status_code == 403


def test_operator_of_another_train_is_blocked(client):
    h = login(client, "op.rajdhani@railpulse.demo")
    run_id = dakshin_id(client, h)
    r = client.post(f"/api/operator/runs/{run_id}/events", headers=h,
                    json={"event_type": "ACTUAL", "kind": "arr", "stop_seq": 2})
    assert r.status_code == 403


def test_operator_flow_cascade_trail_and_history(client):
    h = login(client, "op.dakshin@railpulse.demo")
    run_id = dakshin_id(client, h)

    # arriving before departing Jhansi's previous station is rejected (wrong order)
    r = client.post(f"/api/operator/runs/{run_id}/events", headers=h,
                    json={"event_type": "ACTUAL", "kind": "arr", "stop_seq": 3})
    assert r.status_code == 422

    # arrived at Agra now (the demo makes this ~5 min late) -> later stations change
    r = client.post(f"/api/operator/runs/{run_id}/events", headers=h,
                    json={"event_type": "ACTUAL", "kind": "arr", "stop_seq": 2,
                          "client_event_id": str(uuid.uuid4())})
    assert r.status_code == 200, r.text
    assert r.json()["run"]["position"].startswith("At Agra")

    # double tap with the same id is harmless
    cid = str(uuid.uuid4())
    body = {"event_type": "ACTUAL", "kind": "dep", "stop_seq": 2, "client_event_id": cid}
    assert client.post(f"/api/operator/runs/{run_id}/events", headers=h, json=body).status_code == 200
    again = client.post(f"/api/operator/runs/{run_id}/events", headers=h, json=body).json()
    assert again.get("duplicate") is True

    # preview writes nothing
    view = client.get(f"/api/runs/{run_id}", headers=h).json()
    jhansi = next(s for s in view["stops"] if s["code"] == "VGLJ")
    from datetime import datetime, timedelta
    # The timetable has 49 min of slack between Jhansi and Nagpur (halts + sections), so a
    # smaller estimate is absorbed before Nagpur. +60 reaches it: Nagpur 09:00 -> 09:11.
    later = (datetime.fromisoformat(jhansi["arr"]["value"]) + timedelta(minutes=60)).isoformat()
    ov = {"event_type": "OVERRIDE", "kind": "arr", "stop_seq": 3, "value_time": later, "reason": "Signal failure"}
    trail_before = len(client.get(f"/api/runs/{run_id}/trail", headers=h).json())
    pv = client.post(f"/api/operator/runs/{run_id}/preview", headers=h, json=ov).json()
    assert pv["preview"] and any(c["station"] == "Nagpur" for c in pv["changes"])
    assert len(client.get(f"/api/runs/{run_id}/trail", headers=h).json()) == trail_before

    # save the override -> source OPERATOR, trail shows who/what/why
    r = client.post(f"/api/operator/runs/{run_id}/events", headers=h, json=ov)
    assert r.status_code == 200, r.text
    jhansi = next(s for s in r.json()["run"]["stops"] if s["code"] == "VGLJ")
    assert jhansi["arr"]["source"] == "OPERATOR"
    trail = client.get(f"/api/runs/{run_id}/trail", headers=h).json()
    assert trail[0]["type"] == "OVERRIDE" and trail[0]["reason"] == "Signal failure"
    assert trail[0]["by"]["name"].startswith("R. Sharma") and trail[0]["impact"]

    # history for Nagpur shows the timetable first, then changes with causes
    hist = client.get(f"/api/runs/{run_id}/stops/5/history?kind=arr", headers=h).json()
    assert hist["revisions"][0]["source"] == "TIMETABLE"
    assert hist["revisions"][-1]["cause"]["type"] == "OVERRIDE"

    # an estimate earlier than physically possible is refused with the earliest time
    too_early = {"event_type": "OVERRIDE", "kind": "arr", "stop_seq": 4,
                 "value_time": jhansi["arr"]["value"], "reason": "Making up time"}
    r = client.post(f"/api/operator/runs/{run_id}/events", headers=h, json=too_early)
    assert r.status_code == 422 and "earliest" in r.json()["detail"]


def test_confirm_replaces_an_estimate_that_needs_review(client):
    h = login(client, "op.rajdhani@railpulse.demo")
    runs = client.get("/api/runs", headers=h).json()
    run_id = next(r["id"] for r in runs if r["train"]["number"] == "12951")
    view = client.get(f"/api/runs/{run_id}", headers=h).json()
    kota = next(s for s in view["stops"] if s["code"] == "KOTA")
    assert kota["arr"]["source"] == "OPERATOR"            # seeded crew estimate
    r = client.post(f"/api/operator/runs/{run_id}/events", headers=h,
                    json={"event_type": "CONFIRM", "kind": "arr", "stop_seq": kota["seq"]})
    assert r.status_code == 200, r.text
    kota = next(s for s in r.json()["run"]["stops"] if s["code"] == "KOTA")
    assert kota["arr"]["source"] in ("SYSTEM", "TIMETABLE")


def test_history_tables_are_append_only(client):
    with engine.connect() as conn:
        with pytest.raises(Exception):
            conn.execute(text("UPDATE run_events SET reason = 'tampered'"))
        with pytest.raises(Exception):
            conn.execute(text("DELETE FROM eta_revisions"))


def test_station_board_lists_trains(client):
    h = login(client, "passenger@railpulse.demo")
    board = client.get("/api/stations/NGP/board", headers=h).json()
    numbers = {t["train"]["number"] for t in board["trains"]}
    assert {"12722", "12105"} <= numbers


def test_register_passenger(client):
    r = client.post("/api/auth/register", json={"email": f"new{uuid.uuid4().hex[:6]}@gmail.com",
                                                "name": "New User", "password": "longenough1"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "PASSENGER"


def test_builtin_telemetry_stays_off_even_if_the_host_configures_opentelemetry(monkeypatch):
    # Vercel's runtime configures OpenTelemetry; FastAPI's native telemetry then crashed every request.
    import fastapi.telemetry._asgi as native

    monkeypatch.setattr(native, "_unconfigured", lambda provider: False)   # "a provider is configured"
    assert app._native_telemetry.enabled() is False


def test_run_view_shows_learned_section_times_and_best_case(client):
    h = login(client, "op.dakshin@railpulse.demo")
    run_id = dakshin_id(client, h)
    view = client.get(f"/api/runs/{run_id}", headers=h).json()
    bpq = next(s for s in view["stops"] if s["code"] == "BPQ")["section"]
    # Chandrapur -> Ballarshah: scheduled 33, fastest 13, and past late journeys took ~15
    assert bpq["scheduled_min"] == 33 and bpq["fastest_min"] == 13
    assert bpq["samples"] >= 3 and 13 <= bpq["typical_min"] < 20
    # Best case is only given where it is earlier than the likely time
    for s in view["stops"]:
        for side in ("arr", "dep"):
            p = s[side]
            if p["best"]:
                assert p["best"] < p["value"] and p["best_delay_min"] < p["delay_min"]
