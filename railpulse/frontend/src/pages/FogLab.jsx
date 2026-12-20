// Fog Lab (drive the scenario yourself) and Judge Mode (a fixed story, one step at a time).
// Both are simulations: six trains, one shared paused clock, nothing moves until you act.
import { useState } from "react";
import { Link } from "react-router-dom";
import { Ban, ChevronRight, CloudFog, FastForward, Gavel, Pencil, Play, RotateCcw, Timer, TrainFront } from "lucide-react";
import { useAuth } from "../auth";
import { hhmm, usePoll } from "../lib";
import { Card, ErrorNote, Eyebrow, Layout, Skeleton, Spinner } from "../components/ui";
import { ComparePanel, FogChip, RiskChip, pct } from "../components/fog";
import { JourneyOverview } from "./JourneyPage";

function useScenario(kind) {
  const { call } = useAuth();
  return usePoll(() => call(`/api/fog/scenarios/current?kind=${kind}`), [kind], 30000);
}

function Start({ kind, onStarted, again = false }) {
  const { call } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function start() {
    setBusy(true);
    setError(null);
    try {
      onStarted(await call(`/api/fog/scenarios?kind=${kind}`, { method: "POST" }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <ErrorNote error={error} />
      <button onClick={start} disabled={busy}
        className="mt-3 flex h-12 items-center gap-2 rounded-xl bg-rail px-5 text-base font-semibold text-white disabled:opacity-60">
        {busy ? <Spinner className="h-5 w-5" /> : kind === "JUDGE" ? <Play className="h-5 w-5" aria-hidden /> : <RotateCcw className="h-5 w-5" aria-hidden />}
        {kind === "JUDGE" ? (again ? "Restart the story" : "Start the story") : "Start a new scenario"}
      </button>
    </>
  );
}

// ───────────── Judge Mode ─────────────
export function JudgeMode() {
  const { call } = useAuth();
  const s = useScenario("JUDGE");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const data = s.data;
  const sc = data?.scenario;

  async function next() {
    setBusy(true);
    setError(null);
    try {
      const out = await call(`/api/fog/judge/${sc.id}/next`, { method: "POST" });
      s.setData({ scenario: out.scenario, view: out.view, compare: out.compare });
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  const log = (sc?.log || []).filter((e) => e.step !== undefined);
  const last = log.at(-1);
  const done = sc && sc.step >= sc.judge_steps;
  return (
    <Layout wide>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-rail"><Gavel className="h-5 w-5" aria-hidden /><Eyebrow>Judge Mode · simulation</Eyebrow></div>
          <h1 className="font-display text-3xl font-bold uppercase tracking-tight text-rail sm:text-4xl">Delhi → Nagpur → Gondia, in winter fog</h1>
          <p className="max-w-2xl text-sm text-slate-600">
            One passenger changes trains at Nagpur. Press <b>Next</b> to play each moment; RailPulse re-assesses the
            connection with the real engine. Trains marked "(sim)" are fictional.
          </p>
        </div>
        {sc && <Start kind="JUDGE" again onStarted={(d) => s.setData(d)} />}
      </div>
      <ErrorNote error={error || s.error} />
      {s.loading && !data ? <Skeleton rows={4} /> : !sc ? (
        <Card className="mt-4">
          <p className="text-slate-700">Eight moments, about three minutes. You'll see risk rise in fog, a missing report switch on
            Fog Mode, the advice change from "wait" to "act", Plan B with a decision time, and the outcome confirmed
            by real reports, side by side with a timetable-only app and a basic delay tracker.</p>
          <Start kind="JUDGE" onStarted={(d) => s.setData(d)} />
        </Card>
      ) : (
        <div className="mt-4 grid gap-5 lg:grid-cols-[1fr_340px]">
          <div className="space-y-4">
            {last && (
              <Card className="border-2 border-board bg-[#fffbea]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Eyebrow>Moment {last.step + 1} of {sc.judge_steps} · {hhmm(last.at)}</Eyebrow>
                  {last.fog_mode && <FogChip />}
                </div>
                <h2 className="mt-1 text-xl font-bold">{last.title}</h2>
                <p className="text-sm text-slate-700">{last.text}</p>
                {last.did?.length > 0 && <ul className="mt-1 text-xs text-slate-500">{last.did.map((d) => <li key={d}>• {d}</li>)}</ul>}
                {last.alerts?.filter((a) => a.push).length > 0 && (
                  <div className="mt-2 rounded-lg bg-white px-3 py-2 text-sm shadow-card">
                    <b>Notification sent:</b> {last.alerts.filter((a) => a.push).map((a) => a.title).join(" · ")}
                  </div>
                )}
                <button onClick={next} disabled={busy || done}
                  className="mt-3 flex h-11 items-center gap-2 rounded-xl bg-rail px-5 font-semibold text-white disabled:opacity-50">
                  {busy ? <Spinner className="h-5 w-5" /> : <ChevronRight className="h-5 w-5" aria-hidden />}
                  {done ? "Story finished" : "Next moment"}
                </button>
              </Card>
            )}
            {data.view && <JourneyOverview v={data.view} />}
          </div>
          <aside className="space-y-4">
            <ComparePanel compare={data.compare} />
            <Card>
              <Eyebrow>Story so far</Eyebrow>
              <ol className="mt-2 space-y-2">
                {log.map((e) => (
                  <li key={e.step} className="text-sm">
                    <div className="text-xs text-slate-500">{hhmm(e.at)} · {e.title}</div>
                    <div className="flex flex-wrap items-center gap-1.5"><RiskChip level={e.risk_level} /><b>{pct(e.p_miss)}</b>
                      {e.fog_mode && <FogChip />}<span className="text-xs text-slate-500">confidence {e.data_confidence}</span></div>
                  </li>
                ))}
              </ol>
            </Card>
            <Link to="/fog/evidence" className="block text-sm font-semibold text-rail underline">How do the three approaches compare over 120 scenarios?</Link>
          </aside>
        </div>
      )}
    </Layout>
  );
}

// ───────────── Fog Lab ─────────────
export function FogLab() {
  const { call } = useAuth();
  const s = useScenario("LAB");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [delta, setDelta] = useState(10);
  const [minutes, setMinutes] = useState(30);
  const [target, setTarget] = useState("");
  const data = s.data;
  const sc = data?.scenario;

  async function act(action, params = {}) {
    setBusy(true);
    setError(null);
    try {
      const out = await call(`/api/fog/scenarios/${sc.id}/act`, { method: "POST", body: { action, params } });
      s.setData({ scenario: out.scenario, view: out.view });
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  const conns = (sc?.runs || []).filter((r) => r.role !== "TRAIN_1");
  const runId = Number(target) || data?.view?.t2?.run_id;
  const btn = "flex h-10 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold hover:border-rail disabled:opacity-50";
  return (
    <Layout wide>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Eyebrow>Fog Lab · simulation</Eyebrow>
          <h1 className="font-display text-3xl font-bold uppercase tracking-tight text-rail">Drive the trains yourself</h1>
          <p className="max-w-2xl text-sm text-slate-600">All six trains share one paused clock. Every report goes through the same checks a real crew's would.</p>
        </div>
        <Start kind="LAB" onStarted={(d) => s.setData(d)} />
      </div>
      <ErrorNote error={error || s.error} />
      {s.loading && !data ? <Skeleton rows={4} /> : !sc ? (
        <Card className="mt-4 text-slate-700">No scenario yet. Start one above.</Card>
      ) : (
        <div className="mt-4 grid gap-5 lg:grid-cols-[340px_1fr]">
          <aside className="space-y-4">
            <Card>
              <Eyebrow>Scenario clock</Eyebrow>
              <div className="font-display text-4xl font-bold tabular-nums">{hhmm(sc.now)}</div>
              <div className="text-xs text-slate-500">paused · fog {sc.fog_intensity.toFixed(1)} over {sc.fog_region.join(", ")}</div>
            </Card>
            <Card className="space-y-3">
              <Eyebrow>Train 1 (09801)</Eyebrow>
              <label className="block text-sm">Next report vs forecast: <b>{delta > 0 ? `+${delta}` : delta} min</b>
                <input type="range" min="-10" max="90" value={delta} onChange={(e) => setDelta(Number(e.target.value))} className="w-full" /></label>
              <button disabled={busy} className={`${btn} w-full`} onClick={() => act("report_next", { delay: delta })}><TrainFront className="h-4 w-4" aria-hidden />Report next station</button>
              <button disabled={busy} className={`${btn} w-full`} onClick={() => act("correct", { minutes: 10 })}><Pencil className="h-4 w-4" aria-hidden />Correct last report (+10 min)</button>
              <label className="block text-sm">Go silent for <b>{minutes} min</b>
                <input type="range" min="5" max="180" step="5" value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} className="w-full" /></label>
              <button disabled={busy} className={`${btn} w-full`} onClick={() => act("advance", { minutes })}><FastForward className="h-4 w-4" aria-hidden />Move the clock, no reports</button>
            </Card>
            <Card className="space-y-3">
              <Eyebrow>Fog</Eyebrow>
              <div className="grid grid-cols-3 gap-2">
                {[["Clear", 0], ["Patchy", 0.5], ["Dense", 1]].map(([l, x]) => (
                  <button key={l} disabled={busy} className={`${btn} ${sc.fog_intensity === x ? "border-rail bg-rail-soft" : ""}`} onClick={() => act("fog", { intensity: x })}><CloudFog className="h-4 w-4" aria-hidden />{l}</button>
                ))}
              </div>
            </Card>
            <Card className="space-y-3">
              <Eyebrow>Connecting trains</Eyebrow>
              <select value={target} onChange={(e) => setTarget(e.target.value)} className="h-10 w-full rounded-lg border border-slate-300 px-2 text-sm">
                <option value="">Your current connection</option>
                {conns.map((r) => <option key={r.run_id} value={r.run_id}>{r.number} {r.name}{r.status === "CANCELLED" ? " (cancelled)" : ""}</option>)}
              </select>
              <div className="grid grid-cols-2 gap-2">
                <button disabled={busy} className={btn} onClick={() => act("delay", { run_id: runId, minutes: 15 })}><Timer className="h-4 w-4" aria-hidden />+15 min late</button>
                <button disabled={busy} className={btn} onClick={() => act("cancel", { run_id: runId })}><Ban className="h-4 w-4" aria-hidden />Cancel</button>
              </div>
            </Card>
            <Card>
              <Eyebrow>At Nagpur</Eyebrow>
              <ul className="mt-2 space-y-1 text-sm">
                {sc.runs.map((r) => (
                  <li key={r.run_id} className="flex justify-between gap-2">
                    <span className={r.status === "CANCELLED" ? "line-through text-slate-400" : ""}>{r.number} {r.role === "TRAIN_1" ? "arrives" : "leaves"}</span>
                    <span className="tabular-nums">{hhmm(r.at_interchange)} <span className="text-xs text-slate-400">({hhmm(r.scheduled)})</span></span>
                  </li>
                ))}
              </ul>
            </Card>
            <Card>
              <Eyebrow>What you did</Eyebrow>
              <ol className="mt-2 space-y-1 text-xs text-slate-600">{[...sc.log].reverse().slice(0, 12).map((e, i) => <li key={i}>{hhmm(e.at)} · {e.title}</li>)}</ol>
            </Card>
          </aside>
          <div>{data.view ? <JourneyOverview v={data.view} /> : <Skeleton rows={4} />}
            {data.view && <Link to={`/journeys/${data.view.id}`} className="mt-3 inline-block text-sm font-semibold text-rail underline">Open the full journey (Plan B, timeline, settings)</Link>}
          </div>
        </div>
      )}
    </Layout>
  );
}
