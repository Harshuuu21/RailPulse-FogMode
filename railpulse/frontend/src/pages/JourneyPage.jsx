// One protected journey: what to do now, why, how sure we are, Plan B, and what happened so far.
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Bell, BellOff, History, LayoutDashboard, Link2, MessageSquare, Repeat, Settings2, Square } from "lucide-react";
import AlertContacts from "../components/AlertContacts";
import { useAuth } from "../auth";
import { hhmm, usePoll } from "../lib";
import { BackLink, Card, ErrorNote, Eyebrow, Layout, Skeleton, Tabs, Toast } from "../components/ui";
import {
  Assumptions, ConnectionWindow, DecisionHero, FogScoreCard, PlanBList, STATUS, Timeline, TrainsCard, WaitOrAct,
} from "../components/fog";

export function useJourney(id, every = 10000) {
  const { call } = useAuth();
  return usePoll(() => call(`/api/journeys/${id}`), [id], every);
}

export function JourneyOverview({ v, onSwitch, busy }) {
  return (
    <div className="space-y-4">
      <DecisionHero v={v} />
      <div className="grid gap-4 lg:grid-cols-2">
        <WaitOrAct v={v} />
        <FogScoreCard v={v} compact />
      </div>
      <ConnectionWindow v={v} />
      <TrainsCard v={v} />
      {v.plan_b.recommended_id && (
        <Card>
          <Eyebrow>Plan B</Eyebrow>
          {(() => {
            const o = v.plan_b.options.find((x) => x.run_id === v.plan_b.recommended_id);
            return o && (
              <div className="mt-1 flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-slate-700"><b>{o.number} {o.name}</b> · leaves ≈ {hhmm(o.dep_p50)} · {Math.round((o.p_success || 0) * 100)}% chance you make it · home ≈ {hhmm(o.home_p50)}</p>
                {onSwitch && <button disabled={busy} onClick={() => onSwitch(o)} className="flex h-9 items-center gap-1.5 rounded-lg bg-rail px-3 text-sm font-semibold text-white disabled:opacity-50"><Repeat className="h-4 w-4" aria-hidden />I'll take this one</button>}
              </div>
            );
          })()}
        </Card>
      )}
      <Assumptions v={v} />
    </div>
  );
}

export default function JourneyPage() {
  const { id } = useParams();
  const { call } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState("overview");
  const j = useJourney(id);
  const tl = usePoll(() => (tab === "timeline" ? call(`/api/journeys/${id}/timeline`) : Promise.resolve(null)), [id, tab], 15000);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [toast, setToast] = useState(null);
  const [share, setShare] = useState(null);
  const v = j.data;

  async function run(fn, msg) {
    setBusy(true);
    setError(null);
    try {
      const out = await fn();
      if (out && out.id) j.setData(out);
      if (msg) { setToast(msg); setTimeout(() => setToast(null), 3000); }
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  const control = (a, msg) => run(() => call(`/api/journeys/${id}/${a}`, { method: "POST" }), msg);
  const onSwitch = (o) => run(() => call(`/api/journeys/${id}/switch`, { method: "POST", body: { run_id: o.run_id } }),
    `Now protecting ${o.number}.`);

  return (
    <Layout wide>
      <BackLink to="/fog">Fog Mode</BackLink>
      {j.loading && !v ? <Skeleton rows={4} /> : !v ? <ErrorNote error={j.error} /> : (
        <>
          <div className="mb-4 mt-2 flex flex-wrap items-end justify-between gap-3">
            <div>
              <h1 className="font-display text-3xl font-bold uppercase tracking-tight text-rail">{v.label}</h1>
              <p className="text-sm text-slate-600">
                {STATUS[v.journey_status]} · journey time {hhmm(v.now)} · to {v.destination.name}
                {v.scenario && <span className="ml-2 rounded bg-board px-1.5 py-0.5 text-[11px] font-bold text-black">SIMULATION</span>}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {v.journey_status === "MONITORING" && <Btn onClick={() => control("pause", "Paused: no notifications, still tracking.")} busy={busy} Icon={BellOff}>Pause alerts</Btn>}
              {v.journey_status === "PAUSED" && <Btn onClick={() => control("resume", "Notifications back on.")} busy={busy} Icon={Bell}>Resume alerts</Btn>}
              {["MONITORING", "PAUSED"].includes(v.journey_status) && <Btn onClick={() => control("stop", "Stopped monitoring.")} busy={busy} Icon={Square}>Stop</Btn>}
              <Btn busy={busy} Icon={Link2} onClick={() => run(async () => {
                const s = await call(`/api/journeys/${id}/share`, { method: "POST" });
                setShare(`${window.location.origin}/s/${s.token}`);
              })}>Share with family</Btn>
            </div>
          </div>
          <ErrorNote error={error || j.error} />
          {share && (
            <Card className="mb-4 bg-rail-soft">
              <p className="text-sm font-semibold">Read-only link (24 h). Anyone with it sees the trains and the risk, nothing else.</p>
              <div className="mt-2 flex gap-2">
                <code className="min-w-0 flex-1 truncate rounded-lg bg-white px-2 py-1.5 text-xs">{share}</code>
                <button onClick={() => navigator.clipboard?.writeText(share)} className="h-8 rounded-lg bg-rail px-3 text-xs font-semibold text-white">Copy</button>
                <button onClick={() => run(async () => { await call(`/api/journeys/${id}/share`, { method: "DELETE" }); setShare(null); }, "Link revoked.")}
                  className="h-8 rounded-lg border border-rail px-3 text-xs font-semibold text-rail">Revoke</button>
              </div>
            </Card>
          )}
          <Tabs className="mb-4" value={tab} onChange={setTab} tabs={[
            ["overview", "Overview", LayoutDashboard], ["planb", "Plan B", Repeat], ["trust", "Fog Score", Settings2],
            ["timeline", "Timeline", History], ["alerts", "SMS & email", MessageSquare], ["settings", "My transfer", Settings2]]} />
          {tab === "overview" && <JourneyOverview v={v} onSwitch={onSwitch} busy={busy} />}
          {tab === "planb" && <PlanBList v={v} onSwitch={onSwitch} busy={busy} />}
          {tab === "trust" && <FogScoreCard v={v} />}
          {tab === "timeline" && (tl.data ? <Card><Timeline items={tl.data.items} /></Card> : <Skeleton rows={4} />)}
          {tab === "alerts" && <AlertContacts journeyId={id} />}
          {tab === "settings" && <TransferSettings v={v} onSaved={(out) => { j.setData(out); setToast("Saved and recalculated."); setTimeout(() => setToast(null), 2500); }} />}
          <button onClick={() => navigate("/alerts")} className="mt-6 text-sm font-semibold text-rail underline">All notifications</button>
        </>
      )}
      {toast && <Toast>{toast}</Toast>}
    </Layout>
  );
}

function Btn({ children, onClick, busy, Icon }) {
  return (
    <button disabled={busy} onClick={onClick}
      className="flex h-9 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-ink hover:border-rail disabled:opacity-50">
      <Icon className="h-4 w-4" aria-hidden />{children}
    </button>
  );
}

function TransferSettings({ v, onSaved }) {
  const { call } = useAuth();
  const s = v.settings;
  const [form, setForm] = useState({
    arr_platform: s.arr_platform || "", dep_platform: s.dep_platform || "", transfer_preset: s.transfer_preset,
    walking_min: s.walking_min ?? "", buffer_min: s.buffer_min,
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = { arr_platform: form.arr_platform, dep_platform: form.dep_platform, transfer_preset: form.transfer_preset,
        buffer_min: Number(form.buffer_min) };
      if (form.walking_min === "") body.clear_walking = true; else body.walking_min = Number(form.walking_min);
      onSaved(await call(`/api/journeys/${v.id}`, { method: "PATCH", body }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  const input = "h-10 w-full rounded-lg border border-slate-300 px-3 outline-none focus:border-rail";
  return (
    <Card>
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <label className="text-sm font-medium">Train 1 arrives on platform<input className={input} value={form.arr_platform} onChange={set("arr_platform")} placeholder="unknown" maxLength={8} /></label>
        <label className="text-sm font-medium">Train 2 leaves from platform<input className={input} value={form.dep_platform} onChange={set("dep_platform")} placeholder="unknown" maxLength={8} /></label>
        <label className="text-sm font-medium">Travelling
          <select className={input} value={form.transfer_preset} onChange={set("transfer_preset")}>
            {Object.entries(v.presets).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </label>
        <label className="text-sm font-medium">My own change time (min, optional)<input type="number" min="1" max="90" className={input} value={form.walking_min} onChange={set("walking_min")} placeholder="use the station estimate" /></label>
        <label className="text-sm font-medium">Extra safety buffer (min)<input type="number" min="0" max="120" className={input} value={form.buffer_min} onChange={set("buffer_min")} /></label>
        <div className="text-sm text-slate-600 sm:col-span-2">
          <b>Current estimate:</b> {v.transfer.explanation}
        </div>
        <ErrorNote error={error} />
        <button disabled={busy} className="h-11 rounded-xl bg-rail font-semibold text-white disabled:opacity-50 sm:col-span-2">Save and recalculate</button>
      </form>
    </Card>
  );
}
