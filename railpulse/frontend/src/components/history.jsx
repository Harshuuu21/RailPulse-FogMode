// "How did this time change?" for one station (chart + timeline), and the full trail of a run.
import { useEffect, useState } from "react";
import { Check, CircleCheck, PencilLine } from "lucide-react";
import { useAuth } from "../auth";
import { ago, hhmm } from "../lib";
import { DelayChip, ErrorNote, Sheet, Skeleton, SourceBadge, Time } from "./ui";

const SOURCE_COLOR = { TIMETABLE: "#64748b", SYSTEM: "#1d4ed8", OPERATOR: "#7c3aed", ACTUAL: "#059669" };

function causeSentence(r) {
  const c = r.cause;
  if (r.live) return r.clock_adjusted
    ? "No report from the crew yet, so the expected time moves with the clock"
    : "Recalculated just now";
  if (!c) return "Planned in the timetable";
  const what = c.kind === "arr" ? "arrival at" : "departure from";
  if (c.type === "ACTUAL") return `${c.by} recorded ${what} ${c.station} at ${hhmm(c.value)}`;
  if (c.type === "OVERRIDE") return `${c.by} estimated ${what} ${c.station} at ${hhmm(c.value)}`;
  return `${c.by} confirmed the ${what} ${c.station}`;
}

// Plan vs actual: how late this station was expected to be after each change (0 = timetable).
function PlanChart({ revs }) {
  const pts = revs.filter((r, i) => i === 0 || i === revs.length - 1 || r.eta !== revs[i - 1].eta);
  if (pts.length < 2 || pts.every((p) => p.eta === pts[0].eta)) return null;   // nothing moved: no chart
  const W = 340, H = 156, L = 54, R = 16, T = 24, B = 22;
  const ds = pts.map((p) => p.delay_min ?? 0);
  let lo = Math.min(0, ...ds), hi = Math.max(0, ...ds);
  if (hi - lo < 10) hi = lo + 10;
  const x = (i) => L + (i * (W - L - R)) / (pts.length - 1);
  const y = (d) => T + ((hi - d) * (H - T - B)) / (hi - lo);
  const showLabel = (i) => pts.length <= 6 || i === 0 || i === pts.length - 1 || ds[i] === Math.max(...ds);
  const fmt = (d) => (d === 0 ? "on time" : d > 0 ? `+${d} min` : `${d} min`);
  return (
    <figure className="mb-4 rounded-xl border border-slate-200 bg-white p-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img"
        aria-label={`Expected time changed ${pts.length - 1} times, from ${hhmm(pts[0].eta)} to ${hhmm(pts[pts.length - 1].eta)}`}>
        <line x1={L} x2={W - R} y1={y(0)} y2={y(0)} stroke="#94a3b8" strokeDasharray="4 4" />
        <text x={L - 6} y={y(0) + 3} textAnchor="end" fontSize="10" fill="#475569">plan</text>
        {hi > 0 && <text x={L - 6} y={y(hi) + 3} textAnchor="end" fontSize="10" fill="#475569">{fmt(hi)}</text>}
        {lo < 0 && <text x={L - 6} y={y(lo) + 3} textAnchor="end" fontSize="10" fill="#475569">{fmt(lo)}</text>}
        <polyline fill="none" stroke="#0b3d91" strokeWidth="2" strokeLinejoin="round"
          points={pts.map((p, i) => `${x(i)},${y(ds[i])}`).join(" ")} />
        {pts.map((p, i) => (
          <g key={i}>
            <circle cx={x(i)} cy={y(ds[i])} r={p.live ? 5 : 5.5}
              fill={p.live ? "#fff" : SOURCE_COLOR[p.source] || "#0b3d91"}
              stroke={p.live ? SOURCE_COLOR[p.source] || "#0b3d91" : "#fff"} strokeWidth="2"
              strokeDasharray={p.live ? "2 2" : undefined} />
            {showLabel(i) && (
              <text x={x(i)} y={y(ds[i]) - 9} textAnchor="middle" fontSize="11" fontWeight="600" fill="#0f172a">{hhmm(p.eta)}</text>
            )}
          </g>
        ))}
        <text x={L} y={H - 6} fontSize="10" fill="#475569">first plan</text>
        <text x={W - R} y={H - 6} textAnchor="end" fontSize="10" fill="#475569">{pts[pts.length - 1].source === "ACTUAL" ? "actual" : "now"}</text>
      </svg>
      <figcaption className="px-1 text-xs text-slate-600">
        Each dot is a change to the expected time; the dashed line is the timetable.
      </figcaption>
    </figure>
  );
}

const dayFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" });
const dayLabelShort = (iso) => ` · ${dayFmt.format(new Date(iso))}`;

const RULE_TITLE = {
  recover: "Won back on the way", carry: "Carried forward", actual: "Reported by the crew", estimate: "Crew estimate",
  needs_review: "Estimate needs review", no_report: "No report yet", wait: "Waits for passengers", technical: "Technical halt",
  origin: "First station",
};

// "Why this time?": the engine's working for this one time, step by step.
function WhyBox({ step }) {
  const nums = step.scheduled_min !== undefined && step.late_in !== null && step.late_in !== undefined && step.rule === "recover";
  return (
    <div className="mb-4 rounded-xl border border-rail/20 bg-rail-soft/60 p-3 text-sm">
      <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-rail">Why this time? · {RULE_TITLE[step.rule] || step.rule}</div>
      <p className="mt-1 text-slate-800">{step.text}</p>
      {nums && (
        <div className="mt-2 grid grid-cols-4 gap-1.5 text-center text-xs">
          {[["late before", `${step.late_in > 0 ? "+" : ""}${step.late_in}`], ["timetable", `${step.scheduled_min} min`],
            ["late trains need", `${step.needed_min} min`], ["late after", `${step.late_out > 0 ? "+" : ""}${step.late_out}`]].map(([k, val]) => (
            <div key={k} className="rounded-lg bg-white px-1 py-1.5"><div className="font-display text-lg font-bold leading-none tabular">{val}</div><div className="mt-0.5 text-slate-500">{k}</div></div>
          ))}
        </div>
      )}
    </div>
  );
}

export function StopHistorySheet({ runId, stop, onClose }) {
  const { call } = useAuth();
  const [kind, setKind] = useState("arr");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!stop) return;
    setKind(stop.sched_arr ? "arr" : "dep");
  }, [stop]);

  useEffect(() => {
    if (!stop) return;
    let live = true;   // ignore a slow answer for a station/kind the user already left
    setData(null);
    setError(null);
    call(`/api/runs/${runId}/stops/${stop.seq}/history?kind=${kind}`)
      .then((d) => live && setData(d))
      .catch((e) => live && setError(e));
    return () => { live = false; };
  }, [runId, stop, kind, call]);

  if (!stop) return null;
  const revs = data?.revisions || [];
  const last = revs[revs.length - 1];
  // Count real time changes only (a revision can also just change the source, e.g. timetable -> calculated).
  const moved = revs.filter((r, i) => i > 0 && r.eta !== revs[i - 1].eta).length;
  const worst = revs.reduce((m, r) => Math.max(m, r.delay_min ?? 0), 0);
  return (
    <Sheet open title={`How the plan changed · ${stop.name}`} onClose={onClose}>
      <div className="mb-3 flex gap-2">
        {stop.sched_arr && (
          <button onClick={() => setKind("arr")} className={`h-10 rounded-full px-4 text-sm font-medium ${kind === "arr" ? "bg-rail text-white" : "bg-slate-100"}`}>Arrival</button>
        )}
        {stop.sched_dep && (
          <button onClick={() => setKind("dep")} className={`h-10 rounded-full px-4 text-sm font-medium ${kind === "dep" ? "bg-rail text-white" : "bg-slate-100"}`}>Departure</button>
        )}
      </div>
      <ErrorNote error={error} />
      {!data ? <Skeleton rows={2} /> : (
        <>
          {last && (
            <div className="mb-3 rounded-xl bg-slate-50 p-3 text-sm">
              Planned <b className="tabular">{hhmm(data.scheduled)}</b> →{" "}
              {last.source === "ACTUAL" ? "actual" : "now expected"} <b className="tabular">{hhmm(last.eta)}</b>{" "}
              <DelayChip min={last.delay_min} />
              <div className="mt-1 text-slate-600">
                {moved === 0 ? "No change so far." : `Changed ${moved} time${moved === 1 ? "" : "s"}${worst > 0 ? `; at worst ${worst} min late` : ""}.`}
              </div>
            </div>
          )}
          {stop.why?.[kind] && <WhyBox step={stop.why[kind]} />}
          <PlanChart revs={revs} />
          <ol className="relative ml-2 border-l-2 border-slate-200">
            {revs.map((r, i) => (
              <li key={i} className="mb-4 ml-4">
                <span className={`absolute -left-[7px] mt-1.5 h-3 w-3 rounded-full ${i === revs.length - 1 ? "bg-rail" : "bg-slate-300"}`} />
                <div className="flex flex-wrap items-center gap-2">
                  <Time iso={r.eta} className="text-lg font-bold" />
                  <DelayChip min={r.delay_min} />
                  <SourceBadge point={{ source: r.source, needs_review: r.needs_review, clock_adjusted: r.live && r.clock_adjusted }} />
                </div>
                <div className="text-sm text-slate-700">{causeSentence(r)}</div>
                {r.cause?.reason && <div className="text-sm italic text-slate-600">“{r.cause.reason}”</div>}
                <div className="text-xs text-slate-500">{r.live ? "now (not a recorded change)" : <>changed at {hhmm(r.at)}{r.at && dayLabelShort(r.at)}</>}</div>
              </li>
            ))}
          </ol>
        </>
      )}
    </Sheet>
  );
}

const TYPE = {
  ACTUAL: [CircleCheck, "text-emerald-700", (e) => `${e.is_correction ? "Corrected " : "Recorded "}${e.kind === "arr" ? "arrival at" : "departure from"} ${e.station}`],
  OVERRIDE: [PencilLine, "text-violet-700", (e) => `Estimated ${e.kind === "arr" ? "arrival at" : "departure from"} ${e.station}`],
  CONFIRM: [Check, "text-blue-700", (e) => `Confirmed the calculated ${e.kind === "arr" ? "arrival" : "departure"} time at ${e.station}`],
};

export function Trail({ items, now }) {
  const [open, setOpen] = useState(null);
  if (!items) return <Skeleton rows={2} />;
  if (!items.length) return <p className="py-6 text-center text-slate-600">No updates yet. The timetable is shown.</p>;
  return (
    <ul className="divide-y divide-slate-100">
      {items.map((e) => {
        const [Icon, color, text] = TYPE[e.type];
        return (
          <li key={e.id} className="py-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-2">
                <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${color}`} aria-hidden />
                <div>
                  <div className="font-medium">
                    {text(e)}
                    {e.value && <span className="tabular"> · {hhmm(e.value)}</span>}
                    {e.is_correction && <span className="ml-2 rounded bg-amber-100 px-1.5 text-xs text-amber-900">correction</span>}
                  </div>
                  {e.reason && <div className="text-sm italic text-slate-700">“{e.reason}”</div>}
                  <div className="text-xs text-slate-600">
                    by <b>{e.by.name}</b> · {hhmm(e.at)} · {ago(e.at, now)}
                  </div>
                </div>
              </div>
              {e.impact.length > 0 && (
                <button onClick={() => setOpen(open === e.id ? null : e.id)} aria-expanded={open === e.id}
                  className="shrink-0 rounded-full bg-slate-100 px-3 py-1.5 text-xs font-medium">
                  {e.impact.length} time{e.impact.length > 1 ? "s" : ""} updated {open === e.id ? "▲" : "▼"}
                </button>
              )}
            </div>
            {open === e.id && (
              <ul className="ml-7 mt-2 grid grid-cols-2 gap-1 rounded-lg bg-slate-50 p-2 text-xs sm:grid-cols-3">
                {e.impact.map((c, i) => (
                  <li key={i}>
                    {c.station} {c.kind === "arr" ? "arr" : "dep"} → <b className="tabular">{hhmm(c.eta)}</b>
                  </li>
                ))}
              </ul>
            )}
          </li>
        );
      })}
    </ul>
  );
}
