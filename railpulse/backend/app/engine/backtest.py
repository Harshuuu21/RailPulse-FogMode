"""How good are the forecasts? Replay past journeys and score each method against what really happened.

Pure. For every past journey, pretend we are at each departure the crew reported, forecast every
later arrival with three methods, and compare with the actual arrival:
    timetable  - the printed time (what passengers have without RailPulse)
    best case  - every spare minute won back (fastest figures)
    likely     - typical figures learned from the OTHER journeys (leave-one-out, so a journey is never
                 used to predict itself)
"""
from __future__ import annotations

from statistics import mean

from .cascade import StopFacts, StopPlan, fastest_only, recompute
from .learn import learn, with_learned

BUCKETS = (("next station", 1, 1), ("2-4 stations ahead", 2, 4), ("5+ stations ahead", 5, 99))


def _minutes(a, b) -> float:
    return abs((a - b).total_seconds()) / 60


def backtest(journeys: list[tuple[list[StopPlan], dict[int, StopFacts]]]) -> dict:
    errors: dict[str, dict[str, list[float]]] = {m: {b[0]: [] for b in BUCKETS} for m in ("timetable", "best", "likely")}
    used = 0
    for n, (plan, facts) in enumerate(journeys):
        plan = sorted(plan, key=lambda s: s.seq)
        others = journeys[:n] + journeys[n + 1:]
        likely_plan = with_learned(plan, learn(others)) if others else plan
        best_plan = fastest_only(plan)
        complete = all((facts.get(s.seq) or StopFacts()).actual_arr is not None for s in plan[1:])
        if not complete:
            continue
        used += 1
        for k, stop in enumerate(plan[:-1]):
            # Everything reported up to and including the departure from `stop`, nothing after it.
            known: dict[int, StopFacts] = {}
            for s in plan[:k + 1]:
                f = facts.get(s.seq) or StopFacts()
                known[s.seq] = StopFacts(actual_arr=f.actual_arr, actual_dep=f.actual_dep)
            if known[stop.seq].actual_dep is None:
                continue
            preds = {"best": recompute(best_plan, known, None), "likely": recompute(likely_plan, known, None)}
            for j in range(k + 1, len(plan)):
                target = plan[j]
                actual = facts[target.seq].actual_arr
                ahead = j - k
                bucket = next(b[0] for b in BUCKETS if b[1] <= ahead <= b[2])
                errors["timetable"][bucket].append(_minutes(target.sched_arr, actual))
                for m in ("best", "likely"):
                    errors[m][bucket].append(_minutes(preds[m][j].arr.value, actual))

    def summary(values: list[float]) -> float | None:
        return round(mean(values), 1) if values else None

    return {
        "journeys": used,
        "methods": {m: {"all": summary([e for b in errors[m].values() for e in b]),
                        **{b: summary(v) for b, v in errors[m].items()}} for m in errors},
        "forecasts": sum(len(v) for v in errors["likely"].values()),
        "buckets": [b[0] for b in BUCKETS],
    }
