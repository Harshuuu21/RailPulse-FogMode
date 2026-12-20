"""Why is this the expected time? Plain-English working for every time the engine produced.

Pure: takes the plan the engine used and its predictions, and redoes each step in words and
numbers, so a passenger (or a reviewer) can check any time by hand.
"""
from __future__ import annotations

from datetime import datetime

from .cascade import Source, StopPlan, StopPrediction


def _m(a: datetime | None, b: datetime | None) -> int | None:
    if a is None or b is None:
        return None
    return round((a - b).total_seconds() / 60)


def _late(n: int | None) -> str:
    if n is None:
        return "unknown"
    if n == 0:
        return "on time"
    return f"{n} min late" if n > 0 else f"{-n} min early"


def explain(plan: list[StopPlan], preds: list[StopPrediction], names: dict[int, str]) -> dict[int, dict]:
    """{seq: {"arr": step | None, "dep": step | None}}. A step has `rule`, `text` and the numbers."""
    plan = sorted(plan, key=lambda s: s.seq)
    by = {p.seq: p for p in preds}
    out: dict[int, dict] = {}
    for i, stop in enumerate(plan):
        p = by[stop.seq]
        steps: dict[str, dict | None] = {"arr": None, "dep": None}

        # ── arrival ──
        if i > 0 and p.arr.value is not None:
            prev, pp = plan[i - 1], by[plan[i - 1].seq]
            sched_run = _m(stop.sched_arr, prev.sched_dep)
            used = stop.recovery_run_min
            spare = max(0, sched_run - used)
            late_in = _m(pp.dep.value, prev.sched_dep)
            late_out = _m(p.arr.value, stop.sched_arr)
            learned = stop.typical_run_min is not None and stop.typical_run_min > stop.min_run_min
            need = (f"late trains usually need {used} min (learned from past journeys; fastest possible "
                    f"{stop.min_run_min})" if learned else f"the fastest possible run is {used} min")
            base = {"late_in": late_in, "late_out": late_out, "scheduled_min": sched_run,
                    "needed_min": used, "fastest_min": stop.min_run_min, "spare_min": spare,
                    "won_back": (late_in - late_out) if (late_in is not None and late_out is not None) else None}
            src = p.arr.source
            if src == Source.ACTUAL:
                steps["arr"] = {**base, "rule": "actual", "text": f"Reported by the crew: arrived {_late(late_out)}."}
            elif p.arr.needs_review:
                steps["arr"] = {**base, "rule": "needs_review",
                                "text": f"The crew's estimate is no longer possible after newer reports, so the "
                                        f"calculated time is shown ({_late(late_out)}) until the crew reviews it."}
            elif src == Source.OPERATOR:
                steps["arr"] = {**base, "rule": "estimate",
                                "text": f"Crew estimate: {_late(late_out)}. A crew estimate wins over the "
                                        f"calculation while it is still possible."}
            elif p.arr.clock_adjusted:
                steps["arr"] = {**base, "rule": "no_report",
                                "text": "It should have arrived by now but nobody has reported it, so the time "
                                        "is moved to now and everything after it moves with it."}
            elif late_in is not None and late_in > 0:
                steps["arr"] = {**base, "rule": "recover",
                                "text": f"Left {names[prev.seq]} {_late(late_in)}. The timetable allows "
                                        f"{sched_run} min to {names[stop.seq]}; {need}. So up to {spare} min "
                                        f"can be won back: {late_in} - {min(spare, late_in)} = "
                                        f"{_late(late_out)}."}
            else:
                steps["arr"] = {**base, "rule": "carry",
                                "text": f"Left {names[prev.seq]} {_late(late_in)}, so it arrives "
                                        f"{_late(late_out)} (a train that isn't late has nothing to win back)."}

        # ── departure ──
        if stop.sched_dep is not None and p.dep.value is not None:
            late_out = _m(p.dep.value, stop.sched_dep)
            if i == 0:
                base = {"late_in": None, "late_out": late_out}
                rule, text = (("actual", f"Reported by the crew: left {_late(late_out)}.")
                              if p.dep.source == Source.ACTUAL else
                              ("estimate", f"Crew estimate: leaves {_late(late_out)}.")
                              if p.dep.source == Source.OPERATOR else
                              ("no_report", "Due to leave by now but not reported yet, so moved to now.")
                              if p.dep.clock_adjusted else
                              ("origin", "Leaves the first station at its timetable time."))
                steps["dep"] = {**base, "rule": rule, "text": text}
            else:
                sched_halt = _m(stop.sched_dep, stop.sched_arr)
                used = stop.recovery_halt_min
                spare = max(0, sched_halt - used)
                late_in = _m(p.arr.value, stop.sched_arr)
                base = {"late_in": late_in, "late_out": late_out, "scheduled_min": sched_halt,
                        "needed_min": used, "fastest_min": stop.min_halt_min, "spare_min": spare,
                        "won_back": (late_in - late_out) if (late_in is not None and late_out is not None) else None}
                src = p.dep.source
                if src == Source.ACTUAL:
                    steps["dep"] = {**base, "rule": "actual", "text": f"Reported by the crew: left {_late(late_out)}."}
                elif p.dep.needs_review:
                    steps["dep"] = {**base, "rule": "needs_review",
                                    "text": "The crew's estimate is no longer possible; the calculated time is "
                                            "shown until the crew reviews it."}
                elif src == Source.OPERATOR:
                    steps["dep"] = {**base, "rule": "estimate", "text": f"Crew estimate: leaves {_late(late_out)}."}
                elif p.dep.clock_adjusted:
                    steps["dep"] = {**base, "rule": "no_report",
                                    "text": "Due to leave by now but not reported, so moved to now."}
                elif late_in is not None and late_in > 0:
                    steps["dep"] = {**base, "rule": "recover",
                                    "text": f"Arrives {_late(late_in)}. The halt is {sched_halt} min and "
                                            f"needs {used}, so up to {spare} min is won back by a shorter halt: "
                                            f"leaves {_late(late_out)}."}
                elif late_in is not None and late_in < 0 and stop.is_commercial:
                    steps["dep"] = {**base, "rule": "wait",
                                    "text": f"Arrives {_late(late_in)} but passengers board at the timetable "
                                            f"time, so it waits and leaves on time."}
                elif late_in is not None and late_in < 0:
                    steps["dep"] = {**base, "rule": "technical",
                                    "text": f"Technical halt (no passengers board), so it may leave early: "
                                            f"{_late(late_out)}."}
                else:
                    steps["dep"] = {**base, "rule": "carry", "text": f"Leaves {_late(late_out)}."}
        out[stop.seq] = steps
    return out
