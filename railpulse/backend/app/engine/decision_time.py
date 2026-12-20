"""Last Safe Decision Time and Wait-or-Act (SPEC §10). Pure.

Latest safe interchange arrival (LSIA) = P10(connecting departure) − P90(transfer) − safety buffer.

Decision deadline D = the latest time at which committing to the best Plan B is still worth it:
    D = P10(Plan B departure) − P90(transfer) − buffer − preparation buffer (a labelled planning
        assumption: time to arrange a ticket or tell family; no booking rule is invented).
    No Plan B → D = LSIA − preparation buffer.  Risk below WATCH → D is informational only.

Wait or Act (§10.4A): will the next train report arrive before D, and could it change what we'd tell
you? We re-run the connection with Train 1 reaching its next station at its P25 and at its P75 time.
If the advice is the same either way, the update can't change the decision, so waiting has no value.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .alternatives import PlanBResult
from .connection import ConnectionResult, miss_prob
from .fog_config import DEFAULT, FogConfig
from .uncertainty import LegState, minutes, percentile

IST = ZoneInfo("Asia/Kolkata")

ACTION_TEXT = {
    "CONTINUE_MONITORING": "Nothing to do. We're watching both trains.",
    "WAIT_FOR_UPDATE": "No need to decide yet. Wait for the next update.",
    "PREPARE_PLAN_B": "Prepare Plan B. Your connection is becoming uncertain.",
    "REVIEW_ALTERNATIVES": "Review your alternatives now.",
    "CONSIDER_SWITCHING": "Consider switching to the safer train now.",
    "REVIEW_NOW": "Review your remaining options immediately.",
    "VERIFY_INFO": "Check the latest train status and your remaining options.",
    "INSUFFICIENT_DATA": "We can't assess this connection yet.",
}

STATE_TEXT = {
    "MONITOR": "Your connection currently appears feasible. We will continue monitoring both trains.",
    "PREPARE": "Your connection is becoming uncertain. Review available alternative services.",
    "DECIDE_SOON": "Your opportunity to prepare a reliable alternative is decreasing.",
    "DECISION_URGENT": "Consider an alternative now. Waiting for more information may reduce your recovery options.",
    "WINDOW_EXPIRED": "The estimated safe transfer window has passed. Review confirmed train status and remaining "
                      "alternatives.",
}


@dataclass(frozen=True)
class DecisionResult:
    lsia: datetime | None
    deadline: datetime | None
    deadline_kind: str | None            # PLAN_B | NO_ALTERNATIVE | INFORMATIONAL | None
    state: str
    wait_or_act: str                     # MONITOR | WAIT_FOR_UPDATE | ACT_NOW | WINDOW_EXPIRED | UNKNOWN
    next_obs_at: datetime | None
    next_obs_station: str | None
    update_could_change: bool | None
    action: str
    action_text: str
    explanation: str
    last_service_warning: str | None
    assumptions: list[str] = field(default_factory=list)


def advice_of(p: float, cfg: FogConfig) -> str:
    if p < cfg.watch:
        return "monitor"
    if p < cfg.at_risk:
        return "prepare"
    return "switch"


def _fmt(d: datetime | None) -> str:
    return d.astimezone(IST).strftime("%H:%M") if d else "--:--"


def decide(conn: ConnectionResult, plan: PlanBResult, t1: LegState, now: datetime, buffer_min: float,
           cfg: FogConfig = DEFAULT, t2_departed: bool = False, fmt=_fmt) -> DecisionResult:
    assumptions = [f"Preparation buffer of {round(cfg.prep_buffer_min)} min to arrange a Plan B (planning assumption; "
                   "real booking rules and seat availability are not verified).",
                   f"Conservative times: P{round(cfg.conservative_low_pct)} of departures and "
                   f"P{round(cfg.conservative_high_pct)} of the transfer."]
    if conn.status == "UNKNOWN":
        return DecisionResult(None, None, None, "MONITOR", "UNKNOWN", None, None, None, "INSUFFICIENT_DATA",
                              ACTION_TEXT["INSUFFICIENT_DATA"],
                              "We need a predicted time for both trains before we can suggest a decision time.",
                              None, assumptions)

    tr90 = percentile(conn.tr, cfg.conservative_high_pct) if conn.tr else conn.required_min - buffer_min
    lsia = None
    if conn.dep_p10 is not None:
        lsia = (conn.dep_p10 - timedelta(minutes=tr90 + buffer_min)).replace(microsecond=0)
    rec = next((o for o in plan.options if o.run_id == plan.recommended_id), None)
    p = conn.p_miss if conn.p_miss is not None else 1.0

    if rec is not None and rec.dep_p10 is not None:
        deadline = (rec.dep_p10 - timedelta(minutes=tr90 + buffer_min + cfg.prep_buffer_min)).replace(microsecond=0)
        kind = "PLAN_B"
    elif lsia is not None:
        deadline, kind = lsia - timedelta(minutes=cfg.prep_buffer_min), "NO_ALTERNATIVE"
    else:
        deadline, kind = None, None
    if p < cfg.watch and kind:
        kind = "INFORMATIONAL"

    # ── Wait or Act ──
    nxt = t1.next_obs_p75 + timedelta(minutes=cfg.report_lag_min) if (t1.next_obs_p75 and t1.actual is None) else None
    could = None
    if t1.actual is None and t1.next_obs_p50 and t1.next_obs_p25 and t1.next_obs_p75 and conn.a1:
        lo = miss_prob(conn.a1, conn.d2, conn.tr, buffer_min, shift1=minutes(t1.next_obs_p50, t1.next_obs_p25))
        hi = miss_prob(conn.a1, conn.d2, conn.tr, buffer_min, shift1=minutes(t1.next_obs_p50, t1.next_obs_p75))
        could = advice_of(lo, cfg) != advice_of(hi, cfg)

    expired = (conn.evidence_outcome == "MISSED_CONFIRMED" or (t2_departed and t1.actual is None)
               or (lsia is not None and now > lsia and t1.actual is None and p >= cfg.at_risk))
    if expired:
        woa = "WINDOW_EXPIRED"
    elif p < cfg.watch:
        woa = "MONITOR"
    elif nxt is not None and deadline is not None and nxt < deadline and could:
        woa = "WAIT_FOR_UPDATE"
    else:
        woa = "ACT_NOW"

    to_d = None if deadline is None else minutes(now, deadline)
    if expired:
        state = "WINDOW_EXPIRED"
    elif conn.status == "CANCELLED":
        state = "DECISION_URGENT"
    elif p < cfg.watch:
        state = "MONITOR"
    elif to_d is not None and to_d <= 0:
        state = "DECISION_URGENT"
    elif p >= cfg.at_risk:
        if to_d is not None and to_d <= cfg.urgent_min:
            state = "DECISION_URGENT"
        elif (to_d is not None and to_d <= cfg.soon_min) or woa == "ACT_NOW":
            state = "DECIDE_SOON"
        else:
            state = "PREPARE"
    else:
        state = "DECIDE_SOON" if (to_d is not None and to_d <= cfg.urgent_min) else "PREPARE"

    # Last-service urgency: the only feasible option left (or none) while the connection is shaky.
    feasible_alts = [o for o in plan.options if o.feasible and not o.is_current]
    last_warning = None
    if p >= cfg.watch and state not in ("WINDOW_EXPIRED",):
        if not feasible_alts:
            last_warning = "No other feasible train to your destination is in the timetable we have."
        elif len(feasible_alts) == 1 and "LAST" in feasible_alts[0].labels:
            last_warning = (f"{feasible_alts[0].number} is the last service in the timetable we have. "
                            "If you miss it, there may be no other train listed.")
        if last_warning and state in ("PREPARE", "DECIDE_SOON"):
            state = {"PREPARE": "DECIDE_SOON", "DECIDE_SOON": "DECISION_URGENT"}[state]

    if state == "MONITOR":
        action = "CONTINUE_MONITORING"
    elif state == "WINDOW_EXPIRED":
        action = "VERIFY_INFO"
    elif woa == "WAIT_FOR_UPDATE" and state in ("PREPARE", "DECIDE_SOON"):
        action = "WAIT_FOR_UPDATE"
    elif state == "PREPARE":
        action = "PREPARE_PLAN_B"
    elif state == "DECIDE_SOON":
        action = "CONSIDER_SWITCHING" if (p >= cfg.high_risk and rec is not None) else "REVIEW_ALTERNATIVES"
    else:
        action = "CONSIDER_SWITCHING" if rec is not None else "REVIEW_NOW"

    text = ACTION_TEXT[action]
    if action == "WAIT_FOR_UPDATE" and nxt is not None:
        text = (f"No need to decide yet. Next update from {t1.next_obs_station} around {fmt(nxt)}; "
                f"your deadline is {fmt(deadline)}.")
    elif woa == "ACT_NOW" and state != "MONITOR" and deadline is not None and action != "VERIFY_INFO":
        if to_d is not None and to_d <= 0:
            text += " The suggested decision time has passed: decide now."
        elif nxt is None or nxt >= deadline:
            text += " No new information will arrive before your deadline."
        elif could is False:
            text += " The next update can't change this advice, so waiting doesn't help."

    why = [STATE_TEXT[state]]
    if kind == "PLAN_B" and rec is not None:
        why.append(f"To keep {rec.number} ({fmt(rec.dep_p50)}) as a reliable Plan B, decide by {fmt(deadline)}.")
    elif kind == "NO_ALTERNATIVE":
        why.append("No alternatives were found in the timetable, so the deadline is based on your original "
                   "connection's safe transfer window.")
    elif kind == "INFORMATIONAL":
        why.append("No decision is needed now; the deadline is shown for information.")
    if lsia:
        why.append(f"To make your original connection you need to reach the interchange by about {fmt(lsia)}.")
    return DecisionResult(lsia, deadline, kind, state, woa, nxt, t1.next_obs_station, could, action, text,
                          " ".join(why), last_warning, assumptions)
