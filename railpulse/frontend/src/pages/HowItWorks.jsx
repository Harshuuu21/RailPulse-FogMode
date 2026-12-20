// How it works: the problem, the rule, a live calculator with the working, where the numbers come from,
// how accurate each method is, and why the history can be trusted. Everything here is computed live.
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  BookLock, Calculator, Database, FlaskConical, MapPinned, ShieldCheck, Smartphone, Sparkles, TrainFront,
} from "lucide-react";
import { useAuth } from "../auth";
import { hhmm } from "../lib";
import { HINDI } from "../stations";
import { Card, DelayChip, ErrorNote, Eyebrow, Layout, Skeleton } from "../components/ui";

const H2 = ({ n, children }) => (
  <h2 className="mb-3 mt-12 flex items-baseline gap-3 font-display text-3xl font-bold uppercase leading-none tracking-tight text-ink">
    <span className="text-board [-webkit-text-stroke:1px_#0b3d91]">{n}</span>{children}
  </h2>
);

function Formula({ children }) {
  return <div className="overflow-x-auto rounded-xl bg-rail-ink px-4 py-3 font-mono text-[13px] leading-relaxed text-white">{children}</div>;
}

// Lateness along the route: likely (navy) vs best case (green), with the timetable at 0.
function Profile({ rows }) {
  const pts = rows.filter((r) => r.likely.arr.delay_min !== null);
  if (pts.length < 2) return null;
  const W = 640, H = 200, L = 40, R = 12, T = 16, B = 46;
  const vals = pts.flatMap((r) => [r.likely.arr.delay_min, r.best.arr.delay_min]);
  const hi = Math.max(10, ...vals), lo = Math.min(0, ...vals);
  const x = (i) => L + (i * (W - L - R)) / (pts.length - 1);
  const y = (d) => T + ((hi - d) * (H - T - B)) / (hi - lo);
  const line = (key) => pts.map((r, i) => `${x(i)},${y(r[key].arr.delay_min)}`).join(" ");
  return (
    <figure className="mt-4 rounded-2xl border border-slate-200 bg-white p-3">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Minutes late at each station: likely and best case">
        {[0, Math.round(hi / 2), hi].map((g) => (
          <g key={g}>
            <line x1={L} x2={W - R} y1={y(g)} y2={y(g)} stroke={g === 0 ? "#94a3b8" : "#e2e8f0"} strokeDasharray={g === 0 ? "4 4" : undefined} />
            <text x={L - 6} y={y(g) + 3} textAnchor="end" fontSize="10" fill="#64748b">{g === 0 ? "0" : `+${g}`}</text>
          </g>
        ))}
        <polyline fill="none" stroke="#0e9f6e" strokeWidth="2" strokeDasharray="5 4" points={line("best")} />
        <polyline fill="none" stroke="#0b3d91" strokeWidth="2.5" points={line("likely")} />
        {pts.map((r, i) => (
          <g key={r.seq}>
            <circle cx={x(i)} cy={y(r.likely.arr.delay_min)} r="4" fill="#0b3d91" />
            <text x={x(i)} y={H - B + 16} textAnchor="middle" fontSize="10" fontWeight="600" fill="#0f172a">{r.code}</text>
            {i > 0 && <text x={x(i)} y={y(r.likely.arr.delay_min) - 8} textAnchor="middle" fontSize="10" fill="#0b3d91">{r.likely.arr.delay_min > 0 ? `+${r.likely.arr.delay_min}` : r.likely.arr.delay_min}</text>}
          </g>
        ))}
      </svg>
      <figcaption className="flex flex-wrap gap-4 px-1 text-xs text-slate-600">
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 bg-rail" />likely (learned from past journeys)</span>
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-5 border-t-2 border-dashed border-go" />best case (every spare minute won back)</span>
        <span>minutes late at each arrival; 0 = timetable</span>
      </figcaption>
    </figure>
  );
}

function WhatIf({ trains }) {
  const { call } = useAuth();
  const [train, setTrain] = useState("12722");
  const [seq, setSeq] = useState(2);
  const [delay, setDelay] = useState(50);
  const [res, setRes] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(null);
  const t = trains.find((x) => x.number === train);

  useEffect(() => {
    const id = setTimeout(() => {
      call("/api/whatif", { method: "POST", body: { train, seq, kind: "arr", delay } }).then((r) => { setRes(r); setError(null); }).catch(setError);
    }, 150);
    return () => clearTimeout(id);
  }, [call, train, seq, delay]);

  return (
    <Card className="p-4 sm:p-5">
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="text-sm font-medium text-slate-700">Train
          <select value={train} onChange={(e) => { setTrain(e.target.value); setSeq(2); }} className="mt-1 h-11 w-full rounded-xl border border-slate-300 bg-white px-2">
            {trains.map((x) => <option key={x.number} value={x.number}>{x.number} {x.name}</option>)}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700">Late at
          <select value={seq} onChange={(e) => setSeq(Number(e.target.value))} className="mt-1 h-11 w-full rounded-xl border border-slate-300 bg-white px-2">
            {t?.stops.slice(1, -1).map((s) => <option key={s.seq} value={s.seq}>{s.name}</option>)}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700">By <b className="tabular text-rail">{delay > 0 ? `+${delay}` : delay} min</b>
          <input type="range" min={-20} max={240} step={5} value={delay} onChange={(e) => setDelay(Number(e.target.value))}
            className="mt-3 w-full accent-[#0b3d91]" />
        </label>
      </div>
      <ErrorNote error={error} />
      {!res ? <div className="mt-4"><Skeleton rows={2} /></div> : (
        <>
          <Profile rows={res.stops.filter((r) => r.seq >= seq)} />
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[34rem] text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-[11px] uppercase tracking-wider text-slate-500">
                  <th className="py-2 pr-2">Station</th><th className="px-2">Timetable</th><th className="px-2">Likely</th>
                  <th className="px-2">Best case</th><th className="px-2">Working</th>
                </tr>
              </thead>
              <tbody>
                {res.stops.filter((r) => r.seq >= seq).map((r) => {
                  const w = r.why?.arr;
                  return (
                    <tr key={r.seq} className="border-b border-slate-100 align-top">
                      <td className="py-2 pr-2">
                        <div className="font-semibold">{r.name}</div>
                        {HINDI[r.code] && <div lang="hi" className="font-deva text-[11px] text-slate-500">{HINDI[r.code]}</div>}
                      </td>
                      <td className="px-2 py-2 tabular">{hhmm(r.sched_arr || r.sched_dep)}</td>
                      <td className="px-2 py-2"><div className="tabular font-semibold">{hhmm(r.likely.arr.value || r.likely.dep.value)}</div>
                        {r.likely.arr.delay_min !== null && <DelayChip min={r.likely.arr.delay_min} />}</td>
                      <td className="px-2 py-2"><div className="tabular font-semibold text-go">{hhmm(r.best.arr.value || r.best.dep.value)}</div>
                        {r.best.arr.delay_min !== null && <DelayChip min={r.best.arr.delay_min} />}</td>
                      <td className="max-w-80 px-2 py-2 text-[12px] leading-snug text-slate-600">
                        {w ? (
                          <button onClick={() => setOpen(open === r.seq ? null : r.seq)} className="text-left">
                            {open === r.seq ? w.text : (w.won_back > 0 ? `won back ${w.won_back} min` : w.rule === "actual" ? "the delay you set" : "nothing to win back")}
                            {open !== r.seq && <span className="ml-1 font-semibold text-rail">show</span>}
                          </button>
                        ) : "starts here"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  );
}

function Learned({ trains }) {
  const { call } = useAuth();
  const [train, setTrain] = useState("12722");
  const [data, setData] = useState(null);
  useEffect(() => { setData(null); call(`/api/insights/${train}`).then(setData).catch(() => setData(null)); }, [call, train]);
  const max = useMemo(() => (data ? Math.max(...data.sections.map((s) => s.scheduled_min)) : 1), [data]);
  const bt = data?.backtest;
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-1.5">
        {trains.map((x) => (
          <button key={x.number} onClick={() => setTrain(x.number)}
            className={`h-9 rounded-lg px-3 text-sm font-semibold ${train === x.number ? "bg-rail text-white" : "bg-white text-slate-700 ring-1 ring-slate-200"}`}>
            {x.number} {x.name}
          </button>
        ))}
      </div>
      {!data ? <Skeleton rows={2} /> : (
        <>
          <Card className="p-4">
            <div className="mb-2 text-sm text-slate-600">
              Each section from {data.journeys} past journeys. Bar = timetable minutes; <span className="font-semibold text-rail">navy</span> = what late
              trains really needed; <span className="font-semibold text-go">green</span> line = fastest possible. The gap between the navy bar and the
              timetable is the time a late train <b>really</b> wins back.
            </div>
            <ul className="space-y-2">
              {data.sections.map((s) => {
                const need = s.typical_min ?? s.fastest_min;
                return (
                  <li key={s.to_code}>
                    <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-sm">
                      <span className="min-w-0 truncate"><b>{s.from}</b> → <b>{s.to}</b></span>
                      <span className="tabular text-xs text-slate-600">
                        timetable {s.scheduled_min} · usually {s.typical_min ?? "?"} · fastest {s.fastest_min} ·
                        <b className="text-go"> {s.scheduled_min - need} min spare</b> {s.samples ? `(${s.samples} runs)` : ""}
                      </span>
                    </div>
                    <div className="relative mt-1 h-3 rounded-full bg-slate-200" title={`${s.scheduled_min} min in the timetable`}>
                      <div className="absolute inset-y-0 left-0 rounded-full bg-rail" style={{ width: `${(need / max) * 100}%` }} />
                      <div className="absolute inset-y-[-3px] w-0.5 bg-go" style={{ left: `${(s.fastest_min / max) * 100}%` }} />
                      <div className="absolute inset-y-0 rounded-r-full bg-slate-300" style={{ left: `${(need / max) * 100}%`, width: `${((s.scheduled_min - need) / max) * 100}%` }} />
                    </div>
                  </li>
                );
              })}
            </ul>
          </Card>
          {bt && bt.journeys > 0 && (
            <Card className="mt-4 p-4">
              <h3 className="font-semibold">How far off was each method? (average minutes, lower is better)</h3>
              <p className="mt-1 text-sm text-slate-600">
                Replaying {bt.journeys} past journeys: at every reported departure we forecast every later arrival and compare with
                what really happened ({bt.forecasts} forecasts per method). The likely figures for a journey are learned from the
                <i> other</i> journeys only, so no journey predicts itself.
              </p>
              <div className="mt-3 grid gap-3 sm:grid-cols-3">
                {[["timetable", "Timetable (what passengers have today)", "bg-slate-400"], ["best", "Best case (every spare minute)", "bg-go"], ["likely", "RailPulse likely time", "bg-rail"]].map(([k, label, color]) => (
                  <div key={k} className="rounded-xl border border-slate-200 p-3">
                    <div className="text-xs font-semibold text-slate-500">{label}</div>
                    <div className="mt-1 font-display text-4xl font-bold leading-none tabular">{bt.methods[k].all ?? "–"}<span className="ml-1 font-sans text-sm text-slate-500">min</span></div>
                    <div className="mt-2 space-y-1">
                      {bt.buckets.map((b) => (
                        <div key={b} className="flex items-center gap-2 text-[11px] text-slate-600">
                          <span className="w-28 shrink-0">{b}</span>
                          <span className="h-2 flex-1"><span className={`block h-2 rounded-full ${color}`} style={{ width: `${Math.max(2, Math.min(100, (bt.methods[k][b] || 0) * 1.6))}%` }} /></span>
                          <span className="tabular">{bt.methods[k][b] ?? "–"}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
              <p className="mt-3 rounded-lg bg-caution-soft px-3 py-2 text-xs text-[#6b4700]">
                Honest note: the past journeys in this demo are simulated (the timetables and their history are mocked), so these
                numbers show the <b>method</b>, not real-world accuracy. On real crew data the same replay is the first metric we
                would track: average error 60 minutes before arrival.
              </p>
            </Card>
          )}
        </>
      )}
    </>
  );
}

export default function HowItWorks() {
  const { call } = useAuth();
  const [trains, setTrains] = useState(null);
  useEffect(() => { call("/api/trains").then(setTrains).catch(() => setTrains([])); }, [call]);
  return (
    <Layout>
      <Eyebrow>How it works</Eyebrow>
      <h1 className="mt-1 font-display text-4xl font-bold uppercase leading-none tracking-tight text-rail sm:text-5xl">
        From one tap on the train to every station ahead
      </h1>
      <p className="mt-3 max-w-2xl text-lg text-slate-700">
        A train is late at Agra. Will it still be late at Nagpur, 12 hours later? It depends on how much time the timetable has
        to spare on the way, and how much of it late trains <b>really</b> win back. Crews know this; nobody writes it down.
        RailPulse captures it.
      </p>

      <H2 n="1">The four parts</H2>
      <div className="grid gap-3 sm:grid-cols-2">
        {[
          [MapPinned, "Map", "The timetable, plus for every section and halt: the fastest possible time and what late trains usually need (learned)."],
          [Smartphone, "Sensor", "The train manager taps Arrived / Departed, or gives an estimate with a reason. One tap, five seconds to undo."],
          [Calculator, "Calculator", "After every tap, one pass from the train's position to the last station recalculates every expected time."],
          [BookLock, "Diary", "Every tap and every changed time is kept forever with who, when and why. The database refuses edits and deletes."],
        ].map(([Icon, t, d]) => (
          <Card key={t} className="flex gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rail-soft text-rail"><Icon className="h-5 w-5" aria-hidden /></span>
            <span><b className="block">{t}</b><span className="text-sm text-slate-600">{d}</span></span>
          </Card>
        ))}
      </div>

      <H2 n="2">The rule</H2>
      <p className="mb-3 text-slate-700">Two lines of arithmetic, applied station by station from where the train is to the end of the journey:</p>
      <Formula>
        <div><span className="text-board">running</span>   late_next = max(0, late − (timetable run − run late trains need))</div>
        <div><span className="text-board">at a halt</span> late_out  = max(0, late − (timetable halt − halt late trains need))</div>
        <div className="mt-2 text-white/70">early: stays early while running · at a passenger station it waits for the timetable time ·</div>
        <div className="text-white/70">       at a technical halt (crew change, nobody boards) it may leave early</div>
      </Formula>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <Card className="text-sm text-slate-700">
          <b className="block text-ink">Which time wins at a station</b>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5">
            <li><b>Actual</b>: the crew reported it. It happened.</li>
            <li><b>Crew estimate</b>: kept while it is still physically possible.</li>
            <li><b>Calculated</b>: the rule above.</li>
            <li><b>Timetable</b>: nothing has changed yet.</li>
          </ol>
        </Card>
        <Card className="text-sm text-slate-700">
          <b className="block text-ink">Three safety rules</b>
          <ul className="mt-1 list-disc space-y-0.5 pl-5">
            <li>A time that hasn't happened can't be in the past: unreported events move to <i>now</i> ("No update yet").</li>
            <li>An estimate earlier than physically possible is refused, with the earliest possible time.</li>
            <li>An estimate made impossible by newer reports is flagged <b>Needs review</b>, never silently replaced.</li>
          </ul>
        </Card>
      </div>
      <p className="mt-3 text-sm text-slate-600">
        Why one pass is enough: in this case every station has unlimited tracks, so trains never wait for each other and a delay only
        flows forward along its own route. The engine is a pure function (timetable + reports + now → every expected time), with no
        database and no clock of its own, so every rule is unit-tested.
      </p>

      <H2 n="3">Try it</H2>
      <p className="mb-3 text-slate-700">
        Pick a train, a station and a delay. The <b className="text-rail">likely</b> time uses what late trains really won back; the
        <b className="text-go"> best case</b> assumes every spare minute. Tap "show" for the working at each station.
      </p>
      {trains ? <WhatIf trains={trains} /> : <Skeleton rows={3} />}

      <H2 n="4">Where the numbers come from</H2>
      <p className="mb-3 text-slate-700">
        The timetable says Chandrapur → Ballarshah takes 33 minutes; crews know it takes about 13. RailPulse learns this from the
        journeys crews report: for each section and halt, the <b>median</b> time of recent runs by trains that were at least
        5 minutes late. On-time trains are left out because they had no reason to hurry. With fewer than 3 such runs it falls back
        to the fastest figure, and it never assumes anything faster than physically possible.
      </p>
      {trains ? <Learned trains={trains} /> : <Skeleton rows={3} />}

      <H2 n="5">Why you can trust the history</H2>
      <div className="grid gap-3 sm:grid-cols-3">
        {[
          [Database, "Append-only", "Reports and expected-time changes are only ever added. Database triggers refuse UPDATE and DELETE, even from us. A correction is a new row pointing to the old one."],
          [ShieldCheck, "Roles", "Passengers read. Only the train manager assigned to a train (or the control room) can change it. Every change has an author and a reason."],
          [Sparkles, "Explained", "Every expected time shows its source (timetable, calculated, crew estimate, actual) and the working, so anyone can check it by hand."],
        ].map(([Icon, t, d]) => (
          <Card key={t} className="text-sm text-slate-700"><Icon className="mb-2 h-5 w-5 text-rail" aria-hidden /><b className="block text-ink">{t}</b>{d}</Card>
        ))}
      </div>

      <H2 n="6">What is real and what is mocked</H2>
      <Card className="text-sm text-slate-700">
        <ul className="list-disc space-y-1 pl-5">
          <li><b>Real:</b> the engine, the learning, validation, roles and logins, the append-only database (PostgreSQL), the live passenger view, the history.</li>
          <li><b>Mocked:</b> the five timetables (realistic, not official), the fastest-run figures, and ten past journeys per train used for learning.</li>
          <li><b>Demo only:</b> the journey clock (so a 31-hour journey plays in minutes), the simulated crew on two trains, and private demos per reviewer. A real deployment uses the real clock and real crews.</li>
        </ul>
      </Card>

      <div className="mt-10 flex flex-wrap gap-3">
        <Link to="/lab" className="flex h-12 items-center gap-2 rounded-xl bg-rail px-5 font-semibold text-white shadow-lift"><FlaskConical className="h-5 w-5" aria-hidden /> Run every case in the Test lab</Link>
        <Link to="/" className="flex h-12 items-center gap-2 rounded-xl border-2 border-rail px-5 font-semibold text-rail"><TrainFront className="h-5 w-5" aria-hidden /> Watch a train</Link>
      </div>
    </Layout>
  );
}
