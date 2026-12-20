// The guided demo: one instruction at a time, on a journey of its own (12722, just before Agra).
// Each step ticks itself off by watching the journey (a report recorded, a tab opened), and the thing to
// tap glows yellow, so a reviewer always knows what to do next and why it matters.
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, ChevronDown, ChevronUp, RotateCcw } from "lucide-react";
import { useAuth } from "../auth";

export const GUIDE_SCENARIO = "guide:12722";

const signed = (m) => (m > 0 ? `+${m}` : m < 0 ? `${m}` : "0");
const byCode = (v, code) => v.stops.find((s) => s.code === code);

const STEPS = [
  {
    id: "late", target: "late", title: "Report a late arrival",
    body: () => <>The train has just reached <b>Agra, 30 minutes late</b>. Under the big blue button, tap <b>+30 late</b>. You have 5 seconds to undo.</>,
    done: ({ v }) => byCode(v, "AGC").arr.source === "ACTUAL",
  },
  {
    id: "cascade", target: "list", title: "Watch every station ahead change", manual: true,
    body: ({ v }) => {
      const agc = byCode(v, "AGC").arr.delay_min;
      if (agc <= 0) return <>You reported Agra on time, so nothing ahead changed. Press <b>Start again</b> below and tap <b>+30 late</b> to see the cascade.</>;
      // Agra, then each station ahead until the delay is gone (at most 4 in the chain).
      const chain = [["AGC", "Agra"], ["VGLJ", "Jhansi"], ["ET", "Itarsi"], ["NGP", "Nagpur"], ["CD", "Chandrapur"], ["BPQ", "Ballarshah"]]
        .map(([code, name]) => [name, byCode(v, code).arr.delay_min]);
      const cut = chain.findIndex(([, m]) => m <= 0);
      const shown = chain.slice(0, cut === -1 ? 4 : Math.min(cut + 1, 5));
      return (
        <>
          Every time that changed is ringed in yellow in the station list, with the old time crossed out.{" "}
          {shown.map(([name, m], i) => (
            <span key={name}>{i > 0 && " → "}{name} <b>{m <= 0 ? "on time" : signed(m)}</b></span>
          ))}.{" "}
          The delay shrinks because the timetable has spare minutes between stations, and RailPulse learns from past journeys how
          many a late train really wins back.
        </>
      );
    },
    done: ({ acked }) => acked.has("cascade"),
  },
  {
    id: "leave", target: "big", title: "Leave the station",
    body: () => <>Now tap the big blue button <b>Departed from Agra</b>. On a real train it records the moment you tap.</>,
    done: ({ v }) => byCode(v, "AGC").dep.source === "ACTUAL",
  },
  {
    id: "check", target: "check", title: "Check the next station",
    body: () => <>After every departure the app asks if the expected arrival at the next station, <b>Jhansi</b>, is right. Tap <b>Looks right</b>, or <b>Change</b> to give your own estimate with a reason.</>,
    done: ({ v }) => byCode(v, "AGC").dep.source === "ACTUAL" && (!v.next_check || v.next_check.seq !== byCode(v, "VGLJ").seq),
  },
  {
    id: "correct", target: "done", title: "Fix a mistake",
    body: () => <>Say Agra was really 20 minutes late, not 30. Open <b>Completed stations</b>, tap <b>Correct</b> next to Agra, pick <b>Arrival</b>, tap <b>-10 min</b>, choose a reason and <b>Save</b>. The old time is kept, never overwritten.</>,
    done: ({ trail }) => (trail || []).some((e) => e.is_correction),
  },
  {
    id: "audit", target: "trail", title: "See who changed what",
    body: () => <>Open the <b>Changes</b> tab: every report, estimate and correction, with who made it, when and why. (<b>History</b> on a station shows the same for one time.)</>,
    done: ({ acked }) => acked.has("audit"),
  },
  {
    id: "passenger", target: "passenger", title: "See what passengers see",
    body: () => <>Tap <b>Passenger view</b> (opens in a new tab): the same times, read-only, no login needed.</>,
    done: ({ acked }) => acked.has("passenger"),
  },
];

export const guideTarget = (step) => (step == null ? null : STEPS[step]?.target ?? null);

// The "got it" steps are remembered for this journey in this tab, so a reload (or the passenger view opening in
// the same tab) never sends the reviewer back to step 2.
const ackKey = (id) => `railpulse.guide.${id}`;
function loadAcked(id) {
  try { return new Set(JSON.parse(sessionStorage.getItem(ackKey(id)) || "[]")); } catch { return new Set(); }
}

export function Guide({ v, tab, trail, openedPassenger, historyOpen, onStep }) {
  const { call } = useAuth();
  const navigate = useNavigate();
  const [acked, setAckedState] = useState(() => loadAcked(v.id));
  const setAcked = (fn) => setAckedState((a) => {
    const next = fn(a);
    try { sessionStorage.setItem(ackKey(v.id), JSON.stringify([...next])); } catch { /* private mode: keep it in memory */ }
    return next;
  });
  const [open, setOpen] = useState(true);
  const [busy, setBusy] = useState(false);

  // Seeing the Changes tab (or a station's history) counts once, even after switching back.
  useEffect(() => {
    if (tab === "trail" || historyOpen) setAcked((a) => (a.has("audit") ? a : new Set(a).add("audit")));
    if (openedPassenger) setAcked((a) => (a.has("passenger") ? a : new Set(a).add("passenger")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, historyOpen, openedPassenger]);

  const ctx = { v, trail, acked };
  const doneList = STEPS.map((s) => s.done(ctx));
  const current = doneList.findIndex((d) => !d);
  const finished = current === -1;
  const step = finished ? null : STEPS[current];

  useEffect(() => { onStep(open && !finished ? current : null); }, [current, open, finished, onStep]);

  async function startAgain() {
    setBusy(true);
    try {
      const { run_id } = await call("/api/guide", { method: "POST" });
      navigate(`/demo/run/${run_id}`);
    } finally {
      setBusy(false);
    }
  }

  const doneCount = useMemo(() => doneList.filter(Boolean).length, [doneList]);
  return (
    // Pinned to the bottom of the screen, so the instruction stays in view while the page scrolls to what glows.
    <div id="guide-panel" className="fixed inset-x-0 bottom-0 z-30 mx-auto max-w-3xl px-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] sm:px-4">
    <section className="overflow-hidden rounded-3xl bg-ink text-white shadow-2xl ring-1 ring-white/10" aria-label="Guided demo" aria-live="polite">
      <div className="flex items-center justify-between gap-3 px-4 pt-2 sm:px-5">
        <div className="text-[11px] font-bold uppercase tracking-[0.14em] text-board">
          Guided demo · {finished ? "done" : `step ${current + 1} of ${STEPS.length}`}
        </div>
        <button onClick={() => setOpen(!open)} aria-expanded={open}
          className="flex h-8 items-center gap-1 rounded-lg px-2 text-xs font-semibold text-white/75 hover:bg-white/10">
          {open ? <>Hide <ChevronUp className="h-4 w-4" aria-hidden /></> : <>Show <ChevronDown className="h-4 w-4" aria-hidden /></>}
        </button>
      </div>
      <div className="mt-2 flex gap-1 px-4 sm:px-5" aria-hidden>
        {STEPS.map((s, i) => (
          <span key={s.id} className={`h-1.5 flex-1 rounded-full ${doneList[i] ? "bg-board" : i === current ? "bg-white/60" : "bg-white/15"}`} />
        ))}
      </div>
      {open && (
        <div className="max-h-[45vh] overflow-y-auto px-4 pb-4 pt-2 sm:px-5">
          {current === 0 && (
            <p className="mb-2 text-sm text-white/70">
              You are the train manager of <b className="text-white">12722 Dakshin Express</b>. It left Delhi on time. Nothing moves by itself:
              follow the steps, and <span className="rounded bg-board px-1 font-semibold text-black">the yellow glow</span> shows where to tap.
            </p>
          )}
          {finished ? (
            <>
              <h2 className="font-display text-2xl font-bold uppercase leading-tight tracking-tight">That's the whole core</h2>
              <p className="mt-1 text-sm text-white/80">
                Report arrivals and departures, see every later station change, correct a time, and see who changed what. Keep driving this
                train to Secunderabad with the big button, or go back to the demo for the simulated crews, the Test lab and the maths.
              </p>
            </>
          ) : (
            <>
              <h2 className="font-display text-2xl font-bold uppercase leading-tight tracking-tight">{step.title}</h2>
              <p className="mt-1 text-[15px] leading-relaxed text-white/85">{step.body(ctx)}</p>
            </>
          )}
          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            {step?.manual && (
              <button onClick={() => setAcked((a) => new Set(a).add(step.id))}
                className="flex h-10 items-center gap-1.5 rounded-xl bg-board px-4 text-sm font-semibold text-black">
                <Check className="h-4 w-4" aria-hidden /> Got it, next step
              </button>
            )}
            {finished && (
              <Link to="/demo" className="flex h-10 items-center rounded-xl bg-board px-4 text-sm font-semibold text-black">Back to the demo</Link>
            )}
            <button disabled={busy} onClick={startAgain}
              className="flex h-10 items-center gap-1.5 rounded-xl px-3 text-sm font-semibold text-white/80 ring-1 ring-white/25 hover:bg-white/10 disabled:opacity-50">
              <RotateCcw className="h-4 w-4" aria-hidden /> Start again
            </button>
            <span className="ml-auto text-xs text-white/50">{doneCount} of {STEPS.length} done</span>
          </div>
        </div>
      )}
    </section>
    </div>
  );
}
