// Test lab: every case the product handles, as a one-click journey with a self-check that recomputes the
// numbers independently and compares them with the engine. Runs on the live system, in your private demo.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CircleCheck, CircleX, ExternalLink, FlaskConical, Play, PlayCircle } from "lucide-react";
import { useAuth } from "../auth";
import { Card, ErrorNote, Eyebrow, Layout, Skeleton, Spinner } from "../components/ui";

const OPERATOR_OF = {
  "12722": "op.dakshin", "12951": "op.rajdhani", "12105": "op.vidarbha", "12002": "op.shatabdi", "12859": "op.gitanjali",
};

function fmt(v) {
  if (v === true) return "yes";
  if (v === false) return "no";
  if (v === null || v === undefined) return "none";
  if (typeof v === "number") return v > 0 ? `+${v}` : String(v);
  return String(v);
}

function Checks({ res }) {
  return (
    <ul className="mt-3 space-y-1.5">
      {res.checks.map((c, i) => (
        <li key={i} className={`rounded-xl px-3 py-2 text-sm ${c.ok ? "bg-go-soft/60" : "bg-stop-soft"}`}>
          <div className="flex items-start justify-between gap-3">
            <span className="flex items-start gap-1.5 font-medium">
              {c.ok ? <CircleCheck className="mt-0.5 h-4 w-4 shrink-0 text-go" aria-label="pass" />
                : <CircleX className="mt-0.5 h-4 w-4 shrink-0 text-stop" aria-label="fail" />}
              {c.label}
            </span>
            <span className="shrink-0 text-right text-xs text-slate-600">
              expected <b className="tabular text-ink">{fmt(c.expected)}</b> · got <b className="tabular text-ink">{fmt(c.actual)}</b>
            </span>
          </div>
          {c.working && <div className="mt-1 pl-5.5 font-mono text-[12px] leading-snug text-slate-600">{c.working}</div>}
        </li>
      ))}
    </ul>
  );
}

export default function Lab() {
  const { call, isOperator, user } = useAuth();
  const [cases, setCases] = useState(null);
  const [results, setResults] = useState({});
  const [running, setRunning] = useState(null);
  const [all, setAll] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => { call("/api/lab").then(setCases).catch(setError); }, [call]);

  async function runOne(id) {
    setRunning(id);
    setError(null);
    try {
      const res = await call(`/api/lab/${id}`, { method: "POST" });
      setResults((r) => ({ ...r, [id]: res }));
      return res;
    } catch (e) {
      setError(e);
      return null;
    } finally {
      setRunning(null);
    }
  }

  async function runAll() {
    setAll({ done: 0, total: cases.length, passed: 0, checks: 0 });
    let passed = 0, checks = 0;
    for (let i = 0; i < cases.length; i++) {
      const res = await runOne(cases[i].id);
      if (res?.passed) passed += 1;
      checks += res?.checks.length || 0;
      setAll({ done: i + 1, total: cases.length, passed, checks });
    }
  }

  const groups = cases ? [...new Set(cases.map((c) => c.group))] : [];
  return (
    <Layout>
      <Eyebrow>Test lab</Eyebrow>
      <h1 className="mt-1 font-display text-4xl font-bold uppercase leading-none tracking-tight text-rail sm:text-5xl">Try every case yourself</h1>
      <p className="mt-3 max-w-2xl text-slate-700">
        Each case builds a real journey in <b>your private demo</b>, through the same checks a crew's tap goes through.
        Then it <b>recalculates the numbers independently</b>, from the published rule and the timetable figures you can see
        on screen, and compares them with what the engine produced. Open any journey to see it as a passenger or drive it as
        the train manager.
      </p>

      <Card className="mt-5 flex flex-wrap items-center justify-between gap-3 border-rail/20 bg-rail-soft">
        <div className="text-sm text-slate-700">
          {all ? (
            all.done < all.total
              ? <span className="flex items-center gap-2"><Spinner className="h-4 w-4 text-rail" />Running case {all.done + 1} of {all.total}…</span>
              : <span className={`font-semibold ${all.passed === all.total ? "text-go" : "text-stop"}`}>
                  {all.passed} of {all.total} cases pass · {all.checks} independent checks
                </span>
          ) : <>Runs all {cases?.length || ""} cases on the live system (about half a minute).</>}
        </div>
        <button onClick={runAll} disabled={!cases || !!running || (all && all.done < all.total)}
          className="flex h-11 items-center gap-2 rounded-xl bg-rail px-4 font-semibold text-white shadow-lift disabled:opacity-60">
          <PlayCircle className="h-5 w-5" aria-hidden /> Run every case
        </button>
      </Card>
      <div className="mt-3"><ErrorNote error={error} /></div>

      {!cases ? <Skeleton rows={4} /> : groups.map((g) => (
        <section key={g} className="mt-8">
          <h2 className="mb-3 flex items-center gap-2 font-display text-2xl font-bold uppercase tracking-tight text-ink">
            <FlaskConical className="h-5 w-5 text-rail" aria-hidden />{g}
          </h2>
          <div className="space-y-3">
            {cases.filter((c) => c.group === g).map((c) => {
              const res = results[c.id];
              return (
                <Card key={c.id} className={res ? (res.passed ? "border-go/40" : "border-stop/50") : ""}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-lg font-semibold leading-tight">{c.title}</h3>
                        {res && (
                          <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-bold ${res.passed ? "bg-go-soft text-go" : "bg-stop-soft text-stop"}`}>
                            {res.passed ? <CircleCheck className="h-3.5 w-3.5" aria-hidden /> : <CircleX className="h-3.5 w-3.5" aria-hidden />}
                            {res.passed ? "Pass" : "Fail"} · {res.checks.length} check{res.checks.length === 1 ? "" : "s"}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-sm text-slate-700"><b>What happens:</b> {c.story}</p>
                      <p className="mt-0.5 text-sm text-slate-600"><b>Look for:</b> {c.look}</p>
                    </div>
                    <button onClick={() => runOne(c.id)} disabled={!!running}
                      className="flex h-10 shrink-0 items-center gap-1.5 rounded-xl border-2 border-rail px-3 text-sm font-semibold text-rail transition hover:bg-rail-soft disabled:opacity-50">
                      {running === c.id ? <Spinner className="h-4 w-4" /> : <Play className="h-4 w-4" aria-hidden />}
                      {res ? "Run again" : "Run"}
                    </button>
                  </div>
                  {res && (
                    <>
                      <Checks res={res} />
                      <div className="mt-3 flex flex-wrap gap-2 text-sm">
                        <Link to={`/train/${res.run_id}?demo=1${res.focus_seq ? `&at=${res.focus_seq}` : ""}`}
                          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-rail px-3 font-semibold text-white">
                          Open passenger view <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                        </Link>
                        {isOperator && (user.role === "ADMIN" || user.email.startsWith(OPERATOR_OF[c.train])) ? (
                          <Link to={`/demo/run/${res.run_id}`} className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-rail px-3 font-semibold text-rail">
                            Open as train manager <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                          </Link>
                        ) : (
                          <span className="self-center text-xs text-slate-500">
                            To drive it: log in as <code>{OPERATOR_OF[c.train]}@railpulse.demo</code> or the admin.
                          </span>
                        )}
                      </div>
                    </>
                  )}
                </Card>
              );
            })}
          </div>
        </section>
      ))}
    </Layout>
  );
}
