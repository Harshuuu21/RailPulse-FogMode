// The train's identity and status, shared by the passenger and operator screens.
import { Clock, MessageSquareQuote, TrainFront } from "lucide-react";
import { ago } from "../lib";
import { DelayAt, LiveBadge, RouteStrip } from "./ui";

export const stripOf = (stops) =>
  stops.map((s) => ({ code: s.code, name: s.name, passed: s.passed, here: s.arr.source === "ACTUAL" && !s.passed }));

export function TrainHeader({ v, reason, compact = false, children }) {
  const live = v.status !== "ARCHIVED";
  return (
    <section className="relative overflow-hidden rounded-3xl bg-rail text-white shadow-lift">
      <div className="sleepers pointer-events-none absolute inset-x-0 bottom-0 h-2 opacity-50" aria-hidden />
      <div className={compact ? "p-4 sm:p-5" : "p-5 sm:p-6"}>
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <span className="inline-flex items-center gap-1 rounded-md bg-board px-2 py-0.5 font-display text-lg font-bold tracking-wider text-black">
              <TrainFront className="h-4 w-4" aria-hidden />{v.train.number}
            </span>
            {live ? <LiveBadge dark /> : <span className="rounded-full bg-white/10 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider">Ended</span>}
          </div>
          <div className="shrink-0 rounded-2xl bg-white px-2.5 py-2 text-ink"><DelayAt min={v.delay_min} at={v.delay_at} big /></div>
        </div>
        <h1 className={`mt-2 font-display font-bold uppercase leading-none tracking-tight ${compact ? "text-3xl sm:text-4xl" : "text-4xl sm:text-5xl"}`}>{v.train.name}</h1>
        <div className="mt-1.5 text-white/75">{v.from} <span className="text-board">→</span> {v.to}</div>
        <RouteStrip strip={stripOf(v.stops)} dark className={compact ? "mt-3" : "mt-5"} />
        <div className="mt-4 grid grid-cols-1 gap-x-6 gap-y-1.5 border-t border-white/15 pt-3 text-sm sm:grid-cols-2">
          <div className="flex items-center gap-2 font-semibold"><TrainFront className="h-4 w-4 shrink-0 text-board" aria-hidden />{v.position}</div>
          <div className="flex items-center gap-2 text-white/75">
            <Clock className="h-4 w-4 shrink-0" aria-hidden />
            {v.last_update ? <span>Crew update {ago(v.last_update.at, v.now)} · {v.last_update.by.split(" (")[0]}</span> : "No crew updates yet · showing the timetable"}
          </div>
          {reason && (
            <div className="flex items-start gap-2 text-white/75 sm:col-span-2">
              <MessageSquareQuote className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
              <span>Latest reason: <i className="text-white">“{reason}”</i></span>
            </div>
          )}
        </div>
        {children}
      </div>
    </section>
  );
}
