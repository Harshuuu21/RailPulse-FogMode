// Evidence: three warning policies scored on the same seeded synthetic scenarios, and a calibration chart.
// Clearly labelled as simulation: these numbers describe the model's behaviour, not real-world accuracy.
import { BarChart3 } from "lucide-react";
import { useAuth } from "../auth";
import { usePoll } from "../lib";
import { Card, ErrorNote, Eyebrow, Layout, Skeleton } from "../components/ui";

const METHODS = [["timetable", "Timetable only"], ["constant", "Delay tracker"], ["fog_mode", "RailPulse Fog Mode"]];
const ROWS = [
  ["recall_2h", "2 h before arrival: missed connections being warned about", "pct", "higher is better"],
  ["false_alarm_2h", "2 h before arrival: made connections being warned about", "pct", "lower is better"],
  ["recall", "Missed connections warned about at least once", "pct", "higher is better"],
  ["false_warning_rate", "Made connections warned about at least once", "pct", "lower is better"],
  ["avg_lead_time_min", "Warning lead time before arrival", "min", "higher is better"],
  ["plan_b_available_at_first_warning", "Warned early enough to arrange Plan B (≥ 60 min)", "pct", "higher is better"],
  ["recall_with_patchy_reports", "Missed connections warned about, patchy reports only", "pct", "higher is better"],
  ["brier", "Probability error (Brier score)", "num", "lower is better"],
  ["alerts_per_journey", "Notifications per journey", "num", "lower is calmer"],
];

function fmt(v, kind) {
  if (v === null || v === undefined) return "—";
  if (kind === "pct") return `${Math.round(v * 100)}%`;
  if (kind === "min") return `${Math.round(v)} min`;
  return v.toFixed(2);
}

export default function Evidence() {
  const { call } = useAuth();
  const b = usePoll(() => call("/api/fog/backtest"), [], 600000);
  const d = b.data;
  return (
    <Layout wide>
      <div className="flex items-center gap-2 text-rail"><BarChart3 className="h-5 w-5" aria-hidden /><Eyebrow>Evidence · simulation</Eyebrow></div>
      <h1 className="font-display text-3xl font-bold uppercase tracking-tight text-rail">Does Fog Mode warn better?</h1>
      <p className="max-w-3xl text-sm text-slate-600">
        {d ? `${d.scenarios} seeded synthetic journeys (${d.missed} missed connections), each checked every 30 minutes by three policies. ` : ""}
        Synthetic data: half in fog, reports arrive with 50–90% probability, connecting trains start at the interchange or come through
        the fog. These numbers show how the policies behave on that simulation; they are not real-world accuracy claims.
      </p>
      <ErrorNote error={b.error} />
      {b.loading && !d ? <div className="mt-4"><Skeleton rows={5} /><p className="mt-2 text-sm text-slate-500">Running the scenarios (first time takes a few seconds)…</p></div> : d && (
        <div className="mt-5 grid gap-5 lg:grid-cols-[1fr_360px]">
          <Card className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500"><tr><th className="py-2 pr-3">Measure</th>{METHODS.map(([k, l]) => <th key={k} className="pr-3">{l}</th>)}</tr></thead>
              <tbody>
                {ROWS.map(([k, label, kind, note]) => (
                  <tr key={k} className="border-t border-slate-100">
                    <td className="py-2 pr-3">{label}<div className="text-xs text-slate-400">{note}</div></td>
                    {METHODS.map(([m]) => <td key={m} className={`pr-3 tabular-nums ${m === "fog_mode" ? "font-bold text-rail" : ""}`}>{fmt(d.methods[m][k], kind)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 text-xs text-slate-500">The trade-off, honestly: Fog Mode warns earlier and catches more missed connections, and in
              exchange warns on more connections that end up being made (a 40% risk is a real risk, and some of those are made). Its advice
              for such cases is usually "prepare Plan B" or "wait for the next report", not "switch now". The timetable and the tracker
              give yes/no answers, so their "probability" is 0 or 1; Fog Mode's is the model's estimate.</p>
          </Card>
          <Card>
            <Eyebrow>Calibration (Fog Mode)</Eyebrow>
            <p className="mt-1 text-xs text-slate-500">When the model says 30%, about 30% should be missed. Bars: observed share; line: perfect calibration.
              The middle-high buckets are uneven: when a report is missing the model can't tell a late train from a lost report, and here
              reports go missing more often than its 15% prior assumes. With real data, that prior would be learned per station.</p>
            <Calibration rows={d.calibration} />
          </Card>
        </div>
      )}
    </Layout>
  );
}

function Calibration({ rows }) {
  const W = 320, H = 200, P = 28;
  const bw = (W - P) / 10;
  return (
    <svg viewBox={`-4 -12 ${W + 20} ${H + 44}`} className="mt-2 w-full" role="img" aria-label="Calibration chart">
      <line x1={P} y1={H} x2={W} y2={H} stroke="#cbd5e1" />
      <line x1={P} y1={0} x2={P} y2={H} stroke="#cbd5e1" />
      <line x1={P} y1={H} x2={W} y2={0} stroke="#0b3d91" strokeDasharray="4 3" />
      {rows.map((r, i) => r.observed !== null && (
        <g key={r.bucket}>
          <rect x={P + i * bw + 3} width={bw - 6} y={H - r.observed * H} height={r.observed * H} fill="#ffd200" stroke="#e6b800">
            <title>{`${r.bucket}: observed ${Math.round(r.observed * 100)}% over ${r.count} checks`}</title>
          </rect>
        </g>
      ))}
      {[0, 0.5, 1].map((t) => <text key={t} x={P - 4} y={H - t * H + 4} fontSize="10" textAnchor="end" fill="#64748b">{t * 100}%</text>)}
      {[0, 50, 100].map((t) => <text key={t} x={P + (t / 100) * (W - P)} y={H + 14} fontSize="10" textAnchor="middle" fill="#64748b">{t}%</text>)}
      <text x={(W + P) / 2} y={H + 24} fontSize="10" textAnchor="middle" fill="#64748b">predicted chance of missing</text>
    </svg>
  );
}
