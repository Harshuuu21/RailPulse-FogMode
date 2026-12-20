// The front door. Opening the app lands here: the product in one picture (computed live by the engine),
// three clear doors (the crew app as a loco pilot would get it, the guided demo, passengers), and the other
// accounts and email login folded away.
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, Bot, ChevronDown, PlayCircle, ShieldCheck, TrainFront, User } from "lucide-react";
import { useAuth } from "../auth";
import { api } from "../lib";
import { ErrorNote, Lamp, Logo } from "../components/ui";

const DEMO_PASSWORD = "railpulse123";
const ACCOUNTS = [
  { email: "op.dakshin@railpulse.demo", label: "12722 Dakshin Express", sub: "You drive it: tap arrivals, try +30 late", Icon: TrainFront },
  { email: "op.rajdhani@railpulse.demo", label: "12951 Mumbai Rajdhani", sub: "7 h in, a crew estimate to check", Icon: TrainFront },
  { email: "op.shatabdi@railpulse.demo", label: "12002 Bhopal Shatabdi", sub: "Leaves New Delhi in 15 minutes", Icon: TrainFront },
  { email: "op.vidarbha@railpulse.demo", label: "12105 Vidarbha Express", sub: "Runs by itself; you can take over", Icon: Bot },
  { email: "op.gitanjali@railpulse.demo", label: "12859 Gitanjali Express", sub: "31 h by itself: needs-review, typo fix", Icon: Bot },
  { email: "admin@railpulse.demo", label: "Control room admin", sub: "Every train", Icon: ShieldCheck },
  { email: "passenger@railpulse.demo", label: "Passenger account", sub: "Read-only, like a guest", Icon: User },
];
const STORY_CODES = ["AGC", "VGLJ", "ET", "NGP", "BPQ"];
const lampTone = (m) => (m <= 0 ? "go" : m <= 15 ? "caution" : "stop");
const signed = (m) => (m > 0 ? `+${m}` : String(m ?? 0));

// The headline example, computed by the live engine: Dakshin Express reaches Agra 50 minutes late.
function Story() {
  const [rows, setRows] = useState(null);
  useEffect(() => {
    api("/api/whatif", { method: "POST", body: { train: "12722", seq: 2, kind: "arr", delay: 50 } })
      .then((r) => setRows(r.stops.filter((s) => STORY_CODES.includes(s.code))))
      .catch(() => setRows([]));
  }, []);
  if (!rows?.length) return <div className="mt-8 h-56 animate-pulse rounded-2xl bg-rail-deep/70" />;
  return (
    <>
      <ol className="mt-8 rounded-2xl bg-rail-deep/70 p-4 ring-1 ring-white/10"
        aria-label="Example: Dakshin Express is 50 minutes late at Agra; how late at each station ahead">
        <li className="mb-2 grid grid-cols-[1rem_3.2rem_minmax(0,1fr)_3.6rem_4.6rem] gap-2 text-[10px] font-semibold uppercase tracking-wider text-white/50">
          <span /><span /><span>station</span><span className="text-right">likely</span><span className="text-right">best case</span>
        </li>
        {rows.map((s, i) => {
          const likely = s.likely.arr.delay_min, best = s.best.arr.delay_min;
          return (
            <li key={s.code} className="relative grid grid-cols-[1rem_3.2rem_minmax(0,1fr)_3.6rem_4.6rem] items-center gap-2 py-1.5">
              {i < rows.length - 1 && <span className="absolute left-[7px] top-6 h-full w-0.5 bg-white/25" aria-hidden />}
              <span className="relative z-10 flex h-4 w-4 items-center justify-center rounded-full bg-white"><Lamp tone={lampTone(likely)} className="h-2.5 w-2.5" /></span>
              <span className="font-display text-sm font-bold tracking-wider text-board">{s.code}</span>
              <span className="truncate text-sm text-white/90">{s.name}{i === 0 && <span className="text-white/55"> · crew reports</span>}</span>
              <span className="time text-right text-lg font-semibold">{signed(likely)}</span>
              <span className="text-right text-xs text-white/60">{i === 0 ? "" : <><b className="time text-sm text-white/90">{signed(best)}</b> min</>}</span>
            </li>
          );
        })}
      </ol>
      <p className="mt-2 text-xs text-white/60">
        Computed live by the engine. The timetable has spare minutes between stations; RailPulse learns from past journeys how many a
        late train <i>really</i> wins back (likely), and shows the best case too. Chandrapur → Ballarshah is scheduled 33 min but
        needs about 15, so the delay is gone by Ballarshah.
      </p>
    </>
  );
}

export default function Login() {
  const { entered, user, login, register, continueAsGuest } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mode, setMode] = useState("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const from = location.state?.from;
  const loggedInHere = useRef(false);   // set on a successful login on this page (not when already logged in)
  const dest = useRef(null);            // where the button that was used goes (e.g. the guided demo)
  // Back to the page that asked for a login; train managers go to their trains unless that was an operator page.
  const home = (u) => {
    const op = ["OPERATOR", "ADMIN"].includes(u?.role);
    if (from && (!op || from.startsWith("/operator"))) return from;
    return op ? "/operator" : "/";
  };

  if (entered) return <Navigate to={dest.current || home(user)} replace state={loggedInHere.current ? { justLoggedIn: true } : undefined} />;

  async function submit(e, demoEmail, to) {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      loggedInHere.current = true;
      dest.current = to || null;
      const u = demoEmail
        ? await login(demoEmail, DEMO_PASSWORD)
        : mode === "login" ? await login(email, password) : await register(name, email, password);
      navigate(to || home(u), { replace: true, state: { justLoggedIn: true } });
    } catch (err) {
      loggedInHere.current = false;
      dest.current = null;
      err.fromDemo = !!demoEmail;   // show the error next to the button that was used
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const input = "h-12 w-full rounded-xl border border-slate-300 bg-white px-3.5 text-base outline-none transition focus:border-rail focus:ring-4 focus:ring-rail/10";

  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <section className="relative overflow-hidden bg-rail px-6 pb-10 pt-8 text-white sm:px-10 lg:flex lg:flex-col lg:justify-between lg:py-12">
        <div className="sleepers pointer-events-none absolute inset-x-0 bottom-0 h-3 opacity-60" aria-hidden />
        <div className="flex items-center gap-2.5">
          <Logo className="h-9 w-9" />
          <span className="text-xl font-bold tracking-tight">RailPulse</span>
        </div>
        <div className="mt-8 max-w-xl lg:mt-0">
          <h1 className="font-display text-4xl font-bold uppercase leading-[0.95] tracking-tight sm:text-5xl">
            When will my train <span className="text-board">really</span> reach my station?
          </h1>
          <p className="mt-4 text-base text-white/80 sm:text-lg">
            The train crew reports what happens. RailPulse recalculates every station ahead, including the time a late train
            wins back, and passengers see it within seconds. Every change is kept with who made it and why.
          </p>
          {/* Phones: the hero is long, so put the main way in right under it. */}
          <div className="mt-5 grid grid-cols-2 gap-2 lg:hidden">
            <button disabled={busy} onClick={(e) => submit(e, ACCOUNTS[0].email)}
              className="flex h-12 items-center justify-center gap-2 rounded-xl bg-white px-3 font-semibold text-rail disabled:opacity-60">
              <TrainFront className="h-5 w-5" aria-hidden />Loco pilot app
            </button>
            <button disabled={busy} onClick={(e) => submit(e, ACCOUNTS[0].email, "/demo?start=1")}
              className="flex h-12 items-center justify-center gap-2 rounded-xl bg-board px-3 font-semibold text-black disabled:opacity-60">
              <PlayCircle className="h-5 w-5" aria-hidden />Guided demo
            </button>
            <a href="#how-to-test" className="col-span-2 text-center text-sm font-semibold text-white/80 underline underline-offset-4">What's the difference?</a>
          </div>
          {error?.fromDemo && <div className="mt-2 lg:hidden"><ErrorNote error={error} /></div>}
          <Story />
        </div>
        <p className="mt-8 hidden text-xs text-white/50 lg:block">A product case for Indian Railways · timetables and past journeys are realistic demo data</p>
      </section>

      <section className="flex items-start justify-center px-4 py-8 sm:px-8 lg:items-center">
        <div className="w-full max-w-md">
          <div id="how-to-test" className="scroll-mt-4 text-[11px] font-bold uppercase tracking-[0.14em] text-slate-500">How do you want to try it?</div>

          <button disabled={busy} onClick={(e) => submit(e, ACCOUNTS[0].email)}
            className="group mt-2 flex w-full items-center justify-between gap-3 rounded-2xl bg-rail p-4 text-left text-white shadow-lift transition hover:bg-rail-deep disabled:opacity-60">
            <span className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-rail"><TrainFront className="h-6 w-6" aria-hidden /></span>
              <span>
                <span className="block font-semibold">{busy ? "Logging in…" : "Loco pilot app"}</span>
                <span className="block text-sm text-white/75">The app as a crew would get it, for 12722 Dakshin Express. Only what's needed to run the journey: no demo controls.</span>
              </span>
            </span>
            <ArrowRight className="h-5 w-5 shrink-0 transition group-hover:translate-x-0.5" aria-hidden />
          </button>

          <button disabled={busy} onClick={(e) => submit(e, ACCOUNTS[0].email, "/demo?start=1")}
            className="group mt-2 flex w-full items-center justify-between gap-3 rounded-2xl border-2 border-board bg-[#fffbea] p-4 text-left transition hover:shadow-lift disabled:opacity-60">
            <span className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-board text-black"><PlayCircle className="h-6 w-6" aria-hidden /></span>
              <span>
                <span className="block font-semibold">Guided demo · 2 minutes</span>
                <span className="block text-sm text-slate-700">Step by step: report a delay, watch every station ahead change, fix a mistake, see who changed what. The button to tap glows.</span>
              </span>
            </span>
            <ArrowRight className="h-5 w-5 shrink-0 text-[#7a5b00] transition group-hover:translate-x-0.5" aria-hidden />
          </button>

          <button onClick={() => { continueAsGuest(); navigate(from || "/", { replace: true }); }}
            className="group mt-2 flex w-full items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-card transition hover:border-rail hover:shadow-lift">
            <span className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rail-soft text-rail"><User className="h-6 w-6" aria-hidden /></span>
              <span>
                <span className="block font-semibold">Continue as a passenger (no account)</span>
                <span className="block text-sm text-slate-600">Live times for any train or station, read-only</span>
              </span>
            </span>
            <ArrowRight className="h-5 w-5 shrink-0 text-rail transition group-hover:translate-x-0.5" aria-hidden />
          </button>
          {error?.fromDemo && <div className="mt-2"><ErrorNote error={error} /></div>}

          <details className="group mt-6 rounded-2xl border border-slate-200 bg-white">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-sm font-semibold">
              <span>More demo accounts <span className="font-normal text-slate-500">· 4 more trains, admin, passenger</span></span>
              <ChevronDown className="h-4 w-4 text-slate-500 transition group-open:rotate-180" aria-hidden />
            </summary>
            <div className="border-t border-slate-100 p-3">
              <div className="mb-2 text-xs text-slate-500">One tap logs in · password <code className="rounded bg-slate-100 px-1">{DEMO_PASSWORD}</code></div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {ACCOUNTS.slice(1).map((d) => (
                  <button key={d.email} disabled={busy} onClick={(e) => submit(e, d.email)}
                    className="flex min-h-14 items-center gap-3 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-left transition hover:border-rail hover:bg-rail-soft disabled:opacity-60">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-rail-soft text-rail"><d.Icon className="h-5 w-5" aria-hidden /></span>
                    <span className="min-w-0">
                      <span className="block text-sm font-semibold">{d.label}</span>
                      <span className="block text-xs leading-snug text-slate-500">{d.sub}</span>
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </details>

          <details className="group mt-2 rounded-2xl border border-slate-200 bg-white">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-sm font-semibold">
              <span>Log in or sign up with an email</span>
              <ChevronDown className="h-4 w-4 text-slate-500 transition group-open:rotate-180" aria-hidden />
            </summary>
            <div className="border-t border-slate-100 p-4">
              <div className="mb-4 grid grid-cols-2 rounded-xl bg-slate-200/70 p-1 text-sm">
                {["login", "register"].map((m) => (
                  <button key={m} onClick={() => setMode(m)}
                    className={`h-9 rounded-lg font-semibold transition ${mode === m ? "bg-white text-rail shadow-card" : "text-slate-600"}`}>
                    {m === "login" ? "Log in" : "Passenger sign-up"}
                  </button>
                ))}
              </div>
              <form onSubmit={submit} className="space-y-3">
                {mode === "register" && (
                  <label className="block">
                    <span className="mb-1 block text-sm font-medium text-slate-700">Your name</span>
                    <input className={input} value={name} onChange={(e) => setName(e.target.value)} required minLength={2} autoComplete="name" />
                  </label>
                )}
                <label className="block">
                  <span className="mb-1 block text-sm font-medium text-slate-700">Email</span>
                  <input className={input} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" />
                </label>
                <label className="block">
                  <span className="mb-1 block text-sm font-medium text-slate-700">Password</span>
                  <input className={input} type="password" value={password} onChange={(e) => setPassword(e.target.value)} required
                    minLength={mode === "register" ? 8 : 1} autoComplete={mode === "login" ? "current-password" : "new-password"} />
                </label>
                {!error?.fromDemo && <ErrorNote error={error} />}
                <button disabled={busy} className="h-12 w-full rounded-xl bg-rail font-semibold text-white shadow-lift transition hover:bg-rail-deep disabled:opacity-60">
                  {busy ? "Please wait…" : mode === "login" ? "Log in" : "Create passenger account"}
                </button>
              </form>
            </div>
          </details>
          <p className="mt-6 text-center text-xs text-slate-500">
            Train managers are created by the railway; passengers can sign up. <Link to="/how" className="underline">How it works</Link>
          </p>
        </div>
      </section>
    </div>
  );
}
