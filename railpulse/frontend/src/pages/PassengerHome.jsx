import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bot, Calculator, ChevronRight, FlaskConical, MapPin, Search, Sigma, Smartphone, TrainFront } from "lucide-react";
import { useAuth } from "../auth";
import { usePoll } from "../lib";
import { HINDI } from "../stations";
import { Card, DelayAt, ErrorNote, Eyebrow, Layout, LiveBadge, RouteStrip, Skeleton, TrainPlate } from "../components/ui";

const POPULAR = ["NDLS", "NGP", "AGC", "CSMT", "HWH", "VGLJ"];

export default function PassengerHome() {
  const { call } = useAuth();
  const [q, setQ] = useState("");
  const [stations, setStations] = useState([]);
  const runs = usePoll(() => call(`/api/runs?q=${encodeURIComponent(q)}`), [q], 10000);

  useEffect(() => {
    const id = setTimeout(() => {
      call(`/api/stations?q=${encodeURIComponent(q)}`).then(setStations).catch(() => setStations([]));
    }, 200);
    return () => clearTimeout(id);
  }, [q, call]);

  const shownStations = q ? stations : POPULAR.map((c) => stations.find((s) => s.code === c)).filter(Boolean);

  return (
    <Layout>
      <section className="mb-7">
        <h1 className="font-display text-4xl font-bold uppercase leading-none tracking-tight text-rail sm:text-5xl">
          When will my train really arrive?
        </h1>
        <p className="mt-2 max-w-xl text-slate-600">
          Times reported by the crew on board and recalculated for every station ahead. No account, no app to install.
        </p>
        <p className="mt-2 max-w-xl rounded-xl bg-rail-soft px-3 py-2 text-sm text-slate-700">
          Reviewing RailPulse? The <Link to="/demo" className="font-semibold text-rail underline underline-offset-2">Demo</Link> has a
          2-minute guided walkthrough, simulated crews and the test lab.
        </p>
        <label className="relative mt-5 block">
          <span className="sr-only">Search trains or stations</span>
          <Search className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400" aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} type="search"
            placeholder="Train number, name or station"
            className="h-14 w-full rounded-2xl border border-slate-300 bg-white pl-12 pr-4 text-base shadow-card outline-none transition focus:border-rail focus:ring-4 focus:ring-rail/10" />
        </label>
      </section>

      <div className="mb-3 flex items-center justify-between">
        <Eyebrow>{q ? "Matching trains" : "Running now"}</Eyebrow>
        <LiveBadge />
      </div>
      <ErrorNote error={runs.error} />
      {runs.loading && !runs.data ? <Skeleton rows={3} /> : (
        <div className="space-y-3">
          {(runs.data || []).map((r) => (
            <Link key={r.id} to={r.autopilot && !r.autopilot.done ? `/train/${r.id}?demo=1` : `/train/${r.id}`} className="group block">
              <Card className="transition group-hover:border-rail/40 group-hover:shadow-lift">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <TrainPlate number={r.train.number} />
                      <span className="text-lg font-semibold leading-tight">{r.train.name}</span>
                    </div>
                    <div className="mt-1 text-sm text-slate-500">{r.from} → {r.to}</div>
                    {r.autopilot && !r.autopilot.done && (
                      <div className="mt-1.5 inline-flex items-center gap-1 rounded-md bg-rail-soft px-1.5 py-0.5 text-[11px] font-semibold text-rail">
                        <Bot className="h-3 w-3" aria-hidden />{r.clock?.speed ? `Demo: simulated crew · 1 min = ${r.clock.speed / 60} h` : "Demo: simulated crew · plays when you open it"}
                      </div>
                    )}
                  </div>
                  <DelayAt min={r.delay_min} at={r.delay_at} />
                </div>
                <RouteStrip strip={r.strip} className="mt-4" />
                <div className="mt-2 flex items-center justify-between gap-2 border-t border-slate-100 pt-3 text-sm">
                  <span className="flex min-w-0 items-center gap-1.5 font-medium text-ink">
                    <TrainFront className="h-4 w-4 shrink-0 text-rail" aria-hidden /><span className="truncate">{r.position}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-0.5 font-semibold text-rail">Times <ChevronRight className="h-4 w-4 transition group-hover:translate-x-0.5" aria-hidden /></span>
                </div>
              </Card>
            </Link>
          ))}
          {runs.data?.length === 0 && <Card className="text-center text-slate-600">No trains match “{q}”. Try a train number like 12722.</Card>}
        </div>
      )}

      <Eyebrow className="mb-3 mt-9">{q ? "Matching stations" : "Station boards"}</Eyebrow>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {shownStations.map((s) => (
          <Link key={s.code} to={`/station/${s.code}`}
            className="group flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 shadow-card transition hover:border-rail/40">
            <span className="min-w-0">
              {HINDI[s.code] && <span lang="hi" className="block truncate font-deva text-xs text-slate-500">{HINDI[s.code]}</span>}
              <span className="block truncate font-semibold">{s.name}</span>
            </span>
            <span className="shrink-0 rounded bg-board px-1.5 font-display text-sm font-bold tracking-wider text-black ring-1 ring-black/70">{s.code}</span>
          </Link>
        ))}
        {q && shownStations.length === 0 && <p className="col-span-full text-sm text-slate-500">No station matches “{q}”.</p>}
      </div>

      <section className="mt-10 rounded-2xl bg-rail p-5 text-white sm:p-6" aria-label="How RailPulse knows">
        <div className="mb-4 flex flex-wrap gap-2">
          <Link to="/how" className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-board px-3 text-sm font-semibold text-black"><Sigma className="h-4 w-4" aria-hidden />The maths, live</Link>
          <Link to="/lab" className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-white/10 px-3 text-sm font-semibold text-white hover:bg-white/20"><FlaskConical className="h-4 w-4" aria-hidden />Test every case</Link>
        </div>
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-board">How RailPulse knows</div>
        <ol className="mt-4 grid grid-cols-1 gap-5 sm:grid-cols-3">
          {[
            [Smartphone, "The crew reports", "The train manager taps “Arrived” or “Departed”, or gives an estimate with a reason."],
            [Calculator, "Every station is recalculated", "Delays carry forward, minus the spare minutes late trains really win back on each section, learned from past journeys."],
            [MapPin, "You see your station", "Pick where you get off. Every change shows who made it, when and why."],
          ].map(([Icon, title, text], i) => (
            <li key={title} className="flex gap-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/10 font-display text-lg font-bold text-board">{i + 1}</span>
              <span>
                <span className="flex items-center gap-1.5 font-semibold"><Icon className="h-4 w-4 text-white/70" aria-hidden />{title}</span>
                <span className="mt-0.5 block text-sm text-white/75">{text}</span>
              </span>
            </li>
          ))}
        </ol>
      </section>
    </Layout>
  );
}
