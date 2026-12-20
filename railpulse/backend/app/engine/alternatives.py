"""Smart Plan B and Home-By (SPEC §9). Pure.

Every option is evaluated with the SAME connection maths and the SAME Train 1 / transfer samples as
the original connection (common random numbers), so the numbers are directly comparable.

Ranking (weights in FogConfig, all factors normalised to 0..1, higher is better):
  reliability 45%   P(make it)
  arrival     25%   1 − (arrival − earliest arrival among options) / (latest − earliest)
  waiting     15%   1 − min(wait, 240) / 240
  transfer    10%   1.0 if the train STARTS at the interchange (waiting at the platform), else 0.7
  cold wait    5%   1 − min(night-time wait, 240) / 240
Ties are broken by earlier departure, then train number (deterministic).

Home-By (§9.3A): for each Monte Carlo sample the passenger walks the chain of services in departure
order and takes the first one they can catch; its arrival is their arrival home. P50/P90 over the
samples, and the share of samples with no catchable service in the timetable we have (stranded).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .connection import miss_prob
from .fog_config import DEFAULT, FogConfig
from .uncertainty import LegState, at, minutes, percentile, sample_leg

IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class ServiceOption:
    run_id: int
    number: str
    name: str
    leg: LegState                       # its departure from the interchange
    dest_likely: datetime | None        # likely arrival at the destination
    dest_sched: datetime | None
    is_current: bool = False            # the connection being monitored now
    departed: bool = False


@dataclass
class OptionResult:
    run_id: int
    number: str
    name: str
    is_current: bool
    feasible: bool
    reason: str | None
    p_success: float | None
    dep_p50: datetime | None
    dep_p10: datetime | None
    dest_p50: datetime | None
    wait_min: float | None
    extra_delay_min: float | None
    cold_wait_min: float
    originates_here: bool
    score: float | None = None
    labels: list[str] = field(default_factory=list)
    home_p50: datetime | None = None
    home_p90: datetime | None = None
    p_stranded: float | None = None
    explanation: str = ""


@dataclass
class PlanBResult:
    options: list[OptionResult]
    recommended_id: int | None
    recommended_low_reliability: bool
    home_p50: datetime | None            # current plan, with fallbacks
    home_p90: datetime | None
    p_stranded: float | None
    tradeoff: str | None
    no_alternative: bool
    explanation: str


def night_overlap_min(start: datetime, end: datetime, cfg: FogConfig = DEFAULT) -> float:
    """Minutes of [start, end] that fall between cold_night_start_h and cold_night_end_h (IST)."""
    if end <= start:
        return 0.0
    total, t = 0.0, start.astimezone(IST)
    end = end.astimezone(IST)
    while t < end:
        step = min(end, t + timedelta(minutes=15))
        h = t.hour
        if h >= cfg.cold_night_start_h or h < cfg.cold_night_end_h:
            total += (step - t).total_seconds() / 60
        t = step
    return total


def _chain_home(start_idx: int, chain: list[tuple[OptionResult, list[float], list[float]]], a1, tr, buffer, n):
    """Per-sample arrival home walking the chain from start_idx (inf = stranded)."""
    homes = []
    for i in range(n):
        need = a1[i] + tr[i] + buffer
        home = float("inf")
        for _opt, d, dest in chain[start_idx:]:
            if need <= d[i]:
                home = dest[i]
                break
        homes.append(home)
    return homes


def _summarise(homes: list[float], now: datetime):
    n = len(homes)
    stranded = sum(1 for h in homes if h == float("inf")) / n
    finite = sorted(homes)
    p50 = finite[int(0.5 * (n - 1))]
    p90 = finite[int(0.9 * (n - 1))]
    f = lambda v: None if v == float("inf") else at(now, v)  # noqa: E731
    return f(p50), f(p90), round(stranded, 3)


def evaluate_plan_b(a1: list[float], tr: list[float], buffer: float, options: list[ServiceOption], now: datetime,
                    cfg: FogConfig = DEFAULT, fog: tuple[float, ...] | None = None, fog_intensity: float = 0.0,
                    arrival_p50: datetime | None = None, original_dest_sched: datetime | None = None,
                    previous_recommended: int | None = None, timetable_complete: bool = False,
                    fmt=None) -> PlanBResult:
    fmt = fmt or (lambda d: d.astimezone(IST).strftime("%H:%M") if d else "--:--")
    n = len(a1)
    results: list[OptionResult] = []
    chain: list[tuple[OptionResult, list[float], list[float]]] = []
    for o in sorted(options, key=lambda o: ((o.leg.actual or o.leg.likely or now), o.number)):
        leg = o.leg
        base = dict(run_id=o.run_id, number=o.number, name=o.name, is_current=o.is_current,
                    originates_here=leg.originates_here, cold_wait_min=0.0)
        if leg.cancelled:
            results.append(OptionResult(**base, feasible=False, reason="Cancelled", p_success=None, dep_p50=None,
                                        dep_p10=None, dest_p50=None, wait_min=None, extra_delay_min=None))
            continue
        if o.departed or leg.actual is not None or leg.likely is None:
            results.append(OptionResult(**base, feasible=False, reason="Already left", p_success=None, dep_p50=None,
                                        dep_p10=None, dest_p50=None, wait_min=None, extra_delay_min=None))
            continue
        d = sample_leg(leg, now, n, cfg, fog, fog_intensity)
        dep_like = minutes(now, leg.likely)
        dest_off = None if o.dest_likely is None else minutes(leg.likely, o.dest_likely)
        dest = [x + dest_off for x in d] if dest_off is not None else [float("inf")] * n
        p = 1 - miss_prob(a1, d, tr, buffer)
        waits = [max(0.0, d[i] - a1[i]) for i in range(n)]
        wait = percentile(waits, 50)
        dep50 = at(now, percentile(d, 50))
        dest50 = at(now, percentile(dest, 50)) if dest_off is not None else None
        extra = None if (dest50 is None or original_dest_sched is None) else minutes(original_dest_sched, dest50)
        cold = night_overlap_min(arrival_p50, dep50, cfg) if arrival_p50 else 0.0
        feasible = p >= cfg.min_feasible_prob
        r = OptionResult(**{**base, "cold_wait_min": round(cold)}, feasible=feasible,
                         reason=None if feasible else "Very unlikely to make this one",
                         p_success=round(p, 3), dep_p50=dep50, dep_p10=at(now, percentile(d, 10)), dest_p50=dest50,
                         wait_min=round(wait), extra_delay_min=None if extra is None else round(extra))
        results.append(r)
        chain.append((r, d, dest))
        _ = dep_like

    # Home-By for every option ("if you commit to this one") and for the current plan.
    for idx, (r, _d, _dest) in enumerate(chain):
        r.home_p50, r.home_p90, r.p_stranded = _summarise(_chain_home(idx, chain, a1, tr, buffer, n), now)
    cur_idx = next((i for i, (r, _, _) in enumerate(chain) if r.is_current), None)
    if chain:
        start = cur_idx if cur_idx is not None else 0
        home50, home90, stranded = _summarise(_chain_home(start, chain, a1, tr, buffer, n), now)
    else:
        home50 = home90 = None
        stranded = 1.0 if options else None

    # Ranking (alternatives only: the current connection is shown for comparison, not as "Plan B").
    alts = [r for r in results if r.feasible and not r.is_current]
    if alts:
        arrs = [r.dest_p50 for r in alts if r.dest_p50]
        lo_a, hi_a = (min(arrs), max(arrs)) if arrs else (None, None)
        for r in alts:
            arr_f = 1.0 if (not r.dest_p50 or not lo_a or hi_a == lo_a) else 1 - minutes(lo_a, r.dest_p50) / minutes(lo_a, hi_a)
            wait_f = 1 - min(r.wait_min or 0, cfg.wait_norm_min) / cfg.wait_norm_min
            tr_f = 1.0 if r.originates_here else 0.7
            cold_f = 1 - min(r.cold_wait_min, 240) / 240
            r.score = round(cfg.w_reliability * r.p_success + cfg.w_arrival * arr_f + cfg.w_waiting * wait_f
                            + cfg.w_transfer * tr_f + cfg.w_cold_wait * cold_f, 4)
    ranked = sorted(alts, key=lambda r: (-(r.score or 0), r.dep_p50 or now, r.number))
    good = [r for r in ranked if (r.p_success or 0) >= cfg.recommend_min_prob]
    best = (good or ranked or [None])[0]
    low_rel = bool(best) and not good
    if best and previous_recommended is not None:
        prev = next((r for r in alts if r.run_id == previous_recommended), None)
        if prev and (prev.p_success or 0) >= (cfg.recommend_min_prob if good else 0) \
                and (prev.score or 0) >= (best.score or 0) * (1 - cfg.switch_margin):
            best = prev                                         # stability: don't flip for a tiny gain
    if best:
        best.labels.append("RECOMMENDED")
    likely = [r for r in alts if (r.p_success or 0) >= 0.5]
    if likely:
        min(likely, key=lambda r: (r.dest_p50 or now + timedelta(days=9), r.number)).labels.append("FASTEST")
        min(likely, key=lambda r: (r.dep_p50, r.number)).labels.append("EARLIEST")
    if alts:
        max(alts, key=lambda r: (r.p_success or 0, -(r.dep_p50.timestamp()))).labels.append("SAFEST")
    upcoming = [r for r in results if r.feasible]
    if timetable_complete and upcoming:
        last = max(upcoming, key=lambda r: r.dep_p50)
        if not last.is_current:
            last.labels.append("LAST")

    for r in results:
        if not r.feasible:
            r.explanation = {"Cancelled": "Cancelled, so it is not an option.",
                             "Already left": "This train has already left the interchange."}.get(
                r.reason or "", "You are very unlikely to reach it in time.")
            continue
        bits = [f"{round((r.p_success or 0) * 100)}% chance you make it"]
        if r.wait_min is not None:
            bits.append(f"about {round(r.wait_min)} min wait")
        if r.dest_p50:
            bits.append(f"arrives around {fmt(r.dest_p50)}")
        if r.home_p90:
            bits.append(f"90% home by {fmt(r.home_p90)}")
        if r.originates_here:
            bits.append("starts here, so it usually leaves on time")
        if r.cold_wait_min >= cfg.cold_wait_flag_min:
            bits.append(f"{round(r.cold_wait_min)} min of night-time waiting (facilities not verified)")
        r.explanation = "; ".join(bits).capitalize() + "."
        if "RECOMMENDED" in r.labels:
            r.explanation = "Best balance of reliability, arrival time and waiting. " + r.explanation

    # Trade-off: only when a faster option exists that is genuinely less certain (≥ 10 min earlier).
    tradeoff = None
    fastest = next((r for r in alts if "FASTEST" in r.labels), None)
    if (best and fastest and fastest.run_id != best.run_id and fastest.dest_p50 and best.dest_p50
            and minutes(fastest.dest_p50, best.dest_p50) >= 10):
        tradeoff = (f"{fastest.number} arrives earlier (around {fmt(fastest.dest_p50)}) but you are less likely to make it "
                    f"({round((fastest.p_success or 0) * 100)}%); {best.number} is the more reliable choice.")
    if best:
        text = f"Recommended Plan B: {best.number} {best.name}. {best.explanation}"
        if low_rel:
            text = (f"No alternative is very reliable right now. The best available is {best.number} {best.name}: "
                    f"{best.explanation}")
    elif options:
        text = "No feasible alternative found in the timetable we have. We won't invent one."
    else:
        text = "No other trains from the interchange to your destination are in the timetable we have."
    return PlanBResult(results, best.run_id if best else None, low_rel, home50, home90, stranded, tradeoff,
                       best is None, text)
