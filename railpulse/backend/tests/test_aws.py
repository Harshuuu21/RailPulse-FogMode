"""SMS / email alerts through Amazon SNS (with a fake SNS client), and the AWS Lambda entry points."""
import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import notify
from app.config import settings
from app.main import app


class FakeSns:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def publish(self, **kw):
        if self.fail:
            raise RuntimeError("SNS is down")
        self.calls.append(("publish", kw))
        return {"MessageId": f"m-{len(self.calls)}"}

    def subscribe(self, **kw):
        self.calls.append(("subscribe", kw))
        return {"SubscriptionArn": f"arn:aws:sns:ap-south-1:123456789012:RailPulse:{uuid.uuid4()}"}

    def unsubscribe(self, **kw):
        self.calls.append(("unsubscribe", kw))


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def sns():
    fake = FakeSns()
    notify.set_driver(notify.SnsDriver(client=fake, topic_arn="arn:aws:sns:ap-south-1:123456789012:RailPulse"))
    yield fake
    notify.set_driver(notify.LogDriver())


def guest():
    return {"X-Guest-Key": f"guest-{uuid.uuid4().hex}", "X-Sandbox": f"AW{uuid.uuid4().hex[:6].upper()}"}


def judge(client, h):
    d = client.post("/api/fog/scenarios?kind=JUDGE", headers=h).json()
    return d["scenario"]["id"], d["view"]["id"]


def play(client, h, sid, n):
    for _ in range(n):
        assert client.post(f"/api/fog/judge/{sid}/next", headers=h).status_code == 200


def sms_calls(fake):
    return [kw for name, kw in fake.calls if name == "publish" and "PhoneNumber" in kw]


def test_push_alerts_go_out_by_sms_once(client, sns):
    h = guest()
    sid, jid = judge(client, h)
    r = client.post(f"/api/journeys/{jid}/contacts", headers=h, json={"channel": "SMS", "address": "98765 43210"})
    assert r.status_code == 200, r.text
    assert r.json()["masked"] == "+91 ••••• 3210" and "98765" not in r.text      # never echoed in full
    play(client, h, sid, 4)                                                    # fog, Bhopal late, silence
    sent = sms_calls(sns)
    assert sent, "push alerts should have been sent"
    assert all(kw["PhoneNumber"] == "+919876543210" for kw in sent)
    assert all(kw["MessageAttributes"]["AWS.SNS.SMS.SMSType"]["StringValue"] == "Transactional" for kw in sent)
    assert all(kw["Message"].startswith("RailPulse") and len(kw["Message"]) <= notify.SMS_MAX_CHARS for kw in sent)
    assert all(kw["Message"].isascii() for kw in sent)                         # GSM-friendly, 160 chars a segment
    alerts = client.get("/api/alerts", headers=h).json()["items"]              # re-evaluates: nothing re-sent
    assert len(sms_calls(sns)) == len(sent)
    pushed = [a for a in alerts if a["push"]]
    assert all(a["deliveries"] and a["deliveries"][0]["status"] == "SENT" for a in pushed)
    assert all(not a["deliveries"] for a in alerts if not a["push"])          # quiet updates are never sent
    tl = client.get(f"/api/journeys/{jid}/timeline", headers=h).json()["items"]
    assert any(i["type"] == "DELIVERY" and "Amazon SNS" in i["text"] for i in tl)


def test_email_uses_topic_with_journey_filter(client, sns):
    h = guest()
    sid, jid = judge(client, h)
    r = client.post(f"/api/journeys/{jid}/contacts", headers=h, json={"channel": "EMAIL", "address": "Family@Example.com"})
    assert r.status_code == 200 and r.json()["status"] == "PENDING_CONFIRMATION"
    sub = next(kw for name, kw in sns.calls if name == "subscribe")
    assert sub["Protocol"] == "email" and sub["Endpoint"] == "family@example.com"
    assert json.loads(sub["Attributes"]["FilterPolicy"]) == {"journey": [jid]}
    play(client, h, sid, 3)
    mails = [kw for name, kw in sns.calls if name == "publish" and "TopicArn" in kw]
    assert mails and all(kw["MessageAttributes"]["journey"]["StringValue"] == jid for kw in mails)
    cid = r.json()["id"]
    assert client.delete(f"/api/journeys/{jid}/contacts/{cid}", headers=h).status_code == 200
    assert any(name == "unsubscribe" for name, _ in sns.calls)


def test_contact_validation_limits_and_ownership(client, sns):
    h = guest()
    _, jid = judge(client, h)
    url = f"/api/journeys/{jid}/contacts"
    assert client.post(url, headers=h, json={"channel": "SMS", "address": "12345"}).status_code == 422
    assert client.post(url, headers=h, json={"channel": "EMAIL", "address": "not-an-email"}).status_code == 422
    assert client.post(url, headers=h, json={"channel": "FAX", "address": "+919876543210"}).status_code == 422
    assert client.post(url, headers=h, json={"channel": "SMS", "address": "+919876543210"}).status_code == 200
    assert client.post(url, headers=h, json={"channel": "SMS", "address": "+91 98765-43210"}).status_code == 409
    assert client.post(url, headers=h, json={"channel": "SMS", "address": "+447700900123"}).status_code == 200
    assert client.post(url, headers=h, json={"channel": "SMS", "address": "+14155550100"}).status_code == 200
    assert client.post(url, headers=h, json={"channel": "SMS", "address": "+61400000000"}).status_code == 409  # max 3
    other = {"X-Guest-Key": f"guest-{uuid.uuid4().hex}", "X-Sandbox": h["X-Sandbox"]}
    assert client.get(url, headers=other).status_code == 404
    listed = client.get(url, headers=h).json()
    assert len(listed["contacts"]) == 3 and listed["status"]["driver"] == "sns"
    assert "9876543210" not in json.dumps(listed)


def test_test_message_and_daily_limit(client, sns, monkeypatch):
    h = guest()
    sid, jid = judge(client, h)
    cid = client.post(f"/api/journeys/{jid}/contacts", headers=h,
                      json={"channel": "SMS", "address": "+919000000001"}).json()["id"]
    t = client.post(f"/api/journeys/{jid}/contacts/{cid}/test", headers=h)
    assert t.status_code == 200 and t.json()["status"] == "SENT" and t.json()["alert_id"] is None
    monkeypatch.setattr(settings, "sms_daily_limit", 1)
    play(client, h, sid, 4)
    assert len(sms_calls(sns)) == 1                                            # only the test message went out
    assert client.post(f"/api/journeys/{jid}/contacts/{cid}/test", headers=h).status_code == 429
    items = client.get("/api/alerts", headers=h).json()["items"]
    assert any(d["status"] == "SKIPPED" for a in items for d in a["deliveries"])


def test_paused_or_removed_contacts_get_nothing(client, sns):
    h = guest()
    sid, jid = judge(client, h)
    cid = client.post(f"/api/journeys/{jid}/contacts", headers=h,
                      json={"channel": "SMS", "address": "+919000000002"}).json()["id"]
    client.post(f"/api/journeys/{jid}/pause", headers=h)
    play(client, h, sid, 3)
    assert sms_calls(sns) == []
    client.post(f"/api/journeys/{jid}/resume", headers=h)                      # what changed is reported once
    after_resume = len(sms_calls(sns))
    assert after_resume <= 1
    client.delete(f"/api/journeys/{jid}/contacts/{cid}", headers=h)
    play(client, h, sid, 2)
    assert len(sms_calls(sns)) == after_resume


def test_sns_failure_is_recorded_not_raised(client):
    notify.set_driver(notify.SnsDriver(client=FakeSns(fail=True), topic_arn="arn:aws:sns:ap-south-1:1:RailPulse"))
    try:
        h = guest()
        sid, jid = judge(client, h)
        client.post(f"/api/journeys/{jid}/contacts", headers=h, json={"channel": "SMS", "address": "+919000000003"})
        r = client.post(f"/api/fog/judge/{sid}/next", headers=h)
        assert r.status_code == 200
        play(client, h, sid, 2)
        items = client.get("/api/alerts", headers=h).json()["items"]
        assert any(d["status"] == "FAILED" for a in items for d in a["deliveries"])
    finally:
        notify.set_driver(notify.LogDriver())


def test_log_driver_is_the_default_and_sends_nothing(client):
    notify.set_driver(None)
    assert notify.get_driver().name == ("sns" if settings.notify_driver == "sns" else "log")
    assert client.get("/api/notify/status").json()["driver"] == "log"


# ───────────── AWS Lambda entry points ─────────────

def test_lambda_api_handler_serves_http_api_events(client):
    from app.aws_lambda import api_handler

    event = {"version": "2.0", "routeKey": "$default", "rawPath": "/api/health", "rawQueryString": "",
             "headers": {"host": "x.execute-api.ap-south-1.amazonaws.com"},
             "requestContext": {"http": {"method": "GET", "path": "/api/health", "sourceIp": "1.2.3.4",
                                         "protocol": "HTTP/1.1"}, "stage": "$default"},
             "isBase64Encoded": False}
    out = api_handler(event, {})
    assert out["statusCode"] == 200 and json.loads(out["body"])["status"] == "ok"


def test_lambda_monitor_handler_evaluates_watched_journeys(client):
    from app.aws_lambda import monitor_handler

    h = guest()
    judge(client, h)
    out = monitor_handler({}, {})
    assert out["evaluated"] >= 1 and out["failed"] == 0


def test_lambda_requirements_match_the_app():
    root = Path(__file__).resolve().parents[2]

    def names(p):
        return {line.split("#")[0].strip().split("=")[0].split(">")[0].split("<")[0].split("[")[0].lower()
                for line in p.read_text().splitlines() if line.split("#")[0].strip()}
    app_deps = names(root / "requirements.txt") - {"uvicorn"}
    lambda_deps = names(root / "backend" / "requirements.txt")
    assert app_deps <= lambda_deps and "mangum" in lambda_deps


def test_init_handler_answers_cloudformation(monkeypatch):
    """The console stack's one-time DB setup always reports back to CloudFormation."""
    import json
    import urllib.request

    from app import aws_lambda

    sent = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: sent.append(req))
    event = {"RequestType": "Create", "ResponseURL": "https://example.invalid/cfn", "StackId": "s",
             "RequestId": "r", "LogicalResourceId": "DbInit"}
    assert aws_lambda.init_handler(event, None) == "SUCCESS"
    body = json.loads(sent[0].data)
    assert body["Status"] == "SUCCESS" and body["LogicalResourceId"] == "DbInit"
    assert sent[0].get_method() == "PUT"

    sent.clear()
    assert aws_lambda.init_handler({**event, "RequestType": "Delete", "PhysicalResourceId": "x"}, None) == "SUCCESS"
    assert json.loads(sent[0].data)["PhysicalResourceId"] == "x"


def test_website_served_from_the_api_lambda(tmp_path, monkeypatch):
    """STATIC_DIR: one address serves the built site (SPA fallback) and the API."""
    import importlib

    (tmp_path / "index.html").write_text("<html>railpulse</html>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    from fastapi.testclient import TestClient

    import app.main as main_mod

    main_mod = importlib.reload(main_mod)
    try:
        c = TestClient(main_mod.app)
        assert c.get("/api/health").json()["status"] == "ok"
        assert "railpulse" in c.get("/").text
        assert "railpulse" in c.get("/fog/judge").text           # SPA deep link
        assert c.get("/assets/app.js").text == "console.log(1)"
        assert c.get("/api/nope").status_code == 404
        assert "railpulse" in c.get("/../../etc/passwd").text    # no escape from STATIC_DIR
    finally:
        monkeypatch.delenv("STATIC_DIR")
        importlib.reload(main_mod)
