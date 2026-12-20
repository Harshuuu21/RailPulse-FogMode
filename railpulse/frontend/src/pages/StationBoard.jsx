// Passenger: every train at one station, styled like the display board on the platform.
import { Link, useParams } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { useAuth } from "../auth";
import { dayLabel, hhmm, usePoll } from "../lib";
import { BackLink, ErrorNote, Lamp, Layout, LiveBadge, Nameboard, Skeleton, SourceBadge, delayText, tone } from "../components/ui";

const COLS = "sm:grid sm:grid-cols-[5.5rem_minmax(0,1fr)_4.5rem_5.5rem_8.5rem_1rem] sm:items-center sm:gap-3";
const STATUS_TEXT = { go: "text-[#4ade80]", caution: "text-[#fbbf24]", stop: "text-[#f87171]", early: "text-[#7dd3fc]", none: "text-white/70" };

export default function StationBoard() {
  const { code } = useParams();
  const { call } = useAuth();
  const { data, error, loading } = usePoll(() => call(`/api/stations/${code}/board`), [code]);

  return (
    <Layout>
      <div className="mb-3"><BackLink to="/">Search</BackLink></div>
      {loading && !data ? <Skeleton rows={3} /> : error && !data ? <ErrorNote error={error} /> : (
        <>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <Nameboard code={data.station.code} name={data.station.name} size="lg" />
            <LiveBadge />
          </div>
          <p className="mb-5 mt-3 text-slate-600">Trains calling here in the next day, with times from the crew on board.</p>

          <div className="overflow-hidden rounded-2xl bg-[#0b1221] text-white shadow-lift ring-1 ring-black/40">
            <div className={`hidden border-b border-white/10 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-white/50 ${COLS}`}>
              <span>Train</span><span>Name / route</span><span className="text-right">Sched</span><span className="text-right">Expected</span><span>Status</span><span />
            </div>
            <ul>
              {data.trains.map((t) => {
                const s = t.stop;
                const point = s.arr.value ? s.arr : s.dep;
                const verb = s.arr.value ? (s.arr.source === "ACTUAL" ? "Arrived" : "Arrives") : "Departs";
                const tn = tone(point.delay_min);
                return (
                  <li key={t.run_id} className="border-b border-white/[0.07] last:border-0">
                    <Link to={`/train/${t.run_id}?at=${s.seq}`}
                      className={`group block px-4 py-3.5 transition hover:bg-white/[0.04] ${COLS} ${s.passed ? "opacity-45" : ""}`}>
                      <div className="flex items-start justify-between gap-3 sm:contents">
                        <span className="font-display text-xl font-bold tracking-wider text-board">{t.train.number}</span>
                        <span className="min-w-0 flex-1 sm:flex-none">
                          <span className="block truncate font-semibold">{t.train.name}</span>
                          <span className="block truncate text-xs text-white/55">
                            {t.from} → {t.to} · {s.passed ? "already left" : t.position}
                          </span>
                        </span>
                        <span className="hidden text-right font-display text-lg text-white/55 sm:block">{hhmm(s.sched_arr || s.sched_dep)}</span>
                        <span className="text-right">
                          <span className="block text-[10px] font-semibold uppercase tracking-wider text-white/45 sm:hidden">{verb}</span>
                          <span className="font-display text-3xl font-bold leading-none tracking-wide text-[#ffb000] sm:text-2xl">{hhmm(point.value)}</span>
                          {dayLabel(point.value) && <span className="block text-[11px] text-white/50">{dayLabel(point.value)}</span>}
                          <span className="block text-[11px] text-white/45 sm:hidden">sched {hhmm(s.sched_arr || s.sched_dep)}</span>
                        </span>
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-2 sm:mt-0 sm:block">
                        <span className={`inline-flex items-center gap-1.5 text-sm font-semibold ${STATUS_TEXT[tn]}`}>
                          <Lamp tone={tn} className="h-2.5 w-2.5" />{delayText(point.delay_min)}
                        </span>
                        <span className="hidden text-[11px] text-white/45 sm:block">{verb.toLowerCase()}</span>
                        {(point.source === "OPERATOR" || point.source === "ACTUAL" || point.needs_review || point.clock_adjusted) && (
                          <span className="sm:hidden"><SourceBadge point={point} /></span>
                        )}
                      </div>
                      <ChevronRight className="hidden h-4 w-4 text-white/30 transition group-hover:text-white/70 sm:block" aria-hidden />
                    </Link>
                  </li>
                );
              })}
              {data.trains.length === 0 && <li className="px-4 py-8 text-center text-white/60">No trains at this station in the next day.</li>}
            </ul>
          </div>
          <p className="mt-3 text-xs text-slate-500">Tap a train to see every station and why the time changed.</p>
        </>
      )}
    </Layout>
  );
}
