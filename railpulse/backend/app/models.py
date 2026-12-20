"""Tables.

Mutable reference data: users, stations, trains, route_stops, train_runs (status only).
Append-only history:    run_events (what people did), eta_revisions (how expected times changed).
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, utcnow

# roles
PASSENGER, OPERATOR, ADMIN = "PASSENGER", "OPERATOR", "ADMIN"
# event types (kind = "arr" | "dep")
ACTUAL, OVERRIDE, CONFIRM = "ACTUAL", "OVERRIDE", "CONFIRM"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default=PASSENGER)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Station(Base):
    __tablename__ = "stations"
    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(120), default="")


class Train(Base):
    __tablename__ = "trains"
    number: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    stops: Mapped[list[RouteStop]] = relationship(order_by="RouteStop.seq", back_populates="train")


class RouteStop(Base):
    """One station on a train's timetable. Times are minutes after the origin departure,
    so journeys that cross midnight or last several days need no special handling."""
    __tablename__ = "route_stops"
    __table_args__ = (UniqueConstraint("train_number", "seq"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    train_number: Mapped[str] = mapped_column(ForeignKey("trains.number"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    station_code: Mapped[str] = mapped_column(ForeignKey("stations.code"), index=True)
    arr_offset_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dep_offset_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_run_min: Mapped[int] = mapped_column(Integer, default=0)     # fastest run from previous stop
    min_halt_min: Mapped[int] = mapped_column(Integer, default=0)    # shortest possible halt
    is_commercial: Mapped[bool] = mapped_column(Boolean, default=True)   # False = technical halt (crew change)

    train: Mapped[Train] = relationship(back_populates="stops")
    station: Mapped[Station] = relationship()


class Sandbox(Base):
    """Demo only: a private copy of the demo for one reviewer (one browser). Two reviewers testing at
    the same time never see each other's changes. The code also opens the same demo on another device."""
    __tablename__ = "sandboxes"
    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# Journey clock modes
LIVE, SIM = "LIVE", "SIM"


class TrainRun(Base):
    """One journey of a train on one date (12722 on 4 Dec is a different run from 12722 on 5 Dec).

    The journey clock: in LIVE mode "now" is the real clock (how the product runs for real). In SIM mode
    (demo) the journey has its own clock: now = clock_anchor_sim + (real now - clock_anchor_real) x
    clock_speed, so a 24-hour journey can be watched in minutes (speed 120: 1 real minute = 2 hours),
    paused (speed 0) or moved forward to the next station. The engine never knows: it just gets "now"."""
    __tablename__ = "train_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    train_number: Mapped[str] = mapped_column(ForeignKey("trains.number"), index=True)
    run_date: Mapped[date] = mapped_column(Date, index=True)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="SCHEDULED")  # SCHEDULED|RUNNING|COMPLETED|CANCELLED|ARCHIVED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # demo / simulation (all nullable or defaulted, so older rows stay valid)
    sandbox_code: Mapped[str | None] = mapped_column(String(12), index=True, nullable=True)
    scenario: Mapped[str | None] = mapped_column(String(40), nullable=True)   # history | demo story | lab case id
    clock_mode: Mapped[str] = mapped_column(String(8), default=LIVE)
    clock_anchor_real: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clock_anchor_sim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clock_speed: Mapped[float] = mapped_column(Float, default=1.0)
    autopilot: Mapped[str | None] = mapped_column(Text, nullable=True)        # JSON script of crew reports
    autopilot_next: Mapped[int] = mapped_column(Integer, default=0)          # how many have been posted

    train: Mapped[Train] = relationship()
    operator: Mapped[User | None] = relationship()


class RunEvent(Base):
    """APPEND-ONLY. Everything a person did: an actual time, an estimate, or a confirmation.
    A correction is a new ACTUAL row that points to the row it supersedes."""
    __tablename__ = "run_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("train_runs.id"), index=True)
    stop_seq: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(20))          # ACTUAL | OVERRIDE | CONFIRM
    kind: Mapped[str] = mapped_column(String(3))                 # arr | dep
    value_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    supersedes_event_id: Mapped[int | None] = mapped_column(ForeignKey("run_events.id"), nullable=True)
    client_event_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)  # idempotency
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    author: Mapped[User] = relationship()


class DemoRefresh(Base):
    """Demo only: one row per automatic refresh of stale demo journeys (and one per train for the
    simulated history, "history-<number>"). `replaces` is unique, so when several serverless
    instances notice the same stale demo at once, only one of them acts on it."""
    __tablename__ = "demo_refreshes"
    id: Mapped[int] = mapped_column(primary_key=True)
    replaces: Mapped[str] = mapped_column(String(40), unique=True)   # "after-run-<newest run id>"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EtaRevision(Base):
    """APPEND-ONLY. Every time an expected time changed, and which event caused it.
    The current expected time is the newest row per (run, stop, kind)."""
    __tablename__ = "eta_revisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("train_runs.id"), index=True)
    stop_seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(3))
    eta: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(20))             # TIMETABLE|SYSTEM|OPERATOR|ACTUAL
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    caused_by_event_id: Mapped[int | None] = mapped_column(ForeignKey("run_events.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    cause: Mapped[RunEvent | None] = relationship()


# ───────────────────────────── Fog Mode (connection protection) ─────────────────────────────
# Mutable state lives on ProtectedJourney (its current status) and FogScenario (the simulation).
# What happened over time is append-style: assessments, alerts and activity rows are only ever added
# (alerts get read/acknowledged timestamps, nothing else changes).

class FogScenario(Base):
    """Simulation only: a group of train runs sharing ONE journey clock (so two trains are always compared
    at the same moment), a fog intensity and a fog region. Driven from the Fog Lab or Judge Mode."""
    __tablename__ = "fog_scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    sandbox_code: Mapped[str | None] = mapped_column(String(12), index=True, nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="LAB")              # LAB | JUDGE
    title: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(12), default="ACTIVE")        # ACTIVE | ARCHIVED
    clock_now: Mapped[datetime] = mapped_column(DateTime(timezone=True))     # scenario time (paused clock)
    fog_intensity: Mapped[float] = mapped_column(Float, default=0.0)         # 0 clear .. 1 dense
    fog_region: Mapped[str] = mapped_column(Text, default="[]")              # JSON list of station codes
    t1_run_id: Mapped[int | None] = mapped_column(ForeignKey("train_runs.id"), nullable=True)
    t2_run_id: Mapped[int | None] = mapped_column(ForeignKey("train_runs.id"), nullable=True)
    runs: Mapped[str] = mapped_column(Text, default="[]")                    # JSON list of member run ids
    step: Mapped[int] = mapped_column(Integer, default=0)                    # Judge Mode: steps played
    log: Mapped[str] = mapped_column(Text, default="[]")                     # JSON: what happened, step by step
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StationTransferProfile(Base):
    """How long a change of trains typically takes at a station. Simulated unless `verified`."""
    __tablename__ = "station_transfer_profiles"
    station_code: Mapped[str] = mapped_column(ForeignKey("stations.code"), primary_key=True)
    transfer_min: Mapped[float] = mapped_column(Float)
    lo_min: Mapped[float] = mapped_column(Float)
    hi_min: Mapped[float] = mapped_column(Float)
    platforms: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(20), default="simulation")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class ProtectedJourney(Base):
    """A passenger's connection that RailPulse watches: Train 1 into the interchange, Train 2 out of it.

    Status is split three ways (they answer different questions):
      journey_status     is RailPulse watching it?          MONITORING | PAUSED | STOPPED | COMPLETED
      connection_outcome what really happened?              PENDING | LIKELY_MADE | MISSED_CONFIRMED | SWITCHED
      risk_level         what do we expect?                 UNKNOWN | LIKELY_SAFE | WATCH | AT_RISK | HIGH_RISK | CRITICAL
    """
    __tablename__ = "protected_journeys"
    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    guest_key_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    sandbox_code: Mapped[str | None] = mapped_column(String(12), index=True, nullable=True)
    scenario_id: Mapped[int | None] = mapped_column(ForeignKey("fog_scenarios.id"), nullable=True)
    t1_run_id: Mapped[int] = mapped_column(ForeignKey("train_runs.id"))
    t2_run_id: Mapped[int] = mapped_column(ForeignKey("train_runs.id"))
    original_t2_run_id: Mapped[int | None] = mapped_column(ForeignKey("train_runs.id"), nullable=True)
    interchange_code: Mapped[str] = mapped_column(ForeignKey("stations.code"))
    destination_code: Mapped[str] = mapped_column(ForeignKey("stations.code"))
    arr_platform: Mapped[str | None] = mapped_column(String(8), nullable=True)
    dep_platform: Mapped[str | None] = mapped_column(String(8), nullable=True)
    transfer_preset: Mapped[str] = mapped_column(String(20), default="LIGHT")
    walking_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    buffer_min: Mapped[float] = mapped_column(Float, default=10.0)
    home_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    label: Mapped[str] = mapped_column(String(120), default="")
    journey_status: Mapped[str] = mapped_column(String(12), default="MONITORING")
    connection_outcome: Mapped[str] = mapped_column(String(20), default="PENDING")
    risk_level: Mapped[str] = mapped_column(String(12), default="UNKNOWN")
    decision_state: Mapped[str] = mapped_column(String(20), default="MONITOR")
    wait_or_act: Mapped[str] = mapped_column(String(20), default="MONITOR")
    recommended_action: Mapped[str] = mapped_column(String(24), default="CONTINUE_MONITORING")
    p_miss: Mapped[float | None] = mapped_column(Float, nullable=True)
    fog_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    data_confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recommended_alt_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)        # last alert snapshot (JSON)
    view_cache: Mapped[str | None] = mapped_column(Text, nullable=True)      # last full evaluation (JSON)
    input_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ConnectionAssessment(Base):
    """One evaluation whose outcome changed (risk, action, Fog Mode, Plan B...). The journey's timeline."""
    __tablename__ = "connection_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("protected_journeys.id"), index=True)
    journey_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    p_miss: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(12))
    margin_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    delay_budget_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fog_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    action: Mapped[str] = mapped_column(String(24))
    wait_or_act: Mapped[str] = mapped_column(String(20))
    decision_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recommended_alt_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    arr_p50: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dep_p50: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    home_p90: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class JourneyAlert(Base):
    """A notification. `idempotency_key` is unique: re-evaluating unchanged inputs can never duplicate one."""
    __tablename__ = "journey_alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("protected_journeys.id"), index=True)
    type: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(String(24), default="")
    push: Mapped[bool] = mapped_column(Boolean, default=True)
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    journey_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class JourneyActivity(Base):
    """What the passenger did: started, paused, resumed, changed settings, switched trains, shared."""
    __tablename__ = "journey_activity"
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("protected_journeys.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(Text)
    journey_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class JourneyShareLink(Base):
    """Read-only link for family. Only a hash of the token is stored; revoking sets revoked_at."""
    __tablename__ = "journey_share_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("protected_journeys.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AlertContact(Base):
    """Where a journey's notifications go outside the app: a phone number (SMS) or an email address.
    The address is needed to deliver, so it is stored; the API only ever returns a masked form."""
    __tablename__ = "alert_contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("protected_journeys.id"), index=True)
    channel: Mapped[str] = mapped_column(String(8))                  # SMS | EMAIL
    address: Mapped[str] = mapped_column(String(254))
    masked: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE")  # ACTIVE | PENDING_CONFIRMATION | REMOVED
    provider_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)  # SNS subscription ARN
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AlertDelivery(Base):
    """One attempt to send one alert to one contact. Unique per (alert, contact): re-evaluating can never
    send the same notification twice. A test message has no alert."""
    __tablename__ = "alert_deliveries"
    __table_args__ = (UniqueConstraint("alert_id", "contact_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    journey_id: Mapped[int] = mapped_column(ForeignKey("protected_journeys.id"), index=True)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("journey_alerts.id"), nullable=True, index=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("alert_contacts.id"), index=True)
    channel: Mapped[str] = mapped_column(String(8))
    provider: Mapped[str] = mapped_column(String(16))                # sns | log
    status: Mapped[str] = mapped_column(String(12))                  # SENT | FAILED | SKIPPED
    provider_message_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    detail: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
