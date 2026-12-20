// Fog Mode building blocks: risk, the connection window, Fog Score, the decision, Plan B, the timeline.
// Every number comes from the backend; these components only lay it out.
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight, Bell, CircleCheck, CircleHelp, Clock, CloudFog, Hourglass, Info, MoonStar, Repeat, Route as RouteIcon,
  ShieldAlert, ShieldCheck, Sparkles, TrainFront, TriangleAlert, MessageSquare
} from "lucide-react";
import { hhmm, minutesBetween, usePoll } from "../lib";
import { useAuth } from "../auth";
import { Card, Eyebrow, TrainPlate } from "./ui";

// ───────────── risk ─────────────
export const RISK = {
  UNKNOWN: { label: "Unknown", chip: "bg-slate-100 text-slate-700", bar: "bg-slate-300", ring: "border-slate-300", Icon: CircleHelp },
  LIKELY_SAFE: { label: "Likely safe", chip: "bg-go-soft text-go", bar: "bg-go", ring: "border-go/40", Icon: ShieldCheck },
  WATCH: { label: "Watch", chip: "bg-caution-soft text-caution", bar: "bg-[#e0a000]", ring: "border-[#e0a000]/50", Icon: Info },
  AT_RISK: { label: "At risk", chip: "bg-[#ffe8d1] text-[#9a3f00]", bar: "bg-[#e8710a]", ring: "border-[#e8710a]/50", Icon: TriangleAlert },
  HIGH_RISK: { label: "High risk", chip: "bg-stop-soft text-stop", bar: "bg-stop", ring: "border-stop/50", Icon: ShieldAlert },
  CRITICAL: { label: "Critical", chip: "bg-stop text-white", bar: "bg-[#7a1209]", ring: "border-stop", Icon: ShieldAlert },
};

export function RiskChip({ level, className = "" }) {
  const r = RISK[level] || RISK.UNKNOWN;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ${r.chip} ${className}`}>
      <r.Icon className="h-3.5 w-3.5" aria-hidden />{r.label}
    </span>
  );
}

export function pct(p) {
  if (p === null || p === undefined) return "—";
  if (p > 0 && p < 0.01) return "<1%";
  if (p < 1 && p > 0.99) return ">99%";
  return `${Math.round(p * 100)}%`;
}

// "About 3 in 10": easier to picture than a percentage.
export function inTen(p) {
  if (p === null || p === undefined) return null;
  const n = Math.round(p * 10);
  if (n === 0) return "less than 1 in 10";
  if (n === 10) return "almost certain";
  return `about ${n} in 10`;
}

export const OUTCOME = {
  PENDING: null,
  LIKELY_MADE: { text: "Connection made (both times reported)", tone: "bg-go-soft text-go", Icon: CircleCheck },
  MISSED_CONFIRMED: { text: "Connection missed (both times reported)", tone: "bg-stop text-white", Icon: TriangleAlert },
  SWITCHED: { text: "Switched to Plan B", tone: "bg-rail-soft text-rail", Icon: Repeat },
};

export const STATUS = { MONITORING: "Monitoring", PAUSED: "Paused", STOPPED: "Stopped", COMPLETED: "Completed" };

// ───────────── the hero: what should I do? ─────────────
export function DecisionHero({ v }) {
  const c = v.connection;
  const d = v.decision;
  const r = RISK[c.risk_level] || RISK.UNKNOWN;
  const left = d.deadline ? minutesBetween(v.now, d.deadline) : null;
  const outcome = OUTCOME[v.connection_outcome];
  return (
    <Card className={`border-2 ${r.ring} p-0`}>
      <div className="flex flex-wrap items-start justify-between gap-3 p-4 sm:p-5">
        <div className="min-w-0">
          <Eyebrow>Your connection at {v.interchange.name}</Eyebrow>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <RiskChip level={c.risk_level} className="text-sm" />
            {v.fog.fog_mode && <FogChip />}
            {outcome && (
              <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ${outcome.tone}`}>
                <outcome.Icon className="h-3.5 w-3.5" aria-hidden />{outcome.text}
              </span>
            )}
          </div>
          <p className="mt-3 text-xl font-bold leading-snug text-ink sm:text-2xl">{d.action_text}</p>
          {d.last_service_warning && (
            <p className="mt-2 flex items-start gap-1.5 text-sm font-medium text-stop"><MoonStar className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />{d.last_service_warning}</p>
          )}
        </div>
        <div className="shrink-0 text-right">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Chance of missing</div>
          <div className="font-display text-5xl font-bold leading-none tabular-nums text-ink">{pct(c.p_miss)}</div>
          {c.p_miss !== null && <div className="text-xs text-slate-500">{inTen(c.p_miss)}</div>}
        </div>
      </div>
      <div className="grid gap-px border-t border-slate-100 bg-slate-100 sm:grid-cols-3">
        <Stat label="Time to change" value={c.available_min === null ? "—" : `${Math.round(c.available_min)} min`}
          note={`you need ≈ ${Math.round(c.required_min)} min`} />
        <Stat label="Delay budget" value={c.delay_budget_min === null ? "—" :
          c.delay_budget_min >= 0 ? `+${Math.round(c.delay_budget_min)} min` : `${Math.round(c.delay_budget_min)} min`}
          note={c.delay_budget_min === null ? "" : c.delay_budget_min >= 0 ? "Train 1 can lose this much more" : "over the safe limit"} />
        <Stat label={d.deadline_kind === "INFORMATIONAL" ? "Decision time (info)" : "Decide by"}
          value={d.deadline ? hhmm(d.deadline) : "—"}
          note={left === null ? "" : left > 0 ? `in ${fmtMin(left)} (journey clock)` : "passed"} urgent={left !== null && left <= 15 && d.state !== "MONITOR"} />
      </div>
      {c.counterfactual && (
        <p className="flex items-start gap-1.5 border-t border-slate-100 px-4 py-3 text-sm text-slate-700 sm:px-5">
          <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-rail" aria-hidden />{c.counterfactual}
        </p>
      )}
    </Card>
  );
}

export function fmtMin(m) {
  const a = Math.abs(Math.round(m));
  return a < 60 ? `${a} min` : `${Math.floor(a / 60)} h ${a % 60} min`;
}

function Stat({ label, value, note, urgent = false }) {
  return (
    <div className="bg-white px-4 py-3 sm:px-5">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</div>
      <div className={`font-display text-2xl font-bold tabular-nums ${urgent ? "text-stop" : "text-ink"}`}>{value}</div>
      {note && <div className="text-xs text-slate-500">{note}</div>}
    </div>
  );
}

export function FogChip() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-700 px-2.5 py-0.5 text-xs font-bold text-white">
      <CloudFog className="h-3.5 w-3.5" aria-hidden />Fog Mode
    </span>
  );
}

// ───────────── the connection window: arrival range vs departure range ─────────────
export function ConnectionWindow({ v }) {
  const c = v.connection;
  if (!c.arr_p50 || !c.dep_p50) return null;
  const times = [c.arr_p10, c.arr_p90, c.dep_p10, c.dep_p90, v.t1.scheduled, v.t2.scheduled].filter(Boolean).map((t) => new Date(t).getTime());
  const lo = Math.min(...times) - 10 * 60000;
  const hi = Math.max(...times) + (c.required_min + 10) * 60000;
  const x = (iso) => `${((new Date(iso).getTime() - lo) / (hi - lo)) * 100}%`;
  const w = (a, b) => `${Math.max(0.8, ((new Date(b).getTime() - new Date(a).getTime()) / (hi - lo)) * 100)}%`;
  const needEnd = new Date(new Date(c.arr_p50).getTime() + c.required_min * 60000).toISOString();
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <Eyebrow>The connection window</Eyebrow>
        <span className="text-xs text-slate-500">{c.range_kind === "empirical" ? "Ranges measured from past journeys" : "Estimated scenario range (little history)"}</span>
      </div>
      <div className="relative mt-4 h-24">
        <Lane y="top-0" label={`${v.t1.number} arrives`} color="bg-rail" from={c.arr_p10} to={c.arr_p90} mid={c.arr_p50} x={x} w={w} sched={v.t1.scheduled} />
        <div className="absolute top-[34px] h-3 rounded-sm bg-[repeating-linear-gradient(90deg,#94a3b8_0_4px,transparent_4px_8px)] opacity-70"
          style={{ left: x(c.arr_p50), width: w(c.arr_p50, needEnd) }} title="Transfer + safety buffer" />
        <Lane y="top-[52px]" label={`${v.t2.number} leaves`} color="bg-board-deep" from={c.dep_p10} to={c.dep_p90} mid={c.dep_p50} x={x} w={w} sched={v.t2.scheduled} />
      </div>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
        <span><b>Arrival</b> {hhmm(c.arr_p10)}–{hhmm(c.arr_p90)} in 8 of 10 scenarios (middle {hhmm(c.arr_p50)})</span>
        <span><b>Departure</b> {hhmm(c.dep_p10)}–{hhmm(c.dep_p90)} (middle {hhmm(c.dep_p50)})</span>
        <span className="flex items-center gap-1"><span className="inline-block h-2 w-4 bg-[repeating-linear-gradient(90deg,#94a3b8_0_3px,transparent_3px_6px)]" />transfer + buffer ({Math.round(c.required_min)} min)</span>
      </div>
      <p className="mt-3 text-sm text-slate-700">{c.explanation}</p>
    </Card>
  );
}

function Lane({ y, label, color, from, to, mid, x, w, sched }) {
  return (
    <div className={`absolute inset-x-0 ${y} h-8`}>
      <div className="absolute -top-0.5 left-0 text-[11px] font-semibold text-slate-500">{label}</div>
      <div className="absolute top-4 h-0.5 w-full bg-slate-100" />
      <div className={`absolute top-[11px] h-3 rounded-full ${color} opacity-30`} style={{ left: x(from), width: w(from, to) }} />
      <div className={`absolute top-[8px] h-[18px] w-1 rounded-full ${color}`} style={{ left: x(mid) }} title={`likely ${hhmm(mid)}`} />
      {sched && <div className="absolute top-[6px] h-[22px] w-px border-l border-dashed border-slate-500" style={{ left: x(sched) }} title={`timetable ${hhmm(sched)}`} />}
    </div>
  );
}

// ───────────── Fog Score ─────────────
export function FogScoreCard({ v, compact = false }) {
  const f = v.fog;
  const cls = { HIGH: "text-go", MODERATE: "text-caution", LOW: "text-[#9a3f00]", SEVERE: "text-stop" }[f.classification];
  return (
    <Card className={f.fog_mode ? "border-slate-500 bg-slate-50" : ""}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <Eyebrow className="flex items-center gap-1"><CloudFog className="h-3.5 w-3.5" aria-hidden />How much can we trust this?</Eyebrow>
          <div className={`mt-1 text-lg font-bold ${cls}`}>{f.classification_label}</div>
        </div>
        <div className="text-right">
          <div className="font-display text-4xl font-bold leading-none tabular-nums">{f.data_confidence}<span className="text-lg text-slate-400">/100</span></div>
          <div className="text-xs text-slate-500">data confidence</div>
        </div>
      </div>
      <p className="mt-2 text-sm text-slate-700">{f.explanation}</p>
      {!compact && (
        <>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Factor name="Freshness" v={f.freshness} w="35%" />
            <Factor name="Source" v={f.source} w="25%" />
            <Factor name="History" v={f.history} w="20%" />
            <Factor name="Consistency" v={f.consistency} w="20%" />
          </div>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {f.trains.map((t) => (
              <div key={t.train} className="rounded-xl bg-white px-3 py-2 text-xs text-slate-600 ring-1 ring-slate-200">
                <div className="font-semibold text-ink">{t.train}</div>
                <div>{t.done ? "Already at the interchange (reported)" : t.last_observation ? `Last report: ${t.last_observation}` : "No report yet"}</div>
                {t.missed_station && <div className="font-semibold text-stop">Missing report: {t.missed_station}</div>}
                <div>History: {t.history_samples} past journeys · source: {String(t.source_kind || "").toLowerCase().replace("_", " ")}</div>
              </div>
            ))}
          </div>
          {(f.missing.length > 0 || f.notes.length > 0) && (
            <ul className="mt-3 space-y-0.5 text-xs text-slate-500">
              {f.missing.map((m) => <li key={m}>• Missing: {m}</li>)}
              {f.notes.map((m) => <li key={m}>• {m}</li>)}
            </ul>
          )}
        </>
      )}
    </Card>
  );
}

function Factor({ name, v, w }) {
  return (
    <div className="rounded-lg bg-white px-2.5 py-2 ring-1 ring-slate-200">
      <div className="flex justify-between text-[11px] text-slate-500"><span>{name}</span><span>{w}</span></div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full bg-rail" style={{ width: `${v ?? 0}%` }} />
      </div>
      <div className="mt-0.5 text-sm font-semibold tabular-nums">{v === null || v === undefined ? "not measured" : v}</div>
    </div>
  );
}

// ───────────── Wait or Act ─────────────
export function WaitOrAct({ v }) {
  const d = v.decision;
  const map = {
    MONITOR: ["Nothing to decide", "bg-go-soft text-go", ShieldCheck],
    WAIT_FOR_UPDATE: ["Wait for the next update", "bg-rail-soft text-rail", Hourglass],
    ACT_NOW: ["Act now", "bg-stop-soft text-stop", TriangleAlert],
    WINDOW_EXPIRED: ["Safe window passed", "bg-slate-200 text-ink", Clock],
    UNKNOWN: ["Not enough data", "bg-slate-100 text-slate-700", CircleHelp],
  };
  const [label, toneCls, Icon] = map[d.wait_or_act] || map.UNKNOWN;
  return (
    <Card>
      <Eyebrow>Wait or act?</Eyebrow>
      <div className={`mt-2 inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-sm font-bold ${toneCls}`}><Icon className="h-4 w-4" aria-hidden />{label}</div>
      <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
        <div><dt className="text-xs text-slate-500">Next report expected</dt>
          <dd className="font-semibold">{d.next_obs_at ? `${d.next_obs_station}, ≈ ${hhmm(d.next_obs_at)}` : "—"}</dd></div>
        <div><dt className="text-xs text-slate-500">Your decision time</dt>
          <dd className="font-semibold">{d.deadline ? hhmm(d.deadline) : "—"}</dd></div>
        <div className="col-span-2"><dt className="text-xs text-slate-500">Could that report change the advice?</dt>
          <dd className="font-semibold">{d.update_could_change === null ? "—" : d.update_could_change ? "Yes: it's worth waiting for if it comes before your decision time"
            : "No: whatever it says, the advice stays the same"}</dd></div>
      </dl>
      <p className="mt-3 text-sm text-slate-700">{d.explanation}</p>
    </Card>
  );
}

// ───────────── Plan B ─────────────
const LABEL = {
  RECOMMENDED: "bg-rail text-white", SAFEST: "bg-go-soft text-go", FASTEST: "bg-early-soft text-early",
  EARLIEST: "bg-slate-100 text-slate-700", LAST: "bg-[#2b2f3a] text-white",
};
const LABEL_TEXT = { RECOMMENDED: "Recommended", SAFEST: "Safest", FASTEST: "Fastest", EARLIEST: "Earliest", LAST: "Last service" };

export function PlanBList({ v, onSwitch, busy }) {
  const pb = v.plan_b;
  const opts = [...pb.options].sort((a, b) => (a.is_current === b.is_current ? 0 : a.is_current ? -1 : 1));
  return (
    <div className="space-y-3">
      <Card className="bg-rail-soft/60">
        <p className="text-sm font-medium text-ink">{pb.explanation}</p>
        {pb.tradeoff && <p className="mt-1 text-sm text-slate-700">{pb.tradeoff}</p>}
        <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-700">
          <span><b>Home by</b> (current plan, with fallbacks): likely {hhmm(pb.home_p50)}, 90% by {hhmm(pb.home_p90)}</span>
          {pb.p_stranded !== null && <span><b>No train left</b> in our timetable: {pct(pb.p_stranded)}</span>}
        </div>
        {v.home_by && (
          <p className={`mt-1 text-sm font-semibold ${v.home_by.safe_ok ? "text-go" : v.home_by.likely_ok ? "text-caution" : "text-stop"}`}>
            Your target {hhmm(v.home_by.target)}: {v.home_by.safe_ok ? "very likely" : v.home_by.likely_ok ? "likely, but not certain" : "unlikely with the current plan"}
          </p>
        )}
      </Card>
      {opts.map((o) => (
        <Card key={o.run_id} className={`${o.labels.includes("RECOMMENDED") ? "border-2 border-rail" : ""} ${o.feasible ? "" : "opacity-60"}`}>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <TrainPlate number={o.number} />
                <span className="font-semibold">{o.name}</span>
                {o.is_current && <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-bold text-slate-700">YOUR CURRENT CONNECTION</span>}
                {o.labels.map((l) => <span key={l} className={`rounded-md px-1.5 py-0.5 text-[11px] font-bold ${LABEL[l]}`}>{LABEL_TEXT[l]}</span>)}
              </div>
              <p className="mt-1.5 text-sm text-slate-700">{o.explanation}</p>
            </div>
            <div className="text-right">
              <div className="text-xs text-slate-500">Chance you make it</div>
              <div className="font-display text-3xl font-bold tabular-nums">{o.p_success === null ? "—" : pct(o.p_success)}</div>
            </div>
          </div>
          {o.feasible && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3 text-sm">
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-slate-600">
                <span>Leaves ≈ <b className="text-ink">{hhmm(o.dep_p50)}</b></span>
                <span>Arrives ≈ <b className="text-ink">{hhmm(o.dest_p50)}</b></span>
                {o.wait_min !== null && <span>Wait ≈ {fmtMin(o.wait_min)}</span>}
                {o.extra_delay_min !== null && !o.is_current && <span>{o.extra_delay_min > 0 ? `+${fmtMin(o.extra_delay_min)} vs your plan` : "no later than your plan"}</span>}
              </div>
              {!o.is_current && onSwitch && v.journey_status !== "STOPPED" && v.journey_status !== "COMPLETED" && (
                <button disabled={busy} onClick={() => onSwitch(o)}
                  className="flex h-9 items-center gap-1.5 rounded-lg bg-rail px-3 font-semibold text-white disabled:opacity-50">
                  <Repeat className="h-4 w-4" aria-hidden />I'll take this one
                </button>
              )}
            </div>
          )}
        </Card>
      ))}
      <p className="text-xs text-slate-500">
        Ranking: reliability 45%, arrival 25%, waiting 15%, transfer 10%, night-time waiting 5%. Only trains in the timetable
        we have are shown; seat availability and tickets are not checked.
      </p>
    </div>
  );
}

// ───────────── trains ─────────────
export function TrainsCard({ v }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {[["Train 1 · you're on it", v.t1, "arrives"], [`Train 2 · your connection${v.switched ? " (Plan B)" : ""}`, v.t2, "leaves"]].map(([title, t, verb]) => (
        <Card key={title}>
          <Eyebrow>{title}</Eyebrow>
          <div className="mt-1 flex flex-wrap items-center gap-2"><TrainPlate number={t.number} /><span className="font-semibold">{t.name}</span></div>
          <div className="mt-1 text-sm text-slate-500">{t.from} → {t.to}</div>
          <div className="mt-2 flex items-center gap-1.5 text-sm font-medium"><TrainFront className="h-4 w-4 text-rail" aria-hidden />{t.position}</div>
          <div className="mt-2 text-sm">
            {verb} {t.station}: <b>{hhmm(t.likely)}</b> <span className="text-slate-500">(timetable {hhmm(t.scheduled)}{t.delay_min ? `, ${t.delay_min > 0 ? "+" : ""}${t.delay_min} min` : ""})</span>
            {t.clock_adjusted && <span className="ml-1 rounded bg-slate-100 px-1 text-[11px] font-semibold text-slate-600">overdue, pushed to now</span>}
          </div>
          {t.status === "CANCELLED" && <div className="mt-2 rounded-lg bg-stop px-2 py-1 text-sm font-bold text-white">Cancelled</div>}
          <Link to={`/train/${t.run_id}`} className="mt-2 inline-flex items-center gap-1 text-sm font-semibold text-rail">Full timetable <ArrowRight className="h-4 w-4" aria-hidden /></Link>
        </Card>
      ))}
    </div>
  );
}

export function Assumptions({ v }) {
  const items = [...(v.connection.assumptions || []), ...(v.decision.assumptions || [])];
  return (
    <details className="rounded-2xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
      <summary className="cursor-pointer font-semibold text-ink">Assumptions behind these numbers</summary>
      <ul className="mt-2 space-y-1">{items.map((a) => <li key={a}>• {a}</li>)}<li>• {v.model_note}</li></ul>
    </details>
  );
}

// ───────────── timeline ─────────────
const KIND_ICON = { ASSESSMENT: RouteIcon, ALERT: Bell, ACTIVITY: CircleCheck, REPORT: TrainFront, DELIVERY: MessageSquare };
export function Timeline({ items }) {
  if (!items?.length) return <p className="text-sm text-slate-500">Nothing yet.</p>;
  return (
    <ol className="relative space-y-3 border-l-2 border-slate-200 pl-5">
      {[...items].reverse().map((it, i) => {
        const Icon = KIND_ICON[it.type] || Info;
        return (
          <li key={i} className="relative">
            <span className="absolute -left-[31px] top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-white ring-2 ring-slate-200">
              <Icon className="h-3 w-3 text-rail" aria-hidden />
            </span>
            <div className="text-xs font-semibold text-slate-500">{hhmm(it.at)} · {it.type === "REPORT" ? `${it.train} report` : it.type.toLowerCase()}</div>
            {it.type === "ASSESSMENT" ? (
              <div className="text-sm"><RiskChip level={it.risk_level} /> <span className="ml-1 font-semibold">{pct(it.p_miss)}</span>
                {it.fog_mode && <span className="ml-1"><FogChip /></span>}
                <span className="ml-1 text-slate-600">{it.text}</span></div>
            ) : it.type === "ALERT" ? (
              <div className="text-sm"><b>{it.title}</b>{!it.push && <span className="ml-1 text-xs text-slate-500">(in the centre, no notification)</span>}
                <div className="text-slate-600">{it.text}</div></div>
            ) : it.type === "DELIVERY" ? (
              <div className={`text-sm ${it.status === "FAILED" ? "text-stop" : "text-slate-700"}`}>{it.text}</div>
            ) : <div className="text-sm text-slate-700">{it.text}</div>}
          </li>
        );
      })}
    </ol>
  );
}

// ───────────── notification bell (header) ─────────────
export function NotificationBell({ className = "" }) {
  const { call, entered } = useAuth();
  const n = usePoll(() => (entered ? call("/api/alerts?include_silent=false") : Promise.resolve({ unread: 0 })), [entered], 15000);
  const unread = n.data?.unread || 0;
  return (
    <Link to="/alerts" title="Notifications" aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}
      className={`relative flex h-9 items-center rounded-lg px-2 text-white/85 hover:bg-white/10 hover:text-white ${className}`}>
      <Bell className="h-4 w-4" aria-hidden />
      {unread > 0 && <span className="absolute -right-0.5 -top-0.5 min-w-[18px] rounded-full bg-board px-1 text-center text-[11px] font-bold leading-[18px] text-black">{unread > 9 ? "9+" : unread}</span>}
    </Link>
  );
}

// ───────────── baselines side by side ─────────────
export function ComparePanel({ compare }) {
  if (!compare || !compare.fog_mode) return null;
  const rows = [
    ["Timetable only", compare.timetable, "Trusts the printed times"],
    ["Delay tracker", compare.constant, "Carries Train 1's latest delay forward"],
    ["RailPulse Fog Mode", compare.fog_mode, "Both trains, uncertainty, transfer, fog"],
  ];
  return (
    <Card>
      <Eyebrow>Same timeline, three approaches</Eyebrow>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-slate-500"><tr><th className="py-1 pr-3">Approach</th><th className="pr-3">First warning</th><th className="pr-3">Notifications</th><th>Plan B ready in time</th></tr></thead>
          <tbody>
            {rows.map(([name, r, note]) => (
              <tr key={name} className={`border-t border-slate-100 ${name.startsWith("RailPulse") ? "font-semibold text-rail" : ""}`}>
                <td className="py-2 pr-3">{name}<div className="text-xs font-normal text-slate-500">{note}</div></td>
                <td className="pr-3">{r.first_warning ? hhmm(r.first_warning) : "never"}</td>
                <td className="pr-3 tabular-nums">{r.alerts}</td>
                <td>{r.plan_b_ready === undefined || r.plan_b_ready === null ? "—" : r.plan_b_ready ? "Yes" : "No"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-slate-500">{compare.label}</p>
    </Card>
  );
}

export function Chance({ p }) {
  const [open, setOpen] = useState(false);
  return (
    <button onClick={() => setOpen(!open)} className="text-left text-xs text-slate-500 underline decoration-dotted">
      {open ? `${pct(p)} = share of 1,000 simulated futures in which you miss the train` : "What does this number mean?"}
    </button>
  );
}
