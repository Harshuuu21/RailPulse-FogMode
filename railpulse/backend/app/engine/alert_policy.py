"""Alert policy (SPEC §11). Pure: decides WHICH notifications a change deserves; storing and delivering
them is someone else's job (journey_services.py, notifications/).

Core rule: notify when the RECOMMENDED ACTION changes (including Wait -> Act), or when the decision
deadline is close. Risk wobbling inside one action, a Fog Mode switch or a confidence drop are
recorded as silent notifications (in the centre, no toast). Always notify: the connecting train or
the recommended Plan B is cancelled, a confirmed miss or success, a confirmed switch.

Every intent carries an idempotency key, so re-running the monitor on unchanged inputs can never
create a second copy, and a short cooldown stops a flip-flop between two actions from buzzing twice.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .fog_config import DEFAULT, FogConfig

URGENCY = {"CONTINUE_MONITORING": 0, "INSUFFICIENT_DATA": 0, "WAIT_FOR_UPDATE": 1, "PREPARE_PLAN_B": 2,
           "REVIEW_ALTERNATIVES": 3, "CONSIDER_SWITCHING": 4, "REVIEW_NOW": 4, "VERIFY_INFO": 4}
SEVERITY = {0: "SUCCESS", 1: "INFO", 2: "WARNING", 3: "HIGH_RISK", 4: "CRITICAL"}


@dataclass(frozen=True)
class Snapshot:
    action: str
    wait_or_act: str
    risk_level: str
    p_miss: float | None
    fog_mode: bool
    data_confidence: int
    recommended_id: int | None
    deadline: datetime | None
    t2_cancelled: bool = False
    evidence_outcome: str = "PENDING"
    unavailable_ids: tuple[int, ...] = ()       # options now cancelled or departed


@dataclass(frozen=True)
class AlertIntent:
    type: str
    severity: str
    title: str
    message: str
    key: str
    push: bool


@dataclass
class Context:
    """Texts the alert is built from (all computed by the engines, never invented here)."""
    action_text: str
    connection_text: str
    fog_text: str
    reliability_text: str
    plan_b_text: str
    budget_line: str
    interchange: str
    t2_label: str
    recommended_label: str | None = None
    previous_recommended_label: str | None = None
    extra: dict = field(default_factory=dict)


def _bucket(d: datetime | None) -> str:
    if d is None:
        return "none"
    return d.replace(minute=(d.minute // 10) * 10, second=0, microsecond=0).isoformat()


def plan_alerts(prev: Snapshot | None, new: Snapshot, now: datetime, journey_key: str, ctx: Context,
                cfg: FogConfig = DEFAULT, recent: list[tuple[str, str, datetime]] | None = None) -> list[AlertIntent]:
    """`recent`: (type, action, created_at) of push alerts already sent for this journey."""
    out: list[AlertIntent] = []
    recent = recent or []

    def msg(what: str) -> str:
        return " ".join(x for x in (what, ctx.connection_text, ctx.reliability_text, ctx.action_text,
                                    ctx.budget_line) if x)

    # ── always-notify events ──
    if new.t2_cancelled and not (prev and prev.t2_cancelled):
        out.append(AlertIntent("CONNECTION_CANCELLED", "CRITICAL", f"{ctx.t2_label} is cancelled",
                               msg(f"{ctx.t2_label} has been cancelled. {ctx.plan_b_text}"),
                               f"{journey_key}:cancelled:{ctx.t2_label}", True))
    if new.evidence_outcome == "MISSED_CONFIRMED" and not (prev and prev.evidence_outcome == "MISSED_CONFIRMED"):
        out.append(AlertIntent("MISSED_CONFIRMED", "CRITICAL", "Connection missed",
                               f"Reported times show the connection at {ctx.interchange} was missed. {ctx.plan_b_text}",
                               f"{journey_key}:missed", True))
    if prev and prev.recommended_id is not None and prev.recommended_id in new.unavailable_ids:
        out.append(AlertIntent("RECOMMENDED_UNAVAILABLE", "WARNING", "Your Plan B is no longer available",
                               f"{ctx.previous_recommended_label or 'The recommended alternative'} is no longer "
                               f"available. {ctx.plan_b_text}",
                               f"{journey_key}:rec-gone:{prev.recommended_id}", True))

    # ── core rule: the recommended action changed ──
    changed = prev is None or new.action != prev.action
    first_quiet = prev is None and URGENCY.get(new.action, 0) == 0
    if changed and not first_quiet:
        up = prev is None or URGENCY.get(new.action, 0) > URGENCY.get(prev.action, 0)
        level = URGENCY.get(new.action, 0)
        if new.action == "VERIFY_INFO":
            typ, title = "WINDOW_EXPIRED", "The safe transfer window has passed"
        elif new.action == "WAIT_FOR_UPDATE":
            typ, title = "WAIT_OR_ACT", "Connection less certain: no need to decide yet"
        elif level == 0:
            typ, title = "CONNECTION_RECOVERED", "Your connection outlook has improved"
        elif level >= 4:
            typ = "DECISION_URGENT"
            title = ("Consider switching to Plan B" if new.action == "CONSIDER_SWITCHING"
                     else "Decide now: review your remaining options")
        else:
            typ = "CONNECTION_AT_RISK"
            title = ({"PREPARE_PLAN_B": f"Connection at {ctx.interchange} at risk: prepare Plan B",
                      "REVIEW_ALTERNATIVES": f"Connection at {ctx.interchange} at risk: review alternatives"}
                     .get(new.action, f"Connection at {ctx.interchange} is at risk") if up
                     else "Your connection outlook has improved")
        if prev and prev.wait_or_act == "WAIT_FOR_UPDATE" and new.wait_or_act == "ACT_NOW":
            typ, title = "WAIT_OR_ACT", "Time to decide"
        flip = any(t == typ and a == new.action and now - at_ < timedelta(minutes=cfg.cooldown_min)
                   for t, a, at_ in recent)
        push = not flip or level >= 4
        sev = SEVERITY[level] if (up or level >= 2) else "SUCCESS"
        if typ == "CONNECTION_RECOVERED":
            sev = "SUCCESS"
        what = {"CONNECTION_RECOVERED": "Good news.", "WAIT_OR_ACT": "", "DECISION_URGENT": "Your options are narrowing.",
                "CONNECTION_AT_RISK": "", "WINDOW_EXPIRED": ""}[typ]
        already = any(a.type in ("MISSED_CONFIRMED", "CONNECTION_CANCELLED") for a in out)
        if not already:                           # one event, one notification
            out.append(AlertIntent(typ, sev, title, msg(what),
                                   f"{journey_key}:action:{new.action}:{_bucket(new.deadline)}:{prev.action if prev else '-'}",
                                   push))

    # ── deadline approaching ──
    if new.deadline is not None and URGENCY.get(new.action, 0) >= 1:
        left = (new.deadline - now).total_seconds() / 60
        if 0 < left <= cfg.deadline_warning_min:
            out.append(AlertIntent("DEADLINE_APPROACHING", "HIGH_RISK", f"Decide within {round(left)} min",
                                   msg(f"Your suggested decision time is in {round(left)} minutes."),
                                   f"{journey_key}:deadline:{_bucket(new.deadline)}", True))

    # ── silent, informational ──
    if prev is not None:
        if new.fog_mode and not prev.fog_mode:
            out.append(AlertIntent("FOG_MODE_ON", "INFO", "Train information has become uncertain",
                                   f"{ctx.fog_text} {ctx.action_text}", f"{journey_key}:fog-on:{now.isoformat()[:16]}",
                                   False))
        elif prev.fog_mode and not new.fog_mode:
            out.append(AlertIntent("FOG_MODE_OFF", "SUCCESS", "Fresh information again",
                                   f"{ctx.fog_text}", f"{journey_key}:fog-off:{now.isoformat()[:16]}", False))
        elif prev.data_confidence - new.data_confidence >= 20:
            out.append(AlertIntent("CONFIDENCE_DROP", "INFO", "Confidence in the prediction dropped",
                                   ctx.fog_text, f"{journey_key}:conf:{new.data_confidence // 10}:{now.isoformat()[:15]}",
                                   False))
        if (prev.recommended_id is None and new.recommended_id is not None
                and URGENCY.get(new.action, 0) >= 2 and not changed):
            out.append(AlertIntent("PLAN_B_AVAILABLE", "INFO", "A reliable alternative is available",
                                   ctx.plan_b_text, f"{journey_key}:planb:{new.recommended_id}", False))
    return out
