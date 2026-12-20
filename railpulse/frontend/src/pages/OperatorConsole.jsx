// Operator: the run console. One big button for the next thing that happens (with a few seconds to
// undo), a check of the next station right after every departure, estimates with an impact preview
// before saving, and the full trail.
// Two modes: the crew app (/operator/run/:id: only what the crew needs to run the journey) and the demo
// (/demo/run/:id: the same console plus the step-by-step guide, delay shortcuts and the journey clock).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import {
  ArrowDownToLine, ArrowUpFromLine, Bot, Check, ChevronDown, ChevronRight, ExternalLink, Flag, History, ListChecks,
  ListOrdered, Pencil, RotateCcw, Route, TriangleAlert,
} from "lucide-react";
import { Guide, GUIDE_SCENARIO, guideTarget } from "../components/guide";
import { useAuth } from "../auth";
import { Link } from "react-router-dom";
import { addMinutes, dayLabel, fromIstInput, hhmm, newId, toIstInput, useJourneyNow, usePoll } from "../lib";
import { JourneyClock } from "../components/clock";
import { StopHistorySheet, Trail } from "../components/history";
import { RouteTimeline } from "../components/route";
import { TrainHeader } from "../components/train";
import {
  ArchivedNote, BackLink, BestCase, Card, DelayChip, ErrorNote, Eyebrow, Layout, Sheet, Skeleton, SourceBadge, Tabs, Time, Toast,
} from "../components/ui";

const REASONS = [
  "Signal / track occupied", "Speed restriction", "Waiting for crossing / precedence", "Loco or coach issue",
  "Weather / fog", "Extra halt (passengers, medical)", "Making up time", "Other",
];
const UNDO_SECONDS = 5;

function nextAction(stops) {
  for (let i = 0; i < stops.length; i++) {
    const s = stops[i];
    if (i > 0 && s.arr.source !== "ACTUAL") return { stop: s, kind: "arr" };
    if (s.sched_dep && s.dep.source !== "ACTUAL") return { stop: s, kind: "dep" };
  }
  return null;
}

const label = (kind, name) => (kind === "arr" ? `Arrived at ${name}` : `Departed from ${name}`);
const changedText = (n) => (n ? `${n} time${n === 1 ? "" : "s"} changed, highlighted in the list` : "no other times changed");
// {"<seq><kind>": time before the change} for the times the last report moved.
const flashOf = (changes) => Object.fromEntries((changes || []).map((c) => [`${c.seq}${c.kind}`, c.before]));
const what = (kind) => (kind === "arr" ? "arrival at" : "departure from");

export default function OperatorConsole({ demo = false }) {
  const { id } = useParams();
  const { call } = useAuth();
  const run = usePoll(() => call(`/api/runs/${id}`), [id]);
  const trail = usePoll(() => call(`/api/runs/${id}/trail`), [id], 8000);
  const [tab, setTab] = useState("stations");
  const [sheet, setSheet] = useState(null);          // {stop, kind, mode: estimate|actual|correct}
  const [historyStop, setHistoryStop] = useState(null);
  const [toast, setToast] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [showDone, setShowDone] = useState(false);
  const [pick, setPick] = useState(null);           // a tapped time: {stop, kind}
  const [pending, setPending] = useState(null);      // a big-button tap waiting out its undo window
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [flash, setFlash] = useState(null);           // times the last report changed, highlighted for a while
  const [guideStep, setGuideStep] = useState(null);   // the guided demo's current step (what to highlight)
  const [openedPassenger, setOpenedPassenger] = useState(false);
  const pendingRef = useRef(null);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 6000);
    return () => clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    if (!flash) return;
    const t = setTimeout(() => setFlash(null), 20000);
    return () => clearTimeout(t);
  }, [flash]);

  const v = run.data;
  const action = useMemo(() => (v ? nextAction(v.stops) : null), [v]);
  const journeyNow = useJourneyNow(v?.clock);
  const sim = v?.clock?.mode === "SIM";
  const guided = demo && v?.scenario === GUIDE_SCENARIO;
  const hl = (target) => (guided && guideTarget(guideStep) === target ? "guide-hl" : "");
  const base = demo ? "/demo" : "/operator";

  // Guided demo: bring what glows into view (above the guide pinned at the bottom) whenever the step changes.
  useEffect(() => {
    if (guideStep == null) return;
    const t = setTimeout(() => {
      const el = document.querySelector(".guide-hl");
      if (!el) return;
      const r = el.getBoundingClientRect();
      const top = 72, bottom = window.innerHeight - (document.getElementById("guide-panel")?.offsetHeight || 0) - 12;
      if (r.top >= top && r.bottom <= bottom) return;
      const room = bottom - top;
      window.scrollBy({ top: r.top - (r.height >= room ? top : top + (room - r.height) / 2), behavior: "smooth" });
    }, 350);
    return () => clearTimeout(t);
  }, [guideStep, tab, showDone]);

  const send = useCallback(async (body, doneText) => {
    setBusy(true);
    setError(null);
    try {
      const res = await call(`/api/operator/runs/${id}/events`, { method: "POST", body: { client_event_id: newId(), ...body } });
      if (res.run) run.setData(res.run);
      trail.reload();
      setFlash(flashOf(res.changes));
      setToast(`${doneText} · ${changedText(res.changes?.length || 0)}`);
      return true;
    } catch (e) {
      setError(e);
      return false;
    } finally {
      setBusy(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [call, id]);

  // Big button: keep the exact tap time, wait UNDO_SECONDS, then record (Undo cancels; nothing is written).
  const commitPending = useCallback(() => {
    const p = pendingRef.current;
    if (!p) return;
    clearInterval(p.timer);
    pendingRef.current = null;
    setPending(null);
    send({ event_type: "ACTUAL", kind: p.kind, stop_seq: p.stop.seq, value_time: p.at, client_event_id: p.clientId },
      `${label(p.kind, p.stop.name)} at ${hhmm(p.at)}`);
  }, [send]);

  // When did it happen? On the real clock: now. On a simulated journey clock: now, or the expected time if
  // the clock hasn't reached it yet (the journey clock then moves forward to it), or a chosen time.
  function tapTime(offsetFromSched) {
    if (!sim) return new Date().toISOString();
    const sched = action.kind === "arr" ? action.stop.sched_arr : action.stop.sched_dep;
    if (offsetFromSched !== undefined) return addMinutes(sched, offsetFromSched);
    const expected = action.stop[action.kind].value;
    return new Date(Math.max(new Date(journeyNow).getTime(), new Date(expected).getTime())).toISOString();
  }

  function tapBigButton(offsetFromSched) {
    if (pendingRef.current || !action) return;
    const p = { ...action, at: tapTime(offsetFromSched), clientId: newId(), deadline: Date.now() + UNDO_SECONDS * 1000 };
    p.timer = setInterval(() => {
      const left = Math.ceil((p.deadline - Date.now()) / 1000);
      if (left <= 0) commitPending();
      else setSecondsLeft(left);
    }, 250);
    pendingRef.current = p;
    setSecondsLeft(UNDO_SECONDS);
    setPending(p);
    setToast(null);
  }

  function undo() {
    const p = pendingRef.current;
    if (!p) return;
    clearInterval(p.timer);
    pendingRef.current = null;
    setPending(null);
    setToast(`Not recorded: ${label(p.kind, p.stop.name).toLowerCase()}`);
  }

  // Leaving the page during the undo window still records the tap.
  useEffect(() => () => { if (pendingRef.current) commitPending(); }, [commitPending]);

  if (run.loading && !v) return <Layout wide><Skeleton rows={4} /></Layout>;
  if (run.error && !v) return <Layout wide><ErrorNote error={run.error} /></Layout>;

  const firstOpen = v.stops.findIndex((s) => !s.passed);
  const done = v.stops.filter((s) => s.passed);
  const upcoming = v.stops.filter((s) => !s.passed);
  const archived = v.status === "ARCHIVED";   // demo restarted: read-only
  const reviews = archived ? [] : v.stops.flatMap((s) => ["arr", "dep"].filter((k) => s[k].needs_review).map((k) => ({ stop: s, kind: k })));
  const check = !archived && !pending ? v.next_check : null;
  const checkStop = check && v.stops.find((s) => s.seq === check.seq);

  return (
    <Layout wide>
      <div className="mb-3"><BackLink to={base}>{demo ? "Demo" : "My train"}</BackLink></div>
      <TrainHeader v={v} compact>
        {demo ? (
          guided ? (
            <details className="mt-4 rounded-2xl bg-black/20 p-3 ring-1 ring-white/10">
              <summary className="cursor-pointer text-sm font-semibold text-white/85">Journey clock (optional) · not needed for the walkthrough</summary>
              <ClockHelp />
              <JourneyClock v={v} onView={run.setData} operatorPath />
            </details>
          ) : (
            <>
              <JourneyClock v={v} onView={run.setData} operatorPath />
              {sim && !archived && <ClockHelp />}
            </>
          )
        ) : sim && !archived && (
          <p className="mt-3 border-t border-white/15 pt-3 text-xs text-white/65">
            Practice journey: the clock moves to each event as you report it, so you can finish the whole journey in a few minutes.
            On a real train every tap records the real time.
          </p>
        )}
      </TrainHeader>
      {demo && v.autopilot && !v.autopilot.done && !archived && (
        <Card className="mt-3 flex flex-wrap items-center justify-between gap-3 border-rail/20 bg-rail-soft">
          <span className="flex items-start gap-2 text-sm text-slate-700">
            <Bot className="mt-0.5 h-5 w-5 shrink-0 text-rail" aria-hidden />
            <span>A <b>simulated crew</b> is reporting this journey by itself. Watch it, or take over and report it yourself.</span>
          </span>
          <button disabled={busy} onClick={async () => {
            setBusy(true);
            try { run.setData(await call(`/api/operator/runs/${id}/takeover`, { method: "POST" })); setToast("You are now reporting this journey"); }
            catch (e) { setError(e); } finally { setBusy(false); }
          }} className="h-10 rounded-xl bg-rail px-4 text-sm font-semibold text-white disabled:opacity-60">Take over</button>
        </Card>
      )}
      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        {/* Left: what the operator does next (stays in view on desktop) */}
        <section className={guided ? "" : "lg:sticky lg:top-24 lg:self-start"}>
          <Eyebrow className="mb-2">{archived ? "Journey ended" : "Report"}</Eyebrow>
          <ErrorNote error={error} />

          {/* Right after a departure: is the next station's expected time right? */}
          {check && checkStop && (
            <Card className={`mt-3 border-rail/25 bg-rail-soft ${hl("check")}`}>
              <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-rail">Left {check.after} · next station check</div>
              <div className="mt-1 flex flex-wrap items-end justify-between gap-2">
                <div>
                  <div className="text-sm text-slate-700">Expected arrival at <b>{check.name}</b></div>
                  <Time iso={check.value} display className="text-5xl font-bold leading-none" />
                </div>
                <DelayChip min={check.delay_min} big />
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <button disabled={busy}
                  onClick={() => send({ event_type: "CONFIRM", kind: "arr", stop_seq: check.seq }, `Confirmed ${check.name} ${hhmm(check.value)}`)}
                  className="flex h-12 items-center justify-center gap-2 rounded-xl bg-rail font-semibold text-white disabled:opacity-60">
                  <Check className="h-5 w-5" aria-hidden /> Looks right
                </button>
                <button onClick={() => setSheet({ stop: checkStop, kind: "arr", mode: "estimate" })}
                  className="flex h-12 items-center justify-center gap-2 rounded-xl border-2 border-rail bg-white font-semibold text-rail">
                  <Pencil className="h-5 w-5" aria-hidden /> Change
                </button>
              </div>
            </Card>
          )}

          {/* Needs review: an earlier estimate has become impossible */}
          {reviews.map(({ stop, kind }) => (
            <Card key={`${stop.seq}${kind}`} className="mt-3 border-orange-300 bg-orange-50">
              <div className="flex items-start gap-2 font-semibold text-orange-900">
                <TriangleAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
                Your estimate for {what(kind)} {stop.name} is no longer possible
              </div>
              <div className="text-sm text-orange-900">
                You said <b className="tabular">{hhmm(stop[kind].override_value)}</b>; based on the latest times the system now expects{" "}
                <b className="tabular">{hhmm(stop[kind].value)}</b>.
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2">
                <button disabled={busy} onClick={() => send({ event_type: "CONFIRM", kind, stop_seq: stop.seq }, `Accepted ${hhmm(stop[kind].value)} for ${stop.name}`)}
                  className="h-11 rounded-xl bg-orange-600 px-3 text-sm font-semibold text-white">Accept {hhmm(stop[kind].value)}</button>
                <button onClick={() => setSheet({ stop, kind, mode: "estimate" })}
                  className="h-11 rounded-xl border-2 border-orange-400 bg-white px-3 text-sm font-semibold text-orange-900">New estimate</button>
              </div>
            </Card>
          ))}

          {/* The one big button */}
          {archived ? <ArchivedNote to={base} label={demo ? "Back to the demo" : "Open today's run"} /> : action ? (
            <div className="mt-3">
              <button disabled={busy || !!pending} onClick={() => tapBigButton()}
                className={`relative w-full overflow-hidden rounded-3xl ${hl("big")} bg-rail px-5 pb-5 pt-4 text-left text-white shadow-lift transition hover:bg-rail-deep active:scale-[0.99] disabled:cursor-default`}>
                <span className="absolute inset-y-0 left-0 w-2 bg-board" aria-hidden />
                <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-[0.14em] text-white/70">
                  <span>{pending ? "Saving, you can still undo" : "Tap the moment it happens"}</span>
                  <span className="rounded-full bg-white/10 px-2 py-0.5 tracking-wider">{action.kind === "arr" ? "Arrival" : "Departure"}</span>
                </div>
                <div className="mt-2 flex items-center gap-3">
                  <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-board text-rail">
                    {action.kind === "arr" ? <ArrowDownToLine className="h-7 w-7" aria-hidden /> : <ArrowUpFromLine className="h-7 w-7" aria-hidden />}
                  </span>
                  <span className="font-display text-3xl font-bold uppercase leading-none tracking-tight sm:text-4xl">{label(action.kind, action.stop.name)}</span>
                </div>
                <div className="mt-3 text-sm text-white/80">
                  {sim
                    ? <>Records <span className="time text-base font-semibold text-white">{hhmm(pending ? pending.at : tapTime())}</span>{demo && " on the journey clock (the expected time, or now if later)"}</>
                    : <>Records the time now · expected <span className="time text-base font-semibold text-white">{hhmm(action.stop[action.kind].value)}</span></>}
                </div>
                {pending && (
                  <span className="absolute inset-x-0 bottom-0 h-1.5 bg-white/15" aria-hidden>
                    <span className="block h-full bg-board transition-[width] duration-200" style={{ width: `${(secondsLeft / UNDO_SECONDS) * 100}%` }} />
                  </span>
                )}
              </button>
              {demo && sim && !pending && (
                <div className="mt-3 rounded-2xl border border-slate-200 bg-white p-3">
                  <div className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">
                    Or say how it went (vs the timetable {hhmm(action.kind === "arr" ? action.stop.sched_arr : action.stop.sched_dep)})
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-1.5 sm:grid-cols-5">
                    {(action.kind === "arr" ? [[-5, "5 early"], [0, "On time"], [10, "+10 late"], [30, "+30 late"], [60, "+60 late"]]
                      : [[0, "On time"], [5, "+5 late"], [15, "+15 late"], [30, "+30 late"], [60, "+60 late"]]).map(([m, t]) => (
                      <button key={m} disabled={busy} onClick={() => tapBigButton(m)}
                        className={`h-10 rounded-xl text-sm font-semibold transition disabled:opacity-50 ${m === 30 && action.kind === "arr" ? hl("late") : ""} ${m < 0 ? "bg-early-soft text-early" : m === 0 ? "bg-go-soft text-go" : m <= 15 ? "bg-caution-soft text-[#8a5a00]" : "bg-stop-soft text-stop"}`}>
                        {t}
                      </button>
                    ))}
                  </div>
                  <p className="mt-2 text-xs text-slate-500">Demo: the journey clock moves to that moment and the tap is recorded there, so you can drive a whole journey in a minute and watch every station ahead react.</p>
                </div>
              )}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button onClick={() => setSheet({ stop: action.stop, kind: action.kind, mode: "actual" })}
                  className="mt-2 h-10 px-1 text-sm font-semibold text-rail underline decoration-rail/30 underline-offset-4 hover:decoration-rail">It happened at a different time…</button>
                {demo && <PassengerLink id={v.id} className={hl("passenger")} onOpen={() => setOpenedPassenger(true)} />}
              </div>
            </div>
          ) : (
            <>
            <Card className="mt-3 flex items-center gap-2 border-go/30 bg-go-soft font-semibold text-go">
              <Flag className="h-5 w-5" aria-hidden /> Journey complete. Thank you!
            </Card>
            {!demo && sim && (
              <p className="mt-2 text-sm text-slate-600">
                Practice journey finished. To run it again: <Link to="/demo" className="font-semibold text-rail underline underline-offset-2">Demo</Link> → <b>Start every journey again</b>.
              </p>
            )}
            {demo && <PassengerLink id={v.id} className={hl("passenger")} onOpen={() => setOpenedPassenger(true)} />}
            </>
          )}
        </section>

        {/* Right: the stations and the trail */}
        <section>
          <Tabs className={`mb-3 ${hl("trail")}`} value={tab} onChange={setTab}
            tabs={[["stations", "Stations", ListChecks], ["route", "Route", Route], ["trail", "Changes", ListOrdered]]} />

          {tab === "trail" ? <Card><Trail items={trail.data} now={v.now} /></Card> : tab === "route" ? (
            <Card className="overflow-hidden p-0"><RouteTimeline run={v} onPick={setHistoryStop} /></Card>
          ) : (
            <>
              {!archived && <p className="mb-2 text-sm text-slate-600">Tap a time to confirm it or change it.</p>}
              <Card className={`overflow-hidden p-0 ${hl("list")}`}>
                {upcoming.map((s, i) => (
                  <StationRow key={s.seq} stop={s} isNext={i === 0 && firstOpen >= 0} readOnly={archived} flash={flash}
                    onPick={(kind) => setPick({ stop: s, kind })} onHistory={() => setHistoryStop(s)} />
                ))}
              </Card>
              {done.length > 0 && (
                <div className={`mt-4 rounded-xl ${hl("done")}`}>
                  <button onClick={() => setShowDone(!showDone)} aria-expanded={showDone}
                    className="flex items-center gap-1 py-1 text-sm font-medium text-slate-700">
                    {showDone ? <ChevronDown className="h-4 w-4" aria-hidden /> : <ChevronRight className="h-4 w-4" aria-hidden />}
                    Completed stations ({done.length})
                  </button>
                  {showDone && (
                    <Card className="mt-2 p-0">
                      {done.map((s) => (
                        <div key={s.seq} className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-2 text-sm last:border-0">
                          <button onClick={() => setHistoryStop(s)} className="text-left font-medium">{s.name}</button>
                          <div className="flex items-center gap-3">
                            {s.arr.value && <span>arr <b className="tabular">{hhmm(s.arr.value)}</b></span>}
                            {s.dep.value && <span>dep <b className="tabular">{hhmm(s.dep.value)}</b></span>}
                            {!archived && (
                              <button onClick={() => setSheet({ stop: s, kind: s.dep.value ? "dep" : "arr", mode: "correct" })}
                                className="h-9 rounded-lg border border-slate-300 px-3 text-xs font-medium">Correct</button>
                            )}
                          </div>
                        </div>
                      ))}
                    </Card>
                  )}
                </div>
              )}
            </>
          )}
        </section>
      </div>

      {guided && !archived && (
        <>
          <div className="h-72" aria-hidden />
          <Guide v={v} tab={tab} trail={trail.data} openedPassenger={openedPassenger} historyOpen={!!historyStop}
            onStep={setGuideStep} />
        </>
      )}
      {pending ? (
        <Toast top={guided} action={
          <button onClick={undo} className="flex h-10 items-center gap-1.5 rounded-lg bg-white px-3 text-sm font-semibold text-slate-900">
            <RotateCcw className="h-4 w-4" aria-hidden /> Undo
          </button>
        }>
          {label(pending.kind, pending.stop.name)} {hhmm(pending.at)} · saving in {secondsLeft} s
        </Toast>
      ) : toast && <Toast top={guided}>{toast}</Toast>}

      {sheet && (
        <EditSheet runId={id} sheet={sheet} stops={v.stops} onClose={() => setSheet(null)} journeyNow={journeyNow}
          onSaved={(res, text) => {
            if (res.run) run.setData(res.run);
            trail.reload();
            setFlash(flashOf(res.changes));
            setToast(`${text} · ${changedText(res.changes?.length || 0)}`);
            setSheet(null);
          }} />
      )}
      {pick && (
        <TimeActionSheet pick={pick} busy={busy} onClose={() => setPick(null)}
          onConfirm={async () => {
            const { stop, kind } = pick;
            if (await send({ event_type: "CONFIRM", kind, stop_seq: stop.seq }, `Confirmed ${stop.name} ${hhmm(stop[kind].value)}`)) setPick(null);
          }}
          onChange={() => { setSheet({ stop: pick.stop, kind: pick.kind, mode: "estimate" }); setPick(null); }}
          onHistory={() => { setHistoryStop(pick.stop); setPick(null); }} />
      )}
      <StopHistorySheet runId={id} stop={historyStop} onClose={() => setHistoryStop(null)} />
    </Layout>
  );
}

// What the journey clock is for (demo only), so nobody presses Play and wonders what to do next.
function ClockHelp() {
  return (
    <p className="mt-2 text-xs leading-relaxed text-white/70">
      <b className="text-white">You don't need to press Play.</b> Report with the big button and the clock jumps to that moment.
      Play makes time run by itself (×120: 1 minute = 2 hours): use it to see what happens when nobody reports (times that pass
      show "No update yet"), or to watch a simulated crew report a journey on its own.
    </p>
  );
}

function PassengerLink({ id, className = "", onOpen }) {
  return (
    <Link to={`/train/${id}`} target="_blank" onClick={onOpen}
      className={`mt-2 inline-flex h-10 items-center gap-1 rounded-lg px-2 text-sm font-semibold text-slate-600 hover:text-rail ${className}`}>
      Passenger view <ExternalLink className="h-3.5 w-3.5" aria-hidden />
    </Link>
  );
}

function StationRow({ stop: s, isNext, readOnly, flash, onPick, onHistory }) {
  return (
    <div className={`border-b border-slate-100 px-4 py-3.5 last:border-0 ${isNext ? "bg-rail-soft/60" : ""}`}>
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <span className="font-semibold">{s.name}</span> <span className="text-xs text-slate-500">{s.code}</span>
          {isNext && <span className="ml-2 rounded-md bg-board px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-black ring-1 ring-black/60">Next stop</span>}
        </div>
        <button onClick={onHistory} aria-label={`How the plan changed at ${s.name}`}
          className="flex shrink-0 items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-rail hover:bg-blue-50">
          <History className="h-3.5 w-3.5" aria-hidden /> History
        </button>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-2">
        <TimeTile stop={s} kind="arr" readOnly={readOnly} onPick={onPick} flash={flash} />
        <TimeTile stop={s} kind="dep" readOnly={readOnly} onPick={onPick} flash={flash} />
      </div>
    </div>
  );
}

// One time as a tile: "Arrives" (sky) and "Leaves" (indigo) look clearly different. Tap to act.
function TimeTile({ stop, kind, readOnly, onPick, flash }) {
  const arr = kind === "arr";
  const sched = arr ? stop.sched_arr : stop.sched_dep;
  if (!sched) {
    return (
      <div className="flex items-center justify-center rounded-xl border border-dashed border-slate-200 px-2 text-center text-xs text-slate-500">
        {arr ? "Journey starts here" : "Journey ends here"}
      </div>
    );
  }
  const p = stop[kind];
  const Icon = arr ? ArrowDownToLine : ArrowUpFromLine;
  const interactive = !readOnly && p.source !== "ACTUAL";
  const key = `${stop.seq}${kind}`;
  const changed = !!flash && key in flash;
  const Tag = interactive ? "button" : "div";
  return (
    <Tag onClick={interactive ? () => onPick(kind) : undefined}
      aria-label={interactive ? `${stop.name}: ${arr ? "arrives" : "leaves"} ${hhmm(p.value)}. Tap to confirm or change.` : undefined}
      className={`w-full rounded-xl border-l-4 px-3 py-2 text-left ${arr ? "border-sky-500 bg-sky-50" : "border-indigo-500 bg-indigo-50"} ${
        interactive ? "transition hover:shadow-md active:scale-[0.99]" : ""} ${changed ? "ring-2 ring-board ring-offset-1" : ""}`}>
      <div className={`flex items-center justify-between text-xs font-semibold uppercase tracking-wide ${arr ? "text-sky-800" : "text-indigo-800"}`}>
        <span className="flex items-center gap-1"><Icon className="h-3.5 w-3.5" aria-hidden />{arr ? "Arrives" : "Leaves"}</span>
        {interactive && <ChevronRight className="h-4 w-4 opacity-60" aria-hidden />}
      </div>
      <div className="mt-0.5 flex flex-wrap items-baseline gap-x-1">
        <span className="time text-3xl font-bold leading-none">{hhmm(p.value)}</span>
        {dayLabel(p.value) && <span className="text-xs text-slate-500">{dayLabel(p.value)}</span>}
      </div>
      {changed && (
        <div className="mt-1 inline-flex items-center gap-1 rounded-md bg-board/80 px-1.5 py-0.5 text-[11px] font-semibold text-black">
          Just changed{flash[key] ? <> · was <span className="tabular line-through">{hhmm(flash[key])}</span></> : null}
        </div>
      )}
      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-600">
        <DelayChip min={p.delay_min} /><span>sched {hhmm(sched)}</span>
      </div>
      {p.best && <div className="mt-1"><BestCase point={p} /></div>}
      {/* Only flag what isn't the default "calculated" time, to keep the list quiet. */}
      {(p.source === "OPERATOR" || p.source === "ACTUAL" || p.clock_adjusted || p.needs_review) && (
        <div className="mt-1.5"><SourceBadge point={p} /></div>
      )}
    </Tag>
  );
}

// What can I do with this time? One clear choice at a time, big buttons.
function TimeActionSheet({ pick, busy, onClose, onConfirm, onChange, onHistory }) {
  const { stop, kind } = pick;
  const p = stop[kind];
  const arr = kind === "arr";
  const sched = arr ? stop.sched_arr : stop.sched_dep;
  const mine = p.source === "OPERATOR";
  return (
    <Sheet open title={`${stop.name} · ${arr ? "arrives" : "leaves"}`} onClose={onClose}>
      <div className={`rounded-xl border-l-4 p-3 ${arr ? "border-sky-500 bg-sky-50" : "border-indigo-500 bg-indigo-50"}`}>
        <div className="text-sm text-slate-700">{mine ? "Your estimate" : p.clock_adjusted ? "No update yet (moved to now)" : "Calculated by the system"}</div>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <Time iso={p.value} display className="text-5xl font-bold leading-none" /><DelayChip min={p.delay_min} big />
        </div>
        <div className="mt-1 text-sm text-slate-700">Scheduled {hhmm(sched)}</div>
        {p.best && (
          <div className="mt-2 border-t border-black/5 pt-2 text-sm text-slate-700">
            Likely time, from how late trains really ran here before. Best case{" "}
            <b className="tabular text-go">{hhmm(p.best)}</b> if every spare minute is won back.
          </div>
        )}
      </div>
      <div className="mt-4 grid gap-2">
        {!mine && (
          <button disabled={busy} onClick={onConfirm}
            className="flex h-12 items-center justify-center gap-2 rounded-xl bg-rail font-semibold text-white disabled:opacity-60">
            <Check className="h-5 w-5" aria-hidden /> Looks right ({hhmm(p.value)})
          </button>
        )}
        <button onClick={onChange}
          className={`flex h-12 items-center justify-center gap-2 rounded-xl font-semibold ${mine ? "bg-rail text-white" : "border-2 border-rail text-rail"}`}>
          <Pencil className="h-5 w-5" aria-hidden /> {mine ? "Change your estimate" : "Change this time"}
        </button>
        <button onClick={onHistory} className="flex h-11 items-center justify-center gap-2 rounded-xl text-sm font-medium text-slate-700 hover:bg-slate-100">
          <History className="h-4 w-4" aria-hidden /> See how this time changed
        </button>
      </div>
      {!mine && <p className="mt-2 text-center text-xs text-slate-600">"Looks right" tells passengers the crew checked this time.</p>}
    </Sheet>
  );
}

function EditSheet({ runId, sheet, stops, onClose, onSaved, journeyNow }) {
  const { call } = useAuth();
  const { stop, mode } = sheet;
  const [kind, setKind] = useState(sheet.kind);
  // "It happened at a different time": start from now on the journey's clock (the real clock when live).
  const start = mode === "estimate" || mode === "correct" ? stop[kind].value : journeyNow || new Date().toISOString();
  const [value, setValue] = useState(toIstInput(start));
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const clientId = useRef(newId());

  const eventType = mode === "estimate" ? "OVERRIDE" : "ACTUAL";
  const needsReason = mode !== "actual";
  const body = { event_type: eventType, kind, stop_seq: stop.seq, value_time: fromIstInput(value), reason: reason || null };

  useEffect(() => {
    const t = setTimeout(async () => {
      try {
        // Preview needs a reason to pass validation; the real reason is required on save.
        const res = await call(`/api/operator/runs/${runId}/preview`, {
          method: "POST", body: { ...body, reason: reason || "preview" },
        });
        setPreview(res);
        setError(null);
      } catch (e) {
        setPreview(null);
        setError(e);
      }
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value, kind]);

  async function save() {
    setSaving(true);
    try {
      const res = await call(`/api/operator/runs/${runId}/events`, { method: "POST", body: { ...body, client_event_id: clientId.current } });
      const verb = mode === "estimate" ? "Estimate saved" : mode === "correct" ? "Correction saved" : "Recorded";
      onSaved(res, `${verb}: ${stop.name} ${hhmm(body.value_time)}`);
    } catch (e) {
      setError(e);
    } finally {
      setSaving(false);
    }
  }

  const title = mode === "estimate" ? `New estimate · ${stop.name}` : mode === "correct" ? `Correct a recorded time · ${stop.name}` : `Record actual time · ${stop.name}`;
  const changes = preview?.changes || [];
  // Where the knock-on effect stops (spare time in the timetable absorbs it from there on).
  const lastChanged = changes.reduce((m, c) => Math.max(m, c.seq), stop.seq);
  const unaffectedFrom = changes.length > 0 ? stops.find((s) => s.seq > lastChanged) : null;
  const earliest = error?.detail?.earliest;
  return (
    <Sheet open title={title} onClose={onClose}>
      {mode !== "actual" && stop.sched_arr && stop.sched_dep && (
        <div className="mb-3 flex gap-2">
          {["arr", "dep"].map((k) => (
            <button key={k} onClick={() => { setKind(k); setValue(toIstInput(stop[k].value)); }}
              disabled={mode === "estimate" && stop[k].source === "ACTUAL"}
              className={`h-10 rounded-full px-4 text-sm font-medium disabled:opacity-40 ${kind === k ? "bg-rail text-white" : "bg-slate-100"}`}>
              {k === "arr" ? "Arrival" : "Departure"}
            </button>
          ))}
        </div>
      )}
      {mode === "estimate" && (
        <div className="mb-2 text-sm text-slate-700">
          Currently expected <b className="tabular">{hhmm(stop[kind].value)}</b> ({stop[kind].source === "OPERATOR" ? "your estimate" : "calculated"})
        </div>
      )}
      <label className="block text-sm font-medium" htmlFor="edit-time">Time (IST)</label>
      <input id="edit-time" type="datetime-local" value={value} onChange={(e) => setValue(e.target.value)}
        className="mt-1 h-12 w-full rounded-xl border border-slate-300 px-3 text-lg tabular outline-none focus:border-rail focus:ring-4 focus:ring-rail/10" />
      {(
        <div className="mt-2 flex flex-wrap gap-2">
          {(mode === "estimate" ? [-5, 5, 10, 15, 30] : [-10, -5, 5, 10, 30]).map((n) => (
            <button key={n} onClick={() => setValue(toIstInput(addMinutes(fromIstInput(value), n)))}
              className="h-10 rounded-full border border-slate-300 px-4 text-sm font-medium">{n > 0 ? `+${n}` : n} min</button>
          ))}
        </div>
      )}

      <label className="mt-4 block text-sm font-medium" htmlFor="edit-reason">Reason {needsReason ? "(required)" : "(optional)"}</label>
      <select id="edit-reason" value={reason} onChange={(e) => setReason(e.target.value)} className="mt-1 h-12 w-full rounded-xl border border-slate-300 bg-white px-3 outline-none focus:border-rail focus:ring-4 focus:ring-rail/10">
        <option value="">Choose a reason…</option>
        {(mode === "correct" ? ["Typed the wrong time", "Tapped too late", "Tapped by mistake", "Other"] : REASONS).map((r) => <option key={r}>{r}</option>)}
      </select>

      <div className="mt-4 rounded-2xl border border-slate-200 bg-paper p-3.5">
        <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">Impact before you save</div>
        {error ? (
          <>
            <ErrorNote error={error} />
            {earliest && (
              <button onClick={() => setValue(toIstInput(earliest))}
                className="mt-2 h-10 rounded-lg border border-rail bg-white px-3 text-sm font-medium text-rail">
                Use the earliest possible time ({hhmm(earliest)})
              </button>
            )}
          </>
        ) : !preview ? <div className="text-sm text-slate-600">Calculating…</div> : changes.length === 0 ? (
          <div className="text-sm text-slate-700">No other times change.</div>
        ) : (
          <>
            <div className="text-sm text-slate-700">{changes.length} expected time{changes.length > 1 ? "s" : ""} will change:</div>
            <ul className="mt-1 max-h-40 space-y-0.5 overflow-y-auto text-sm">
              {changes.map((c, i) => (
                <li key={i} className="flex justify-between">
                  <span>{c.station} {c.kind === "arr" ? "arr" : "dep"}</span>
                  <span className="tabular">{hhmm(c.before)} → <b>{hhmm(c.after)}</b></span>
                </li>
              ))}
            </ul>
            {unaffectedFrom && (
              <div className="mt-2 text-xs text-slate-700">
                Times from <b>{unaffectedFrom.name}</b> onwards stay the same: the timetable has spare time to absorb this.
              </div>
            )}
          </>
        )}
      </div>

      <button onClick={save} disabled={saving || !!error || !preview || (needsReason && !reason)}
        className="mt-4 h-12 w-full rounded-xl bg-rail font-semibold text-white shadow-lift transition hover:bg-rail-deep disabled:opacity-50 disabled:shadow-none">
        {saving ? "Saving…" : needsReason && !reason ? "Choose a reason to save" : "Save"}
      </button>
      <p className="mt-2 text-center text-xs text-slate-600">Nothing is ever overwritten. Every change is kept in the trail with your name.</p>
    </Sheet>
  );
}
