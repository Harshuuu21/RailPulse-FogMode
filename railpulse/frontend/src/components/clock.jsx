// The journey clock (demo only). Real trains run on the real clock; in this demo each journey has its
// own clock so a 24-hour journey can be watched in minutes, paused, or moved to the next event.
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bot, FastForward, Gauge, Pause, Play, RotateCcw } from "lucide-react";
import { useAuth } from "../auth";
import { dayLabel, useJourneyNow } from "../lib";

const SPEEDS = [
  [1, "×1 real time"], [30, "×30 · 1 min = 30 min"], [60, "×60 · 1 min = 1 h"], [120, "×120 · 1 min = 2 h"],
  [240, "×240 · 1 min = 4 h"], [480, "×480 · 1 min = 8 h"],
];
const fmt = new Intl.DateTimeFormat("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });

export function speedText(clock) {
  if (!clock || clock.mode !== "SIM") return "Real clock";
  if (!clock.speed) return "Paused";
  const s = SPEEDS.find(([v]) => v === clock.speed);
  return s ? s[1] : `×${clock.speed}`;
}

export function JourneyClock({ v, onView, operatorPath = false }) {
  const { call } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const now = useJourneyNow(v.clock);
  if (!v.clock || v.clock.mode !== "SIM") return null;
  const archived = v.status === "ARCHIVED";
  const paused = !v.clock.speed;
  const ap = v.autopilot;

  async function act(body) {
    setBusy(true);
    setError(null);
    try {
      onView?.(await call(`/api/runs/${v.id}/clock`, { method: "POST", body }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function restart() {
    setBusy(true);
    try {
      const { run_id } = await call(`/api/runs/${v.id}/restart`, { method: "POST" });
      navigate(operatorPath ? `/demo/run/${run_id}` : `/train/${run_id}${window.location.search}`);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const btn = "flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-sm font-semibold transition disabled:opacity-50";
  return (
    <div className="mt-4 rounded-2xl bg-black/25 p-2.5 ring-1 ring-white/10 sm:p-3" aria-label="Journey clock (demo control)">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-white/55">Journey clock · demo control</div>
          <div className="flex items-baseline gap-2">
            <span className="time text-2xl font-bold leading-none text-board tabular-nums sm:text-3xl">{now ? fmt.format(new Date(now)) : "--:--"}</span>
            {now && dayLabel(now) && <span className="text-xs text-white/60">{dayLabel(now)}</span>}
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${paused ? "bg-white/15 text-white" : "bg-board text-black"}`}>
              {paused ? "Paused" : speedText(v.clock)}
            </span>
          </div>
        </div>
        {!archived && (
          <div className="flex flex-wrap items-center gap-1.5">
            {paused ? (
              <button disabled={busy} onClick={() => act({ action: "play", speed: 120 })} className={`${btn} bg-board text-black hover:brightness-95`}>
                <Play className="h-4 w-4" aria-hidden /><span className="hidden min-[400px]:inline">Play</span>
              </button>
            ) : (
              <button disabled={busy} onClick={() => act({ action: "pause" })} className={`${btn} bg-white text-rail hover:bg-rail-soft`}>
                <Pause className="h-4 w-4" aria-hidden /><span className="hidden min-[400px]:inline">Pause</span>
              </button>
            )}
            <label className={`${btn} max-w-[7.25rem] bg-white/10 text-white sm:max-w-none`}>
              <Gauge className="h-4 w-4" aria-hidden /><span className="sr-only">Speed</span>
              <select value={v.clock.speed || 0} disabled={busy}
                onChange={(e) => act({ action: Number(e.target.value) ? "speed" : "pause", speed: Number(e.target.value) })}
                className="min-w-0 bg-transparent text-sm font-semibold outline-none [&>option]:text-black">
                <option value={0}>Paused</option>
                {SPEEDS.map(([s, t]) => <option key={s} value={s}>{t}</option>)}
              </select>
            </label>
            <button disabled={busy || v.state === "COMPLETED"} onClick={() => act({ action: "skip" })} className={`${btn} bg-white/10 text-white hover:bg-white/20`}
              title="Move the clock to just before the next thing that happens">
              <FastForward className="h-4 w-4" aria-hidden /><span>Next<span className="hidden sm:inline"> event</span></span>
            </button>
            <button disabled={busy} onClick={restart} className={`${btn} bg-white/10 text-white hover:bg-white/20`} title="Run this journey again from the start">
              <RotateCcw className="h-4 w-4" aria-hidden /><span className="hidden sm:inline">Restart</span>
            </button>
          </div>
        )}
      </div>
      {ap && (
        <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 border-t border-white/10 pt-2 text-xs text-white/75">
          <Bot className="h-4 w-4 text-board" aria-hidden />
          {ap.done
            ? <span>Simulated crew: journey fully reported ({ap.total} reports). Press Restart to watch it again.</span>
            : <span>A simulated crew is reporting this journey by itself: {ap.posted} of {ap.total} reports sent. {paused && "Press Play to let it run."}</span>}
        </div>
      )}
      {error && <div className="mt-2 text-xs text-red-200">{error.message}</div>}
    </div>
  );
}
