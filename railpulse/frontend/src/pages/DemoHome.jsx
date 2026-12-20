// The Demo: kept apart from the crew app. Each card says exactly what to do, so nobody presses Play and
// wonders whether to sit and watch or to tap something.
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRight, Bot, FlaskConical, PlayCircle, RotateCcw, Sigma } from "lucide-react";
import { useAuth } from "../auth";
import { usePoll } from "../lib";
import { Card, ErrorNote, Eyebrow, Layout } from "../components/ui";

const MANAGER = "op.dakshin@railpulse.demo";
const PASSWORD = "railpulse123";
const WALKTHROUGH = [
  "Report Agra 30 minutes late",
  "Watch every station ahead change",
  "Leave Agra",
  "Check the next station",
  "Fix a mistake",
  "See who changed what",
  "See what passengers see",
];
const CREWS = [
  { number: "12105", text: "Late start, a signal failure the crew warns about, a typo fixed. 1 minute = 2 hours." },
  { number: "12859", text: "31-hour journey: a crew estimate becomes impossible and needs review. 1 minute = 4 hours." },
];

export default function DemoHome() {
  const { call, user, login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const runs = usePoll(() => call("/api/runs"), [], 30000);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const autoStarted = useRef(false);
  const [resetting, setResetting] = useState(false);
  const [resetDone, setResetDone] = useState(false);

  async function resetAll() {
    if (!window.confirm("Start every journey again, including the loco pilot app's? Old journeys are archived, never deleted.")) return;
    setResetting(true);
    setError(null);
    try {
      await call("/api/sandbox/reset", { method: "POST" });
      await runs.reload();
      setResetDone(true);
    } catch (e) {
      setError(e);
    } finally {
      setResetting(false);
    }
  }

  // The walkthrough needs someone allowed to report for 12722: its train manager or the admin.
  async function startWalkthrough() {
    setBusy(true);
    setError(null);
    try {
      if (!(user?.role === "ADMIN" || user?.email === MANAGER)) await login(MANAGER, PASSWORD);
      const { run_id } = await call("/api/guide", { method: "POST" });
      navigate(`/demo/run/${run_id}`, { replace: params.has("start") });
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }

  // "Guided demo" on the login page lands here with ?start=1: go straight into step 1.
  useEffect(() => {
    if (params.has("start") && !autoStarted.current) {
      autoStarted.current = true;
      startWalkthrough();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const runOf = (number) => (runs.data || []).find((r) => r.train.number === number);
  return (
    <Layout>
      <Eyebrow>Demo · separate from the crew app</Eyebrow>
      <h1 className="mt-1 font-display text-4xl font-bold uppercase leading-none tracking-tight text-rail sm:text-5xl">See RailPulse work</h1>
      <p className="mt-2 text-slate-600">
        A private practice copy just for you. The crew app (<b>My train</b>) has none of these demo controls: it is only what a train
        manager needs to run the journey.
      </p>

      <Card className="mt-6 border-2 border-board bg-[#fffbea]">
        <div className="flex items-start gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-board text-black"><PlayCircle className="h-6 w-6" aria-hidden /></span>
          <div className="min-w-0">
            <div className="text-[11px] font-bold uppercase tracking-[0.14em] text-[#7a5b00]">Start here · about 2 minutes</div>
            <h2 className="font-display text-2xl font-bold uppercase leading-tight tracking-tight">Guided walkthrough</h2>
            <p className="mt-1 text-sm text-slate-700">
              You are the train manager of 12722 Dakshin Express. One instruction at a time, and the button to tap glows yellow.
              Nothing moves by itself, so you never wait.
            </p>
          </div>
        </div>
        <ol className="mt-4 grid gap-1.5 text-sm">
          {WALKTHROUGH.map((t, i) => (
            <li key={t} className="flex items-center gap-2">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink text-xs font-bold text-board">{i + 1}</span>{t}
            </li>
          ))}
        </ol>
        <ErrorNote error={error} />
        <button disabled={busy} onClick={startWalkthrough}
          className="mt-4 flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-rail font-semibold text-white shadow-lift transition hover:bg-rail-deep disabled:opacity-60">
          {busy ? "Preparing a fresh journey…" : <>Start the walkthrough <ArrowRight className="h-5 w-5" aria-hidden /></>}
        </button>
        <p className="mt-2 text-center text-xs text-slate-600">Starts on a fresh journey every time; the crew app's own journey is not touched.</p>
      </Card>

      <h2 className="mt-10 font-display text-2xl font-bold uppercase tracking-tight text-rail">Then, if you have time</h2>

      <Card className="mt-3">
        <div className="flex items-center gap-2 font-semibold"><Bot className="h-5 w-5 text-rail" aria-hidden />Watch a simulated crew</div>
        <p className="mt-1 text-sm text-slate-600">
          <b>Nothing to tap here.</b> A simulated crew reports the whole journey by itself. Open a train and just watch: it starts
          playing on its own, and the times and the changes list update as the crew reports. Pause or Restart it on the journey clock.
        </p>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {CREWS.map((c) => {
            const r = runOf(c.number);
            return (
              <Link key={c.number} to={r ? `/train/${r.id}?demo=1` : "#"} aria-disabled={!r}
                className={`group rounded-xl border border-slate-200 p-3 transition hover:border-rail hover:bg-rail-soft ${r ? "" : "pointer-events-none opacity-60"}`}>
                <div className="flex items-center justify-between gap-2 text-sm font-semibold">
                  <span>{c.number} {r?.train.name || ""}</span><ArrowRight className="h-4 w-4 text-rail transition group-hover:translate-x-0.5" aria-hidden />
                </div>
                <div className="mt-0.5 text-xs text-slate-600">{c.text}</div>
              </Link>
            );
          })}
        </div>
      </Card>

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <Link to="/lab" className="group">
          <Card className="h-full transition group-hover:border-rail/40 group-hover:shadow-lift">
            <div className="flex items-center gap-2 font-semibold"><FlaskConical className="h-5 w-5 text-rail" aria-hidden />Test lab</div>
            <p className="mt-1 text-sm text-slate-600">23 tricky cases (catch-up, impossible estimates, typos, missed reports). Press <b>Run every case</b>: each one is checked automatically.</p>
          </Card>
        </Link>
        <Link to="/how" className="group">
          <Card className="h-full transition group-hover:border-rail/40 group-hover:shadow-lift">
            <div className="flex items-center gap-2 font-semibold"><Sigma className="h-5 w-5 text-rail" aria-hidden />How it works</div>
            <p className="mt-1 text-sm text-slate-600">The rule in one line, a what-if calculator, the figures learned from past journeys, and how accurate it is.</p>
          </Card>
        </Link>
      </div>
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-dashed border-slate-300 p-4 text-sm text-slate-600">
        <p className="max-w-md">
          <b className="text-ink">Start everything again.</b> Fresh journeys for every train, including the loco pilot app's own practice
          journey (for example after you have driven it to the end). Old journeys are archived, never deleted.
        </p>
        <button onClick={resetAll} disabled={resetting}
          className="flex h-10 items-center gap-1.5 rounded-xl bg-ink px-4 font-semibold text-white transition hover:bg-black disabled:opacity-50">
          <RotateCcw className="h-4 w-4" aria-hidden />{resetting ? "Starting again…" : resetDone ? "Done · start again" : "Start every journey again"}
        </button>
      </div>
    </Layout>
  );
}
