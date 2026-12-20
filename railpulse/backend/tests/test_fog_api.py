"""Fog Mode API: protected journeys, guest ownership, controls, Plan B switch, sharing, alerts, Judge Mode."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def guest(sandbox: str | None = None) -> dict:
    return {"X-Guest-Key": f"guest-{uuid.uuid4().hex}", "X-Sandbox": sandbox or f"FT{uuid.uuid4().hex[:6].upper()}"}


@pytest.fixture(scope="module")
def judge(client):
    """One Judge Mode story played to the end; shared by the tests that only read from it."""
    h = guest()
    r = client.post("/api/fog/scenarios?kind=JUDGE", headers=h)
    assert r.status_code == 200, r.text
    start = r.json()
    steps = []
    for _ in range(start["scenario"]["judge_steps"] - 1):
        s = client.post(f"/api/fog/judge/{start['scenario']['id']}/next", headers=h)
        assert s.status_code == 200, s.text
        steps.append(s.json())
    return {"h": h, "start": start, "steps": steps}


def test_judge_story_rises_then_confirms_the_miss_by_evidence(judge):
    first = judge["start"]["view"]
    assert first["connection"]["risk_level"] == "LIKELY_SAFE"
    assert first["connection_outcome"] == "PENDING"
    levels = [s["view"]["connection"]["risk_level"] for s in judge["steps"]]
    assert "WATCH" in levels and "CRITICAL" in levels
    assert any(s["view"]["fog"]["fog_mode"] for s in judge["steps"])           # a missing report turns Fog Mode on
    last = judge["steps"][-1]["view"]
    assert last["connection_outcome"] == "MISSED_CONFIRMED"                    # from both reported times
    assert last["plan_b"]["recommended_id"] is not None
    cmp = judge["steps"][-1]["compare"]
    assert cmp["timetable"]["first_warning"] is None                           # the printed timetable never warns
    assert cmp["fog_mode"]["first_warning"] < cmp["constant"]["first_warning"]  # Fog Mode warns earlier


def test_judge_next_after_the_end_is_refused(client, judge):
    r = client.post(f"/api/fog/judge/{judge['start']['scenario']['id']}/next", headers=judge["h"])
    assert r.status_code == 409


def test_alerts_are_idempotent_and_read_state_is_kept(client, judge):
    h = judge["h"]
    a1 = client.get("/api/alerts", headers=h).json()
    a2 = client.get("/api/alerts", headers=h).json()                          # re-evaluates: no duplicates
    assert [x["id"] for x in a1["items"]] == [x["id"] for x in a2["items"]]
    titles = [x["title"] for x in a1["items"] if x["push"]]
    assert titles.count("Connection missed") == 1
    assert a1["unread"] > 0
    one = a1["items"][0]["id"]
    assert client.post(f"/api/alerts/{one}/read", headers=h).status_code == 200
    assert client.post("/api/alerts/read-all", headers=h).status_code == 200
    assert client.get("/api/alerts", headers=h).json()["unread"] == 0


def test_journeys_belong_to_their_guest_key(client, judge):
    jid = judge["start"]["view"]["id"]
    sandbox = judge["h"]["X-Sandbox"]
    assert client.get(f"/api/journeys/{jid}", headers=judge["h"]).status_code == 200
    other = guest(sandbox)
    assert client.get(f"/api/journeys/{jid}", headers=other).status_code == 404
    assert client.get("/api/journeys", headers=other).json() == []
    assert client.get("/api/alerts", headers=other).json()["items"] == []
    assert client.get(f"/api/journeys/{jid}", headers={"X-Sandbox": sandbox}).status_code == 404
    assert client.get("/api/journeys", headers={"X-Guest-Key": "short", "X-Sandbox": sandbox}).status_code == 400


def test_share_link_is_read_only_redacted_and_revocable(client, judge):
    h, jid = judge["h"], judge["start"]["view"]["id"]
    token = client.post(f"/api/journeys/{jid}/share", headers=h).json()["token"]
    s = client.get(f"/api/share/{token}")                                     # no key, no login
    assert s.status_code == 200
    body = s.json()
    assert body["label"] and "p_miss" in body
    assert "id" not in body and "guest_key_hash" not in str(body)
    assert client.delete(f"/api/journeys/{jid}/share", headers=h).status_code == 200
    assert client.get(f"/api/share/{token}").status_code == 404


def test_lab_controls_pause_resume_stop_and_switch(client):
    h = guest()
    d = client.post("/api/fog/scenarios?kind=LAB", headers=h).json()
    sc, jid = d["scenario"], d["view"]["id"]
    v = client.post(f"/api/fog/scenarios/{sc['id']}/act", headers=h,
                    json={"action": "report_next", "params": {"delay": 40}}).json()["view"]
    assert v["connection"]["p_miss"] is not None
    assert client.post(f"/api/journeys/{jid}/resume", headers=h).status_code == 409   # not paused yet
    assert client.post(f"/api/journeys/{jid}/pause", headers=h).json()["journey_status"] == "PAUSED"
    assert client.post(f"/api/journeys/{jid}/resume", headers=h).json()["journey_status"] == "MONITORING"
    # Switching to a train that isn't an alternative is refused; switching to a feasible one is recorded.
    assert client.post(f"/api/journeys/{jid}/switch", headers=h, json={"run_id": 999999}).status_code == 422
    opts = [o for o in v["plan_b"]["options"] if o["feasible"] and not o["is_current"]]
    assert opts
    sw = client.post(f"/api/journeys/{jid}/switch", headers=h, json={"run_id": opts[0]["run_id"]})
    assert sw.status_code == 200, sw.text
    assert sw.json()["connection_outcome"] == "SWITCHED" and sw.json()["t2"]["run_id"] == opts[0]["run_id"]
    tl = client.get(f"/api/journeys/{jid}/timeline", headers=h).json()["items"]
    assert any("Switched to" in (i.get("text") or i.get("title") or "") for i in tl)
    assert client.post(f"/api/journeys/{jid}/stop", headers=h).json()["journey_status"] == "STOPPED"
    assert client.post(f"/api/journeys/{jid}/pause", headers=h).status_code == 409


def test_patch_validates_transfer_settings(client):
    h = guest()
    jid = client.post("/api/fog/scenarios?kind=LAB", headers=h).json()["view"]["id"]
    assert client.patch(f"/api/journeys/{jid}", headers=h, json={"buffer_min": 500}).status_code == 422
    assert client.patch(f"/api/journeys/{jid}", headers=h, json={"transfer_preset": "ROCKET"}).status_code == 422
    v = client.patch(f"/api/journeys/{jid}", headers=h, json={"transfer_preset": "LUGGAGE", "buffer_min": 20})
    assert v.status_code == 200, v.text
    assert v.json()["connection"]["required_min"] >= 20


def test_create_journey_validates_the_connection(client):
    h = {"X-Guest-Key": f"guest-{uuid.uuid4().hex}"}                       # the default (live) sandbox
    cands = client.get("/api/journeys/candidates", headers=h).json()
    assert cands, "the seeded live trains should offer at least one connection"
    assert not any(x["t1"]["number"].startswith("098") for x in cands)       # scenario trains are not offered
    c = cands[0]
    bad = client.post("/api/journeys", headers=h, json={"t1_run_id": c["t1"]["run_id"], "t2_run_id": c["t1"]["run_id"],
                                                         "interchange": c["interchange"]["code"],
                                                         "destination": c["destinations"][-1]["code"]})
    assert bad.status_code == 422
    ok = client.post("/api/journeys", headers=h, json={"t1_run_id": c["t1"]["run_id"], "t2_run_id": c["t2"]["run_id"],
                                                        "interchange": c["interchange"]["code"],
                                                        "destination": c["destinations"][-1]["code"]})
    assert ok.status_code == 200, ok.text
    assert client.post("/api/journeys", json={"t1_run_id": 1, "t2_run_id": 2, "interchange": "NGP",
                                              "destination": "G"}).status_code == 401  # no key, no login


def test_fog_trains_stay_out_of_public_lists(client):
    h = guest()
    client.post("/api/fog/scenarios?kind=LAB", headers=h)
    runs = client.get("/api/runs", headers={"X-Sandbox": h["X-Sandbox"]}).json()
    assert not any(r["train"]["number"] in {"09801", "09811", "09815", "09817"} for r in runs)
    board = client.get("/api/stations/NGP/board", headers={"X-Sandbox": h["X-Sandbox"]}).json()
    assert "09801" not in str(board)


def test_backtest_endpoint_is_labelled_as_simulation(client):
    r = client.get("/api/fog/backtest?n=30")
    assert r.status_code == 200
    d = r.json()
    assert "Not a real-world accuracy claim" in d["label"]
    assert set(d["methods"]) == {"timetable", "constant", "fog_mode"}
    assert client.get("/api/fog/backtest?n=5").status_code == 422
