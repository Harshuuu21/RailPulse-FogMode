// Route timeline: every station on one screen. Arrival | track | station | departure.
// Scheduled time above, expected/actual below (coloured by delay), the track filled up to where the
// train is, the train drawn at its station or between two, and the spare time per section.
import { useEffect, useMemo, useRef } from "react";
import { CircleCheck, Clock, PencilLine, TrainFront, TriangleAlert } from "lucide-react";
import { ago, hhmm } from "../lib";

const TZ = "Asia/Kolkata";
const dayKey = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: TZ });
const dayName = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: TZ });
const COLS = "grid grid-cols-[4.25rem_2.25rem_minmax(0,1fr)_4.25rem] sm:grid-cols-[5rem_2.75rem_minmax(0,1fr)_5rem]";

function delayClass(min) {
  if (min === null || min === undefined) return "text-ink";
  if (min < 0) return "text-early";
  if (min === 0) return "text-go";
  return min <= 15 ? "text-caution" : "text-stop";
}

function TimeCell({ point, sched, align }) {
  if (!sched) return <div className={`py-3 text-xs text-slate-400 ${align}`}>—</div>;
  const Icon = point.needs_review ? TriangleAlert : point.source === "ACTUAL" ? CircleCheck
    : point.source === "OPERATOR" ? PencilLine : point.clock_adjusted ? Clock : null;
  const tip = point.needs_review ? "Crew estimate needs review" : point.source === "ACTUAL" ? "Actual"
    : point.source === "OPERATOR" ? "Crew estimate" : point.clock_adjusted ? "No update yet" : "Expected";
  return (
    <div className={`py-3 leading-tight ${align}`}>
      <div className="time text-[13px] text-slate-400">{hhmm(sched)}</div>
      <div className={`time inline-flex items-center gap-0.5 text-xl leading-none ${point.source === "ACTUAL" ? "font-bold" : "font-semibold"} ${delayClass(point.delay_min)}`}
        title={tip}>
        {hhmm(point.value)}
        {Icon && <Icon className="h-3.5 w-3.5" aria-label={tip} />}
      </div>
      {point.best && (
        <div className="mt-0.5 text-[11px] text-slate-500" title="Best case: every spare minute won back">
          best <span className="tabular font-semibold text-go">{hhmm(point.best)}</span>
        </div>
      )}
    </div>
  );
}

// One piece of track: filled where the train has been.
function Track({ top, bottom, children }) {
  const c = (part) => (part === "done" ? "bg-rail" : part === "todo" ? "bg-slate-200" : "bg-transparent");
  return (
    <div className="relative flex items-center justify-center" aria-hidden>
      <span className={`absolute left-1/2 top-0 h-1/2 w-1.5 -translate-x-1/2 ${c(top)}`} />
      <span className={`absolute bottom-0 left-1/2 h-1/2 w-1.5 -translate-x-1/2 ${c(bottom)}`} />
      {children}
    </div>
  );
}

// Spare time on a section: what the timetable allows (best case) and what late trains really won
// back on past journeys (likely), when there is enough history.
function SectionPill({ s }) {
  const sec = s.section;
  const learned = sec && sec.typical_min !== null && sec.typical_min !== undefined;
  const tip = learned
    ? `Timetable ${sec.scheduled_min} min, fastest possible ${sec.fastest_min} min, late trains usually took ${sec.typical_min} min (${sec.samples} past journeys)`
    : "Spare time in the timetable on this section: a late train can make up to this much";
  return (
    <div className="inline-flex flex-wrap items-center gap-x-1 rounded-full bg-go-soft px-2 py-0.5 font-medium text-go" title={tip}>
      {s.run_slack_min} min spare
      {learned && <span className="font-normal text-slate-600">· usually {sec.likely_slack_min} won back</span>}
    </div>
  );
}

function TrainMarker() {
  return (
    <span className="relative z-10 flex h-9 w-9 items-center justify-center rounded-full bg-rail text-board shadow-lift ring-4 ring-rail-soft">
      <TrainFront className="h-5 w-5" />
    </span>
  );
}

export function RouteTimeline({ run, mineSeq, onPick, className = "" }) {
  const stops = run.stops;
  const scroller = useRef(null);
  const marker = useRef(null);

  // Where is the train? At a station (arrived, not left) or between two (left one, next not reached).
  const { atIdx, betweenIdx } = useMemo(() => {
    const at = stops.findIndex((s) => s.arr.source === "ACTUAL" && !s.passed);
    const next = stops.findIndex((s) => !s.passed);
    const between = at === -1 && next > 0 && stops[next - 1].passed ? next : -1;
    return { atIdx: at, betweenIdx: between };
  }, [stops]);
  const firstDay = dayKey.format(new Date(stops[0].sched_dep || stops[0].sched_arr));
  const reached = (i) => stops[i].passed || i === atIdx;   // track up to here is travelled

  // Open centred on the train (scrolls this panel only, never the page).
  const markerKey = `${atIdx}:${betweenIdx}`;
  useEffect(() => {
    const box = scroller.current, m = marker.current;
    if (!box || !m) return;
    box.scrollTop = Math.max(0, m.offsetTop - box.clientHeight / 2 + m.offsetHeight / 2);
  }, [markerKey]);

  let lastDay = null;
  return (
    <div className={`relative flex flex-col ${className}`}>
      <div ref={scroller} className="relative max-h-[68vh] overflow-y-auto overscroll-contain lg:max-h-[calc(100vh-13rem)]">
        <div className={`${COLS} sticky top-0 z-20 border-b border-slate-200 bg-white px-2 py-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500`}>
          <span className="text-right">Arrival</span><span /><span className="pl-2">Station</span><span className="text-right">Departure</span>
        </div>
        <ol aria-label="Route timeline">
          {stops.map((s, i) => {
            const key = dayKey.format(new Date(s.sched_arr || s.sched_dep));
            const newDay = key !== lastDay;
            lastDay = key;
            const dayNo = Math.round((new Date(key) - new Date(firstDay)) / 86400000) + 1;
            const isAt = i === atIdx;
            const mine = s.seq === mineSeq;
            return (
              <li key={s.seq}>
                {/* The section from the previous station: the train if it's running here, and spare time */}
                {i > 0 && (
                  <div className={`${COLS} px-2`} ref={i === betweenIdx ? marker : undefined}>
                    <span />
                    <Track top={i === betweenIdx || reached(i) ? "done" : "todo"} bottom={reached(i) ? "done" : "todo"}>
                      {i === betweenIdx && <TrainMarker />}
                    </Track>
                    <div className={`pl-2 text-xs ${i === betweenIdx ? "py-2" : "py-1"}`}>
                      {i === betweenIdx && (
                        <div className="font-semibold text-rail">Running · next {s.name}</div>
                      )}
                      {s.run_slack_min >= 5 && <SectionPill s={s} />}
                    </div>
                    <span />
                  </div>
                )}
                {newDay && (
                  <div className="sticky top-8 z-10 border-y border-slate-200 bg-paper px-3 py-1 text-center text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-600">
                    Day {dayNo} · {dayName.format(new Date(s.sched_arr || s.sched_dep))}
                  </div>
                )}
                <button onClick={() => onPick?.(s)} ref={isAt ? marker : undefined}
                  className={`${COLS} w-full px-2 text-left transition hover:bg-paper ${mine ? "bg-board/15" : ""} ${isAt ? "bg-rail-soft" : ""}`}>
                  <TimeCell point={s.arr} sched={s.sched_arr} align="text-right" />
                  <Track top={i === 0 ? "none" : reached(i) ? "done" : "todo"}
                    bottom={i === stops.length - 1 ? "none" : s.passed ? "done" : "todo"}>
                    {isAt ? <TrainMarker /> : (
                      <span className={`relative z-10 h-3.5 w-3.5 rounded-full border-[3px] ${s.passed ? "border-rail bg-rail" : "border-slate-300 bg-white"}`} />
                    )}
                  </Track>
                  <div className="min-w-0 py-3 pl-2">
                    <div className="break-words font-semibold leading-tight">{s.name}</div>
                    <div className="mt-0.5 text-xs leading-tight text-slate-500">
                      {s.code}
                      {s.sched_arr && s.sched_dep && <> · halt {Math.round((new Date(s.sched_dep) - new Date(s.sched_arr)) / 60000)} min</>}
                      {mine && <b className="ml-1 rounded bg-board px-1 text-[10px] uppercase tracking-wider text-black">your station</b>}
                      {isAt && <b className="text-rail"> · train is here</b>}
                    </div>
                  </div>
                  <TimeCell point={s.dep} sched={s.sched_dep} align="text-right" />
                </button>
              </li>
            );
          })}
        </ol>
      </div>
      {/* One-line status, always visible under the timeline */}
      <div className="flex items-center justify-between gap-2 border-t border-slate-200 bg-white px-3 py-2 text-sm">
        <span className="min-w-0">
          <span className="block truncate font-semibold text-rail">{run.position}</span>
          <span className="block text-xs text-slate-500">
            {run.last_update ? <>Updated {ago(run.last_update.at)} by the crew</> : "No crew updates yet"} · refreshes every 5 s
          </span>
        </span>
        <span className="hidden shrink-0 items-center gap-2 text-xs text-slate-600 sm:flex">
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-go" />on time</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#e0a000]" />late</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-stop" />15+ late</span>
        </span>
      </div>
    </div>
  );
}
