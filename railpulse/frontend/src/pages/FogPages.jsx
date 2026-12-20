// Fog Mode: home (my protected journeys), protect a connection, notification centre, and the family link.
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { BarChart3, Bell, ChevronRight, CloudFog, FlaskConical, Gavel, Plus, ShieldCheck, TrainFront } from "lucide-react";
import { useAuth } from "../auth";
import { API_BASE, hhmm, usePoll } from "../lib";
import { Card, ErrorNote, Eyebrow, Layout, Logo, Skeleton, TrainPlate } from "../components/ui";
import { FogChip, OUTCOME, RiskChip, STATUS, pct } from "../components/fog";

export function FogHome() {
  const { call } = useAuth();
  const list = usePoll(() => call("/api/journeys"), [], 15000);
  return (
    <Layout>
      <section className="mb-6">
        <div className="flex items-center gap-2 text-rail"><CloudFog className="h-6 w-6" aria-hidden /><Eyebrow>RailPulse Fog Mode</Eyebrow></div>
        <h1 className="mt-1 font-display text-4xl font-bold uppercase leading-none tracking-tight text-rail sm:text-5xl">Will I make my connection?</h1>
        <p className="mt-2 max-w-2xl text-slate-600">
          Two trains, one change. In winter fog, train updates arrive late or not at all. RailPulse watches both trains,
          says how sure it is, and tells you <b>when you need to decide</b>, and when it's better to wait for the next report.
        </p>
      </section>
      <div className="grid gap-3 sm:grid-cols-3">
        <Tile to="/fog/judge" Icon={Gavel} title="Judge Mode" text="A 3-minute fog story, step by step, against two simpler approaches." accent />
        <Tile to="/fog/lab" Icon={FlaskConical} title="Fog Lab" text="Drive the trains yourself: fog, silence, delays, cancellations." />
        <Tile to="/fog/plan" Icon={Plus} title="Protect a connection" text="Pick two of the trains running in your demo." />
      </div>
      <div className="mb-3 mt-8 flex items-center justify-between">
        <Eyebrow>My protected journeys</Eyebrow>
        <Link to="/fog/evidence" className="flex items-center gap-1 text-sm font-semibold text-rail"><BarChart3 className="h-4 w-4" aria-hidden />Evidence</Link>
      </div>
      <ErrorNote error={list.error} />
      {list.loading && !list.data ? <Skeleton rows={2} /> : (list.data || []).length === 0 ? (
        <Card className="text-sm text-slate-600">No journeys yet. Start with <Link to="/fog/judge" className="font-semibold text-rail underline">Judge Mode</Link>.</Card>
      ) : (
        <div className="space-y-3">
          {list.data.map((j) => {
            const out = OUTCOME[j.connection_outcome];
            return (
              <Link key={j.id} to={`/journeys/${j.id}`} className="group block">
                <Card className="transition group-hover:border-rail/40 group-hover:shadow-lift">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="font-semibold">{j.label}</div>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-sm">
                        <RiskChip level={j.risk_level} />
                        {j.fog_mode && <FogChip />}
                        <span className="text-slate-500">{STATUS[j.journey_status]}</span>
                        {out && <span className="text-xs font-semibold text-slate-600">· {out.text}</span>}
                        {j.unread > 0 && <span className="flex items-center gap-1 rounded-full bg-board px-2 text-xs font-bold text-black"><Bell className="h-3 w-3" aria-hidden />{j.unread}</span>}
                      </div>
                      {j.action_text && <p className="mt-2 text-sm text-slate-700">{j.action_text}</p>}
                    </div>
                    <div className="text-right">
                      <div className="text-xs text-slate-500">miss chance</div>
                      <div className="font-display text-3xl font-bold tabular-nums">{pct(j.p_miss)}</div>
                    </div>
                  </div>
                  <div className="mt-2 flex items-center justify-end text-sm font-semibold text-rail">Open <ChevronRight className="h-4 w-4 transition group-hover:translate-x-0.5" aria-hidden /></div>
                </Card>
              </Link>
            );
          })}
        </div>
      )}
      <p className="mt-6 text-xs text-slate-500">
        Probabilities come from a seeded simulation model using each train's past journeys. They are estimates, not
        validated real-world accuracy. The Fog Lab and Judge Mode trains marked "(sim)" are fictional.
      </p>
    </Layout>
  );
}

function Tile({ to, Icon, title, text, accent = false }) {
  return (
    <Link to={to} className={`group rounded-2xl p-4 shadow-card transition hover:shadow-lift ${accent ? "bg-rail text-white" : "border border-slate-200 bg-white"}`}>
      <Icon className={`h-6 w-6 ${accent ? "text-board" : "text-rail"}`} aria-hidden />
      <div className="mt-2 text-lg font-bold">{title}</div>
      <p className={`text-sm ${accent ? "text-white/80" : "text-slate-600"}`}>{text}</p>
    </Link>
  );
}

// ───────────── protect a connection ─────────────
export function FogPlan() {
  const { call } = useAuth();
  const navigate = useNavigate();
  const cands = usePoll(() => call("/api/journeys/candidates"), [], 60000);
  const [pick, setPick] = useState(null);
  const [form, setForm] = useState({ destination: "", arr_platform: "", dep_platform: "", transfer_preset: "LIGHT", buffer_min: 10 });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const presets = { LIGHT: "Travelling light", LUGGAGE: "With heavy luggage", ELDERLY: "With elderly passengers", WHEELCHAIR: "Wheelchair / step-free", CHILDREN: "With small children" };
  async function create(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const v = await call("/api/journeys", { method: "POST", body: {
        t1_run_id: pick.t1.run_id, t2_run_id: pick.t2.run_id, interchange: pick.interchange.code,
        destination: form.destination || pick.destinations.at(-1).code, arr_platform: form.arr_platform || null,
        dep_platform: form.dep_platform || null, transfer_preset: form.transfer_preset, buffer_min: Number(form.buffer_min) } });
      navigate(`/journeys/${v.id}`);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }
  const input = "h-10 w-full rounded-lg border border-slate-300 px-3 outline-none focus:border-rail";
  return (
    <Layout>
      <h1 className="font-display text-3xl font-bold uppercase tracking-tight text-rail">Protect a connection</h1>
      <p className="mt-1 text-sm text-slate-600">Connections between trains running in your demo (Train 2 leaves 10 min to 6 h after Train 1 is due).</p>
      <ErrorNote error={cands.error || error} />
      {cands.loading && !cands.data ? <Skeleton rows={3} /> : (
        <div className="mt-4 space-y-2">
          {(cands.data || []).length === 0 && <Card className="text-sm text-slate-600">No connections among the trains running right now. Try the <Link className="font-semibold text-rail underline" to="/fog/lab">Fog Lab</Link>.</Card>}
          {(cands.data || []).map((c, i) => (
            <button key={i} onClick={() => { setPick(c); setForm({ ...form, destination: c.destinations.at(-1).code }); }}
              className={`w-full rounded-2xl border bg-white p-3 text-left shadow-card ${pick === c ? "border-2 border-rail" : "border-slate-200 hover:border-rail/40"}`}>
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <TrainPlate number={c.t1.number} /> <span>due {hhmm(c.t1.arrives)}</span>
                <TrainFront className="h-4 w-4 text-slate-400" aria-hidden /> <b>{c.interchange.name}</b>
                <span className="text-slate-500">({c.scheduled_gap_min} min)</span>
                <TrainPlate number={c.t2.number} /> <span>leaves {hhmm(c.t2.leaves)}</span>
              </div>
            </button>
          ))}
        </div>
      )}
      {pick && (
        <Card className="mt-5">
          <form onSubmit={create} className="grid gap-4 sm:grid-cols-2">
            <label className="text-sm font-medium sm:col-span-2">Going to
              <select className={input} value={form.destination} onChange={set("destination")}>
                {pick.destinations.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
              </select>
            </label>
            <label className="text-sm font-medium">Arrival platform (if known)<input className={input} value={form.arr_platform} onChange={set("arr_platform")} maxLength={8} /></label>
            <label className="text-sm font-medium">Departure platform (if known)<input className={input} value={form.dep_platform} onChange={set("dep_platform")} maxLength={8} /></label>
            <label className="text-sm font-medium">Travelling
              <select className={input} value={form.transfer_preset} onChange={set("transfer_preset")}>
                {Object.entries(presets).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </label>
            <label className="text-sm font-medium">Extra safety buffer (min)<input type="number" min="0" max="120" className={input} value={form.buffer_min} onChange={set("buffer_min")} /></label>
            <button disabled={busy} className="flex h-11 items-center justify-center gap-2 rounded-xl bg-rail font-semibold text-white disabled:opacity-50 sm:col-span-2">
              <ShieldCheck className="h-5 w-5" aria-hidden />Protect this connection
            </button>
          </form>
        </Card>
      )}
    </Layout>
  );
}

// ───────────── notification centre ─────────────
const SEV = { CRITICAL: "border-l-stop", HIGH_RISK: "border-l-[#e8710a]", WARNING: "border-l-[#e0a000]", INFO: "border-l-rail", SUCCESS: "border-l-go" };

export function Alerts() {
  const { call } = useAuth();
  const [silent, setSilent] = useState(true);
  const a = usePoll(() => call(`/api/alerts?include_silent=${silent}`), [silent], 10000);
  async function readAll() {
    await call("/api/alerts/read-all", { method: "POST" });
    a.reload();
  }
  async function open(item) {
    if (!item.read) await call(`/api/alerts/${item.id}/read`, { method: "POST" }).catch(() => {});
  }
  return (
    <Layout>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="font-display text-3xl font-bold uppercase tracking-tight text-rail">Notifications</h1>
        <div className="flex items-center gap-3 text-sm">
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={silent} onChange={(e) => setSilent(e.target.checked)} />Show quiet updates</label>
          <button onClick={readAll} className="font-semibold text-rail underline">Mark all read</button>
        </div>
      </div>
      <p className="mt-1 text-sm text-slate-600">RailPulse notifies you when the advice changes, not every time a number moves. Quiet updates (fog on/off, confidence) are kept here without a notification.</p>
      <ErrorNote error={a.error} />
      {a.loading && !a.data ? <Skeleton rows={3} /> : (
        <div className="mt-4 space-y-2">
          {(a.data?.items || []).length === 0 && <Card className="text-sm text-slate-600">No notifications yet.</Card>}
          {(a.data?.items || []).map((it) => (
            <Link key={it.id} to={`/journeys/${it.journey_id}`} onClick={() => open(it)}
              className={`block rounded-xl border border-l-4 border-slate-200 bg-white p-3 shadow-card ${SEV[it.severity] || ""} ${it.read ? "opacity-70" : ""}`}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div className="font-semibold">{!it.read && it.push && <span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-rail" />}{it.title}</div>
                <div className="text-xs text-slate-500">{hhmm(it.journey_time)} · {it.journey}{!it.push && " · quiet"}</div>
              </div>
              <p className="mt-1 text-sm text-slate-700">{it.message}</p>
              {it.deliveries?.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {it.deliveries.map((d, i) => (
                    <span key={i} className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${d.status === "SENT" ? "bg-[#e7f6ec] text-go" : d.status === "FAILED" ? "bg-[#fdeaea] text-stop" : "bg-slate-100 text-slate-500"}`}>
                      {d.channel === "SMS" ? "SMS" : "Email"} {d.provider === "sns" ? d.status.toLowerCase() : d.status === "SENT" ? "logged" : d.status.toLowerCase()} · {d.to}{d.provider === "sns" ? " · Amazon SNS" : " · not sent (AWS not set up)"}
                    </span>
                  ))}
                </div>
              )}
            </Link>
          ))}
        </div>
      )}
    </Layout>
  );
}

// ───────────── family link (public, no sign-in) ─────────────
export function SharedJourney() {
  const { token } = useParams();
  const s = usePoll(() => fetch(`${API_BASE}/api/share/${token}`).then(async (r) => {
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "This link has expired or was revoked.");
    return d;
  }), [token], 20000);
  const v = s.data;
  const outcome = v && OUTCOME[v.connection_outcome];
  return (
    <div className="min-h-screen bg-paper">
      <header className="bg-rail text-white"><div className="mx-auto flex h-14 max-w-2xl items-center gap-2 px-4"><Logo /><b>RailPulse</b><span className="text-sm text-white/70">· shared journey (read-only)</span></div><div className="h-1 bg-board" /></header>
      <main className="mx-auto max-w-2xl space-y-4 px-4 py-6">
        {s.error && <ErrorNote error={s.error} />}
        {!v && !s.error && <Skeleton rows={3} />}
        {v && (
          <>
            <h1 className="font-display text-3xl font-bold uppercase text-rail">{v.label}</h1>
            <Card>
              <div className="flex flex-wrap items-center gap-2"><RiskChip level={v.risk_level} />{v.fog_mode && <FogChip />}
                {outcome && <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${outcome.tone}`}>{outcome.text}</span>}</div>
              <p className="mt-2 text-sm text-slate-700">{v.summary}</p>
              <div className="mt-3 grid grid-cols-2 gap-3 text-sm">
                <div><div className="text-xs text-slate-500">{v.t1.number} {v.t1.name}</div><b>arrives {v.interchange.name} ≈ {hhmm(v.t1.likely)}</b><div className="text-xs text-slate-500">{v.t1.position}</div></div>
                <div><div className="text-xs text-slate-500">{v.t2.number} {v.t2.name}</div><b>leaves ≈ {hhmm(v.t2.likely)}</b><div className="text-xs text-slate-500">{v.t2.position}</div></div>
                <div><div className="text-xs text-slate-500">Chance of missing the change</div><b>{pct(v.p_miss)}</b></div>
                <div><div className="text-xs text-slate-500">Home ({v.destination.name})</div><b>likely {hhmm(v.home_p50)}, 90% by {hhmm(v.home_p90)}</b></div>
              </div>
              {v.plan_b && <p className="mt-3 text-sm">Plan B if needed: <b>{v.plan_b.number} {v.plan_b.name}</b>, leaves ≈ {hhmm(v.plan_b.dep_p50)}.</p>}
            </Card>
            <p className="text-xs text-slate-500">Journey time {hhmm(v.now)} IST. {v.model_note}</p>
          </>
        )}
      </main>
    </div>
  );
}

export function useOnce(fn) {
  return useMemo(fn, []); // eslint-disable-line react-hooks/exhaustive-deps
}
