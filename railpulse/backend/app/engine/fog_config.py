"""Every tunable number of Fog Mode in one place (prototype values, documented in SPEC.md §Fog Mode).

None of these are statistically validated. They are explicit, configurable planning assumptions, so a
judge (or a future data team) can see and change each one. Engines receive a `FogConfig`; nothing
reads a module-level constant directly, which keeps them pure and testable.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class FogConfig:
    # ── Monte Carlo ──
    samples: int = 1000                     # draws per assessment (§6.2)
    seed: int = 20261217                    # base seed; each leg mixes in its own key (common random numbers)

    # ── uncertainty model (§6.2, §8.5) ──
    sigma_floor_min: float = 2.0            # never claim more precision than this
    sigma_per_sqrt_hour_min: float = 4.0    # fallback horizon growth when history is thin: σ0 = floor + k·sqrt(h)
    silence_var_per_min: float = 2.0        # q: variance added per minute without a meaningful observation (min²/min)
    early_scale: float = 0.45               # right-skewed error: early side is narrower ...
    late_scale: float = 1.35                # ... late side wider (trains skew late)
    unreported_prob: float = 0.15           # r: chance a real arrival simply went unreported (missed-milestone rule)
    min_history_samples: int = 3            # below this the range is labelled a "scenario range"
    origin_dep_sigma_min: float = 1.5       # a train that STARTS at the interchange leaves close to time
    fog_minutes_per_hour: float = 4.0       # β: extra delay per hour of remaining running inside the fog region at intensity 1

    # ── transfer (§7) ──
    default_transfer_min: float = 12.0      # station default when no profile exists
    same_platform_min: float = 5.0
    unknown_platform_extra_min: float = 6.0  # conservative fallback when platforms are unknown
    transfer_spread: float = 0.35           # ± share of the transfer used for its range
    presets: dict = field(default_factory=lambda: {
        "LIGHT": (1.0, "Travelling light"),
        "LUGGAGE": (1.3, "Heavy luggage"),
        "ELDERLY": (1.6, "With an elderly person"),
        "WHEELCHAIR": (2.0, "Wheelchair user (lift/ramp availability not verified)"),
        "CHILDREN": (1.4, "With young children"),
    })

    # ── risk classes (§6.3) ──
    watch: float = 0.20
    at_risk: float = 0.40
    high_risk: float = 0.70
    critical: float = 0.90
    hysteresis: float = 0.05                # moving DOWN a level needs threshold − this

    # ── Fog Score (§8.3) ──
    w_freshness: float = 0.35
    w_source: float = 0.25
    w_history: float = 0.20
    w_consistency: float = 0.20
    fog_on_below: float = 55.0              # Fog Mode activates below this data confidence ...
    fog_off_above: float = 65.0             # ... and recovers only above this
    stale_after_min: float = 20.0           # an expected milestone this overdue counts as missing
    source_weights: dict = field(default_factory=lambda: {
        "ACTUAL": 1.0, "OPERATOR_REPORT": 0.85, "OPERATOR": 0.6, "PASSENGER_REPORT": 0.45,
        "SYSTEM": 0.4, "HISTORICAL": 0.35, "TIMETABLE": 0.3, "UNKNOWN": 0.1,
    })

    # ── Plan B (§9) ──
    w_reliability: float = 0.45
    w_arrival: float = 0.25
    w_waiting: float = 0.15
    w_transfer: float = 0.10
    w_cold_wait: float = 0.05
    min_feasible_prob: float = 0.05         # below this success chance an option is infeasible
    recommend_min_prob: float = 0.60        # the primary recommendation needs at least this (unless nothing does)
    switch_margin: float = 0.05             # a new "Recommended" must beat the current by this share
    wait_norm_min: float = 240.0
    cold_night_start_h: int = 22            # cold-wait window (IST)
    cold_night_end_h: int = 6
    cold_wait_flag_min: float = 60.0

    # ── Last Safe Decision Time (§10) ──
    prep_buffer_min: float = 60.0           # planning assumption: time to arrange a Plan B (ticket, family)
    conservative_low_pct: float = 10.0      # P10 of departures
    conservative_high_pct: float = 90.0     # P90 of transfer duration
    report_lag_min: float = 5.0             # a station report reaches us this long after the event
    soon_min: float = 45.0                  # DECIDE_SOON within this of the deadline
    urgent_min: float = 15.0                # DECISION_URGENT within this

    # ── alerts (§11) ──
    deadline_warning_min: float = 15.0
    cooldown_min: float = 10.0


DEFAULT = FogConfig()

RISK_LEVELS = ("LIKELY_SAFE", "WATCH", "AT_RISK", "HIGH_RISK", "CRITICAL")
RISK_LABEL = {"LIKELY_SAFE": "Likely safe", "WATCH": "Watch", "AT_RISK": "At risk", "HIGH_RISK": "High risk",
              "CRITICAL": "Critical", "UNKNOWN": "Unknown"}
