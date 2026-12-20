// Passenger: live view of one train. Read-only, no account needed.
import { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { Download, History, ListOrdered, MapPin, Route, Sparkles } from "lucide-react";
import { useAuth } from "../auth";
import { usePoll } from "../lib";
import { HINDI } from "../stations";
import { StopHistorySheet, Trail } from "../components/history";
import { RouteTimeline } from "../components/route";
import { TrainHeader } from "../components/train";
import { JourneyClock } from "../components/clock";
import {
  ArchivedNote, BackLink, Card, DelayChip, ErrorNote, Eyebrow, Layout, Nameboard, Skeleton, SourceBadge, Tabs, Time,
  TONE_TEXT, tone,
} from "../components/ui";

const stationKey = (trainNumber) => `railpulse.mystation.${trainNumber}`;

function loadStation(trainNumber) {
  try { return Number(localStorage.getItem(stationKey(trainNumber))) || null; } catch { return null; }
}

export default function TrainView() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const { call } = useAuth();
  const run = usePoll(() => call(`/api/runs/${id}`), [id]);
  const trail = usePoll(() => call(`/api/runs/${id}/trail`), [id], 10000);
  const [tab, setTab] = useState("route");
  const [historyStop, setHistoryStop] = useState(null);
  const [chosen, setChosen] = useState(null);

  if (run.loading && !run.data) return <Layout wide><Skeleton rows={4} /></Layout>;
  if (run.error && !run.data) return <Layout wide><ErrorNote error={run.error} /></Layout>;
  const v = run.data;
  const stops = v.stops;
  // Your station: picked here, or from the station board link (?at=seq), or remembered for this train.
  const mySeq = chosen ?? (Number(params.get("at")) || loadStation(v.train.number));
  const mine = stops.find((s) => s.seq === mySeq) || null;
  const latestReason = (trail.data || []).find((e) => e.reason);

  function chooseStation(seq) {
    setChosen(seq);
    try { localStorage.setItem(stationKey(v.train.number), String(seq)); } catch { /* ignore */ }
  }

  return (
    <Layout wide>
      <div className="mb-3">{params.has("demo") ? <BackLink to="/demo">Demo</BackLink> : <BackLink to="/">All trains</BackLink>}</div>
      <TrainHeader v={v} reason={latestReason?.reason}>
        {/* The journey clock is a demo control: only when opened from the Demo, never for real passengers. */}
        {params.has("demo") && <JourneyClock v={v} onView={run.setData} />}
      </TrainHeader>
      {v.status === "ARCHIVED" && <div className="mt-4"><ArchivedNote to="/" label="See today's trains" /></div>}

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <section className="lg:sticky lg:top-24 lg:self-start">
          {mine ? <MyStation stop={mine} stops={stops} onChange={chooseStation} onHistory={() => setHistoryStop(mine)} />
            : <StationPicker stops={stops} onPick={chooseStation} />}
        </section>

        <section className="min-w-0">
          <Tabs className="mb-3" value={tab} onChange={setTab}
            tabs={[["route", "Every station", Route], ["updates", "Crew updates", ListOrdered]]} />
          {tab === "route" ? (
            <Card className="overflow-hidden p-0">
              <RouteTimeline run={v} mineSeq={mine?.seq} onPick={setHistoryStop} />
            </Card>
          ) : (
            <Card>
              <Trail items={trail.data} now={v.now} />
              <a href={`/api/runs/${id}/export`} download={`railpulse-${v.train.number}-run-${id}.json`}
                className="mt-4 inline-flex h-10 items-center gap-2 rounded-xl border border-slate-200 px-3 text-sm font-semibold text-rail hover:border-rail">
                <Download className="h-4 w-4" aria-hidden /> Download this journey's data (JSON)
              </a>
              <p className="mt-1 text-xs text-slate-500">Timetable with learned figures, every report and every change of an expected time: the raw material for learning.</p>
            </Card>
          )}
        </section>
      </div>

      <StopHistorySheet runId={id} stop={historyStop} onClose={() => setHistoryStop(null)} />
    </Layout>
  );
}

function StationPicker({ stops, onPick }) {
  return (
    <Card className="p-5">
      <div className="flex items-center gap-2 text-xl font-bold"><MapPin className="h-5 w-5 text-rail" aria-hidden />Where are you getting off?</div>
      <p className="mt-1 text-sm text-slate-600">Pick your station to see when this train will really get there.</p>
      <div className="mt-4 grid grid-cols-2 gap-2">
        {stops.slice(1).map((s) => (
          <button key={s.seq} onClick={() => onPick(s.seq)} disabled={s.passed}
            className="flex min-h-14 items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-left transition hover:border-black hover:bg-board disabled:pointer-events-none disabled:opacity-40">
            <span className="min-w-0">
              {HINDI[s.code] && <span lang="hi" className="block truncate font-deva text-[11px] text-slate-500">{HINDI[s.code]}</span>}
              <span className="block truncate text-sm font-semibold">{s.name}</span>
              {s.passed && <span className="block text-xs text-slate-500">already passed</span>}
            </span>
            <span className="font-display text-xs font-bold tracking-wider text-slate-500">{s.code}</span>
          </button>
        ))}
      </div>
    </Card>
  );
}

function MyStation({ stop: mine, stops, onChange, onHistory }) {
  const point = mine.arr.value ? mine.arr : mine.dep;
  const t = tone(point.delay_min);
  const label = mine.arr.source === "ACTUAL" ? "Arrived at" : mine.arr.value ? "Expected arrival" : "Expected departure";
  return (
    <Card className="p-0">
      <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3">
        <Eyebrow>Your station</Eyebrow>
        <label className="flex items-center gap-1.5 text-sm text-slate-600">
          <span className="sr-only">Change your station</span>
          <select value={mine.seq} onChange={(e) => onChange(Number(e.target.value))}
            className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-sm font-medium text-ink">
            {stops.map((s) => <option key={s.seq} value={s.seq}>{s.name}</option>)}
          </select>
        </label>
      </div>
      <div className="px-5 pb-5 pt-4">
        <Nameboard code={mine.code} name={mine.name} size="lg" className="max-w-full" />
        <div className="mt-5 text-sm font-medium text-slate-600">{label}</div>
        <div className="flex flex-wrap items-end gap-x-4 gap-y-2">
          <Time iso={point.value} display className={`text-7xl font-bold leading-none ${TONE_TEXT[t]}`} />
          <div className="mb-1.5"><DelayChip min={point.delay_min} big /></div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-slate-600">
          <span>Timetable <Time iso={mine.sched_arr || mine.sched_dep} className="font-semibold text-ink" /></span>
          <SourceBadge point={point} />
        </div>
        {point.best && (
          <div className="mt-4 flex items-start gap-3 rounded-xl bg-go-soft/60 px-3.5 py-3 text-sm text-slate-700">
            <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-go" aria-hidden />
            <span>
              <b className="text-ink">Could be as early as <Time iso={point.best} className="text-go" /></b>
              {point.best_delay_min > 0 ? ` (${point.best_delay_min} min late)` : " (on time)"} if the train wins back every
              spare minute. The time above is the likely one, from how late trains really ran on this route before.
            </span>
          </div>
        )}
        <button onClick={onHistory}
          className="mt-4 flex h-11 w-full items-center justify-center gap-2 rounded-xl border border-slate-200 text-sm font-semibold text-rail transition hover:border-rail hover:bg-rail-soft">
          <History className="h-4 w-4" aria-hidden />How has this time changed, and why?
        </button>
      </div>
    </Card>
  );
}
