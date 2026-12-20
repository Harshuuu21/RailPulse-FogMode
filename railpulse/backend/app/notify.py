"""Fog Mode notifications outside the app: SMS and email through Amazon SNS.

Only PUSH alerts are delivered (the advice changed, a cancellation, a confirmed miss, Plan B gone); quiet
updates stay in the in-app notification centre. Delivery is idempotent: one row per (alert, contact), so
re-evaluating a journey can never send the same notification twice. A failure is recorded, never raised:
a notification problem must not break the assessment.

Drivers
  log   default. Records what would be sent; sends nothing. Used locally and in tests.
  sns   Amazon SNS. SMS: direct publish to the phone number (Transactional). Email: one SNS topic; each
        address subscribes with a filter policy on the journey, so one publish reaches that journey's
        subscribers only. AWS asks each address to confirm its subscription once.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import aware, utcnow
from .models import AlertContact, AlertDelivery, JourneyAlert, ProtectedJourney

log = logging.getLogger("railpulse.notify")

PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
MAX_CONTACTS = 3
SMS_MAX_CHARS = 300                     # about two SMS segments
FRESH_FOR = timedelta(minutes=30)       # alerts older than this (real time) are not sent late


# ───────────────────────────── drivers ─────────────────────────────

class LogDriver:
    """Sends nothing. Keeps what it would have sent (tests read `sent`)."""
    name = "log"
    label = "Local log (AWS not configured)"

    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send_sms(self, phone: str, text: str) -> str:
        mid = f"log-{uuid.uuid4().hex[:12]}"
        self.sent.append({"channel": "SMS", "to": phone, "text": text, "id": mid})
        log.info("SMS (not sent, log driver) to %s: %s", mask("SMS", phone), text)
        return mid

    def subscribe_email(self, email: str, journey_key: str) -> tuple[str | None, bool]:
        return None, False                      # (subscription ref, needs confirmation)

    def unsubscribe(self, ref: str) -> None:
        return None

    def publish_email(self, journey_key: str, subject: str, text: str) -> str:
        mid = f"log-{uuid.uuid4().hex[:12]}"
        self.sent.append({"channel": "EMAIL", "journey": journey_key, "subject": subject, "text": text, "id": mid})
        log.info("Email (not sent, log driver) for journey %s: %s", journey_key, subject)
        return mid


class SnsDriver:
    name = "sns"
    label = "Amazon SNS"

    def __init__(self, client=None, topic_arn: str | None = None) -> None:
        if client is None:
            import boto3  # available in the AWS Lambda runtime; locally only when NOTIFY_DRIVER=sns

            client = boto3.client("sns", region_name=settings.aws_region)
        self.client = client
        self.topic_arn = topic_arn if topic_arn is not None else settings.sns_topic_arn

    def send_sms(self, phone: str, text: str) -> str:
        r = self.client.publish(PhoneNumber=phone, Message=text, MessageAttributes={
            "AWS.SNS.SMS.SMSType": {"DataType": "String", "StringValue": "Transactional"}})
        return r["MessageId"]

    def _need_topic(self) -> str:
        if not self.topic_arn:
            raise RuntimeError("Email alerts need SNS_TOPIC_ARN.")
        return self.topic_arn

    def subscribe_email(self, email: str, journey_key: str) -> tuple[str | None, bool]:
        r = self.client.subscribe(TopicArn=self._need_topic(), Protocol="email", Endpoint=email,
                                  Attributes={"FilterPolicy": json.dumps({"journey": [journey_key]})},
                                  ReturnSubscriptionArn=True)
        return r.get("SubscriptionArn"), True

    def unsubscribe(self, ref: str) -> None:
        if ref and ref.startswith("arn:"):
            self.client.unsubscribe(SubscriptionArn=ref)

    def publish_email(self, journey_key: str, subject: str, text: str) -> str:
        r = self.client.publish(TopicArn=self._need_topic(), Subject=subject[:100], Message=text,
                                MessageAttributes={"journey": {"DataType": "String", "StringValue": journey_key}})
        return r["MessageId"]


_driver = None


def get_driver():
    global _driver
    if _driver is None:
        _driver = SnsDriver() if settings.notify_driver == "sns" else LogDriver()
    return _driver


def set_driver(driver) -> None:
    """Tests (and a future admin switch) swap the driver."""
    global _driver
    _driver = driver


def status() -> dict:
    d = get_driver()
    return {"driver": d.name, "label": d.label, "sms": True,
            "email": d.name != "sns" or bool(getattr(d, "topic_arn", "")),
            "region": settings.aws_region if d.name == "sns" else None,
            "sms_daily_limit": settings.sms_daily_limit}


# ───────────────────────────── contacts ─────────────────────────────

def normalise(channel: str, address: str) -> str:
    address = (address or "").strip()
    if channel == "SMS":
        address = re.sub(r"[\s\-()]", "", address)
        if re.fullmatch(r"[6-9]\d{9}", address):          # a 10-digit Indian mobile number
            address = "+91" + address
        if not PHONE_RE.match(address):
            raise HTTPException(422, "Enter a mobile number with country code, e.g. +91 98765 43210.")
        return address
    if channel == "EMAIL":
        address = address.lower()
        if not EMAIL_RE.match(address) or len(address) > 254:
            raise HTTPException(422, "Enter a valid email address.")
        return address
    raise HTTPException(422, "Choose SMS or email.")


def mask(channel: str, address: str) -> str:
    if channel == "SMS":
        return f"{address[:3]} ••••• {address[-4:]}"
    name, _, domain = address.partition("@")
    return f"{name[:2]}•••@{domain}"


def contact_view(c: AlertContact) -> dict:
    return {"id": c.id, "channel": c.channel, "masked": c.masked, "status": c.status,
            "created_at": c.created_at.isoformat() if c.created_at else None}


def contacts(db: Session, j: ProtectedJourney) -> list[AlertContact]:
    return list(db.execute(select(AlertContact).where(AlertContact.journey_id == j.id,
                                                      AlertContact.status != "REMOVED")
                           .order_by(AlertContact.id)).scalars())


def add_contact(db: Session, j: ProtectedJourney, channel: str, address: str) -> AlertContact:
    channel = (channel or "").upper()
    address = normalise(channel, address)
    current = contacts(db, j)
    if any(c.channel == channel and c.address == address for c in current):
        raise HTTPException(409, "That contact already gets this journey's alerts.")
    if len(current) >= MAX_CONTACTS:
        raise HTTPException(409, f"A journey can send alerts to at most {MAX_CONTACTS} contacts.")
    c = AlertContact(journey_id=j.id, channel=channel, address=address, masked=mask(channel, address),
                     status="ACTIVE", created_at=utcnow())
    if channel == "EMAIL":
        try:
            ref, pending = get_driver().subscribe_email(address, j.public_id)
        except Exception as e:  # noqa: BLE001 - surface a readable error, keep nothing half-made
            log.warning("email subscribe failed: %s", e)
            raise HTTPException(502, "Couldn't set up email alerts right now. Please try again.") from e
        c.provider_ref = ref
        c.status = "PENDING_CONFIRMATION" if pending else "ACTIVE"
    db.add(c)
    db.commit()
    return c


def remove_contact(db: Session, j: ProtectedJourney, contact_id: int) -> None:
    c = db.get(AlertContact, contact_id)
    if c is None or c.journey_id != j.id or c.status == "REMOVED":
        raise HTTPException(404, "Contact not found.")
    if c.provider_ref:
        try:
            get_driver().unsubscribe(c.provider_ref)
        except Exception as e:  # noqa: BLE001
            log.warning("unsubscribe failed: %s", e)
    c.status, c.removed_at = "REMOVED", utcnow()
    db.commit()


# ───────────────────────────── delivery ─────────────────────────────

_ASCII = str.maketrans({"→": "->", "·": "-", "…": "...", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"',
                        "₹": "Rs ", "≈": "~", "•": "*"})


def _text(j: ProtectedJourney, title: str, message: str, sms: bool = False) -> str:
    body = f"RailPulse · {j.label}: {title}. {message}".replace("..", ".")
    if sms:      # plain GSM characters: one Unicode symbol would cut each SMS segment from 160 to 70 characters
        body = body.translate(_ASCII).encode("ascii", "ignore").decode()
        return body if len(body) <= SMS_MAX_CHARS else body[:SMS_MAX_CHARS - 3] + "..."
    return body


def _sms_sent_today(db: Session, j: ProtectedJourney) -> int:
    since = utcnow() - timedelta(hours=24)
    return db.execute(select(func.count(AlertDelivery.id)).where(
        AlertDelivery.journey_id == j.id, AlertDelivery.channel == "SMS", AlertDelivery.status == "SENT",
        AlertDelivery.created_at >= since)).scalar_one()


def _record(db, j, alert_id, contact, provider, status_, mid=None, detail=None) -> AlertDelivery | None:
    sp = db.begin_nested()
    try:
        d = AlertDelivery(journey_id=j.id, alert_id=alert_id, contact_id=contact.id, channel=contact.channel,
                          provider=provider, status=status_, provider_message_id=mid,
                          detail=(detail or "")[:300] or None, created_at=utcnow())
        db.add(d)
        db.flush()
        sp.commit()
        return d
    except IntegrityError:
        sp.rollback()
        return None


def deliver_pending(db: Session, j: ProtectedJourney) -> list[dict]:
    """Send this journey's new push alerts to its contacts. Safe to call after every evaluation."""
    if j.journey_status not in ("MONITORING",):
        return []
    targets = [c for c in contacts(db, j)]
    if not targets:
        return []
    driver = get_driver()
    oldest = min(aware(c.created_at) for c in targets)
    cutoff = max(oldest, utcnow() - FRESH_FOR)
    alerts = list(db.execute(select(JourneyAlert).where(
        JourneyAlert.journey_id == j.id, JourneyAlert.push.is_(True), JourneyAlert.created_at >= cutoff)
        .order_by(JourneyAlert.id)).scalars())
    if not alerts:
        return []
    done = {(a, c) for a, c in db.execute(select(AlertDelivery.alert_id, AlertDelivery.contact_id).where(
        AlertDelivery.journey_id == j.id, AlertDelivery.alert_id.in_([a.id for a in alerts])))}
    out = []
    for a in alerts:
        text, sms_text = _text(j, a.title, a.message), _text(j, a.title, a.message, sms=True)
        sms = [c for c in targets if c.channel == "SMS" and (a.id, c.id) not in done
               and aware(c.created_at) <= aware(a.created_at)]
        mail = [c for c in targets if c.channel == "EMAIL" and (a.id, c.id) not in done
                and aware(c.created_at) <= aware(a.created_at)]
        for c in sms:
            if _sms_sent_today(db, j) >= settings.sms_daily_limit:
                _record(db, j, a.id, c, driver.name, "SKIPPED", detail="Daily SMS limit for this journey reached.")
                continue
            try:
                mid = driver.send_sms(c.address, sms_text)
                if _record(db, j, a.id, c, driver.name, "SENT", mid):
                    out.append({"alert": a.title, "channel": "SMS", "to": c.masked})
            except Exception as e:  # noqa: BLE001
                _record(db, j, a.id, c, driver.name, "FAILED", detail=str(e))
        if mail:
            try:
                mid = driver.publish_email(j.public_id, f"RailPulse: {a.title}", text)
                for c in mail:
                    _record(db, j, a.id, c, driver.name, "SENT", mid)
                out.append({"alert": a.title, "channel": "EMAIL", "to": len(mail)})
            except Exception as e:  # noqa: BLE001
                for c in mail:
                    _record(db, j, a.id, c, driver.name, "FAILED", detail=str(e))
    db.commit()
    return out


def send_test(db: Session, j: ProtectedJourney, contact_id: int) -> dict:
    c = db.get(AlertContact, contact_id)
    if c is None or c.journey_id != j.id or c.status == "REMOVED":
        raise HTTPException(404, "Contact not found.")
    driver = get_driver()
    text = _text(j, "Test message", "Alerts for this journey will arrive here when the advice changes.",
                 sms=c.channel == "SMS")
    if c.channel == "SMS" and _sms_sent_today(db, j) >= settings.sms_daily_limit:
        raise HTTPException(429, "Daily SMS limit for this journey reached.")
    try:
        mid = driver.send_sms(c.address, text) if c.channel == "SMS" else \
            driver.publish_email(j.public_id, "RailPulse: test message", text)
        status_, detail = "SENT", None
    except Exception as e:  # noqa: BLE001
        mid, status_, detail = None, "FAILED", str(e)
    d = AlertDelivery(journey_id=j.id, alert_id=None, contact_id=c.id, channel=c.channel, provider=driver.name,
                      status=status_, provider_message_id=mid, detail=(detail or "")[:300] or None, created_at=utcnow())
    db.add(d)
    db.commit()
    return delivery_view(d, c)


def delivery_view(d: AlertDelivery, c: AlertContact | None) -> dict:
    return {"id": d.id, "alert_id": d.alert_id, "channel": d.channel, "to": c.masked if c else None,
            "provider": d.provider, "status": d.status, "message_id": d.provider_message_id, "detail": d.detail,
            "at": d.created_at.isoformat() if d.created_at else None}


def deliveries(db: Session, journey_ids: list[int]) -> list[tuple[AlertDelivery, AlertContact]]:
    if not journey_ids:
        return []
    return list(db.execute(select(AlertDelivery, AlertContact).join(AlertContact, AlertContact.id == AlertDelivery.contact_id)
                           .where(AlertDelivery.journey_id.in_(journey_ids)).order_by(AlertDelivery.id)).all())
