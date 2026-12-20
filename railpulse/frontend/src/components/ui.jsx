// Shared building blocks. One visual language everywhere:
// - navy = RailPulse / Indian Railways, yellow nameboards = stations (Hindi + English, like the real boards),
// - signal lamps for lateness: green on time, yellow up to 15 min late, red beyond, blue early.
import { useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  CalendarClock, Calculator, ChevronLeft, CircleCheck, ClipboardList, Clock, CloudFog, FlaskConical, LogIn, LogOut, PencilLine,
  PlayCircle, RotateCcw, Sigma, TrainFront, TriangleAlert, Users, X,
} from "lucide-react";
import { useAuth } from "../auth";
import { dayLabel, hhmm } from "../lib";
import { NotificationBell } from "./fog";
import { HINDI } from "../stations";

export function Logo({ className = "h-8 w-8" }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="8" fill="#fff" fillOpacity=".12" />
      <path d="M4 19h6l3-8 4 13 3-8h8" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="26" cy="16" r="2.6" fill="#ffd200" />
    </svg>
  );
}

// Three separate areas, so the loco pilot's app never shows demo controls:
//   official  /operator…        the app as a crew would get it: their train, report, correct, changes
//   demo      /demo, /lab, /how the guided walkthrough, test lab, the maths, journey clocks (marked DEMO)
//   passenger everything else    read-only live times
export function areaOf(pathname, search = "") {
  if (pathname.startsWith("/operator")) return "official";
  if (new URLSearchParams(search).has("demo")) return "demo";     // e.g. a simulated crew opened from the Demo
  if (pathname.startsWith("/demo") || pathname.startsWith("/lab") || pathname.startsWith("/how")) return "demo";
  if (["/fog/lab", "/fog/judge", "/fog/evidence"].some((p) => pathname.startsWith(p))) return "demo";
  return "passenger";
}

export function Layout({ children, wide = false }) {
  const { user, guest, logout, isOperator } = useAuth();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const area = areaOf(pathname, search);
  const demo = area === "demo";
  const [demoOpen, setDemoOpen] = useState(false);
  const width = wide ? "max-w-6xl" : "max-w-3xl";
  const nav = ({ isActive }) =>
    `flex h-9 items-center gap-1.5 rounded-lg px-2 sm:px-2.5 ${isActive ? "bg-white/15 text-white" : "text-white/80 hover:bg-white/10 hover:text-white"}`;
  const home = area === "official" ? "/operator" : demo ? "/demo" : "/";
  return (
    <div className="flex min-h-screen flex-col">
      <header className={`sticky top-0 z-30 text-white shadow-[0_1px_0_rgb(0_0_0/0.1)] ${demo ? "bg-ink" : "bg-rail"}`}>
        <div className={`mx-auto flex h-14 items-center justify-between gap-2 px-3 sm:px-4 ${wide ? "max-w-6xl" : "max-w-5xl"}`}>
          <Link to={home} className="flex shrink-0 items-center gap-2">
            <Logo />
            <span className="hidden leading-none min-[420px]:block">
              <span className="block text-[17px] font-bold tracking-tight">RailPulse</span>
              <span className="hidden text-[11px] font-medium text-white/65 md:block">
                {area === "official" ? "Crew app" : demo ? "Demo and tests" : "Live times from the train crew"}
              </span>
            </span>
            {demo && <span className="rounded-md bg-board px-1.5 py-0.5 text-[11px] font-bold tracking-wider text-black">DEMO</span>}
          </Link>
          <nav className="flex min-w-0 items-center gap-0.5 text-sm font-medium">
            {area === "official" && <>
              <NavLink to="/operator" className={nav} title="My train"><ClipboardList className="h-4 w-4" aria-hidden /><span className="hidden sm:inline">My train</span></NavLink>
              <NavLink to="/demo" className={nav} title="Demo (separate from the crew app)"><PlayCircle className="h-4 w-4" aria-hidden /><span className="hidden sm:inline">Demo</span></NavLink>
            </>}
            {demo && <>
              <NavLink to="/demo" className={nav} title="Guided demo"><PlayCircle className="h-4 w-4" aria-hidden /><span className="hidden md:inline">Guided demo</span></NavLink>
              <NavLink to="/lab" className={nav} title="Test lab"><FlaskConical className="h-4 w-4" aria-hidden /><span className="hidden md:inline">Test lab</span></NavLink>
              <NavLink to="/how" className={nav} title="How it works"><Sigma className="h-4 w-4" aria-hidden /><span className="hidden md:inline">How it works</span></NavLink>
              <NavLink to="/fog" className={nav} title="Fog Mode: protect a connection"><CloudFog className="h-4 w-4" aria-hidden /><span className="hidden lg:inline">Fog Mode</span></NavLink>
              <NotificationBell />
              <button onClick={() => setDemoOpen(true)} title="Your private demo"
                className="flex h-9 items-center gap-1 rounded-lg px-2 text-white/80 hover:bg-white/10 hover:text-white">
                <Users className="h-4 w-4" aria-hidden /><span className="hidden lg:inline">Demo code</span>
              </button>
              <Link to={isOperator ? "/operator" : "/"} title={isOperator ? "Leave the demo: the crew app" : "Leave the demo: live times"}
                className="ml-1 flex h-9 items-center gap-1 rounded-lg bg-white px-2.5 text-xs font-semibold text-ink hover:bg-rail-soft">
                <X className="h-4 w-4" aria-hidden /><span className="hidden sm:inline">Exit demo</span>
              </Link>
            </>}
            {area === "passenger" && <>
              <NavLink to="/" className={nav} end title="Trains"><TrainFront className="h-4 w-4" aria-hidden /><span className="hidden md:inline">Trains</span></NavLink>
              <NavLink to="/fog" className={nav} title="Fog Mode: protect a connection"><CloudFog className="h-4 w-4" aria-hidden /><span className="hidden md:inline">Fog Mode</span></NavLink>
              <NotificationBell />
              {isOperator && <NavLink to="/operator" className={nav} title="My train"><ClipboardList className="h-4 w-4" aria-hidden /><span className="hidden md:inline">My train</span></NavLink>}
              <NavLink to="/demo" className={nav} title="Demo"><PlayCircle className="h-4 w-4" aria-hidden /><span className="hidden md:inline">Demo</span></NavLink>
            </>}
            {user ? (
              <>
                {!demo && <span className="ml-1 hidden rounded-md bg-board px-1.5 py-0.5 text-[10px] font-bold tracking-wider text-black sm:inline" title={user.name}>{user.role}</span>}
                <button onClick={() => { logout(); navigate("/login"); }} aria-label="Log out" title="Log out"
                  className="flex h-9 items-center gap-1 rounded-lg px-2 text-white/85 hover:bg-white/10 hover:text-white">
                  <LogOut className="h-4 w-4" aria-hidden /><span className="hidden lg:inline">Log out</span>
                </button>
              </>
            ) : (
              <button onClick={() => { logout(); navigate("/login"); }}
                className="ml-1 flex h-9 items-center gap-1.5 rounded-lg bg-white px-2.5 text-sm font-semibold text-rail hover:bg-rail-soft">
                <LogIn className="h-4 w-4" aria-hidden /><span className="hidden sm:inline">{guest ? "Log in" : "Crew log in"}</span>
              </button>
            )}
          </nav>
        </div>
        <div className={demo ? "h-1 bg-[repeating-linear-gradient(135deg,#ffd200_0_12px,#111_12px_24px)]" : "h-1 bg-board"} />
      </header>
      <main className={`mx-auto w-full flex-1 px-4 py-5 sm:py-7 ${width}`}>{children}</main>
      <footer className="border-t border-slate-200 bg-white/60">
        <div className={`mx-auto flex flex-wrap items-center justify-between gap-2 px-4 py-4 text-xs text-slate-500 ${width}`}>
          <span>All times are Indian Standard Time · updates appear within 5 seconds{demo ? " · demo journeys run on a simulated clock" : ""}</span>
          <span className="flex items-center gap-3"><Lamp tone="go" /> on time <Lamp tone="caution" /> up to 15 min late <Lamp tone="stop" /> more than 15 min late</span>
        </div>
      </footer>
      {demo && <DemoSheet open={demoOpen} onClose={() => setDemoOpen(false)} />}
    </div>
  );
}

// Your private demo: what it is, how to open it on another device, start again, or join another.
export function DemoSheet({ open, onClose }) {
  const { sandbox, joinDemo, call } = useAuth();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);
  const link = `${window.location.origin}/join/${sandbox}`;
  async function run(fn) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      window.location.reload();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }
  return (
    <Sheet open={open} onClose={onClose} title="Your private demo">
      <p className="text-sm text-slate-700">
        You have your own copy of every journey. Nobody else sees your taps, and you don't see theirs, so two
        reviewers can test at the same time.
      </p>
      <div className="mt-4 rounded-2xl bg-rail p-4 text-white">
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-white/60">Demo code</div>
        <div className="mt-1 font-display text-4xl font-bold tracking-[0.2em] text-board">{sandbox}</div>
        <p className="mt-2 text-sm text-white/80">Open the same demo on another device (e.g. the passenger view on your phone):</p>
        <div className="mt-2 flex items-center gap-2">
          <code className="min-w-0 flex-1 truncate rounded-lg bg-white/10 px-2 py-1.5 text-xs">{link}</code>
          <button onClick={() => { navigator.clipboard?.writeText(link); setCopied(true); setTimeout(() => setCopied(false), 1500); }}
            className="h-8 shrink-0 rounded-lg bg-white px-3 text-xs font-semibold text-rail">{copied ? "Copied" : "Copy"}</button>
        </div>
      </div>
      <ErrorNote error={error} />
      <button disabled={busy} onClick={() => run(() => call("/api/sandbox/reset", { method: "POST" }))}
        className="mt-4 flex h-11 w-full items-center justify-center gap-2 rounded-xl border-2 border-rail font-semibold text-rail disabled:opacity-60">
        <RotateCcw className="h-4 w-4" aria-hidden /> Start every journey again
      </button>
      <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); run(() => joinDemo(code)); }}>
        <label className="sr-only" htmlFor="join-code">Demo code</label>
        <input id="join-code" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="Open another demo: code"
          className="h-11 min-w-0 flex-1 rounded-xl border border-slate-300 px-3 font-display text-lg tracking-widest uppercase outline-none focus:border-rail" maxLength={12} />
        <button disabled={busy || code.length < 4} className="h-11 rounded-xl bg-rail px-4 font-semibold text-white disabled:opacity-50">Open</button>
      </form>
      <p className="mt-3 text-xs text-slate-500">Starting again archives your journeys (nothing is deleted) and starts the five demo stories fresh.</p>
    </Sheet>
  );
}

export function BackLink({ to, children }) {
  return (
    <Link to={to} className="-ml-1 inline-flex h-8 items-center gap-0.5 rounded-lg px-1 text-sm font-medium text-rail hover:bg-rail-soft">
      <ChevronLeft className="h-4 w-4" aria-hidden /> {children}
    </Link>
  );
}

export function Eyebrow({ children, className = "" }) {
  return <div className={`text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500 ${className}`}>{children}</div>;
}

// ───────────── lateness as a signal lamp ─────────────
export function tone(min) {
  if (min === null || min === undefined) return "none";
  if (min < 0) return "early";
  if (min === 0) return "go";
  return min <= 15 ? "caution" : "stop";
}
const LAMP = { go: "bg-go", caution: "bg-[#e0a000]", stop: "bg-stop", early: "bg-early", none: "bg-slate-300" };
const CHIP = {
  go: "bg-go-soft text-go", caution: "bg-caution-soft text-caution", stop: "bg-stop-soft text-stop",
  early: "bg-early-soft text-early", none: "bg-slate-100 text-slate-600",
};
export const TONE_TEXT = { go: "text-go", caution: "text-caution", stop: "text-stop", early: "text-early", none: "text-ink" };

export function Lamp({ tone: t = "none", className = "" }) {
  return <span className={`inline-block h-2 w-2 shrink-0 rounded-full ${LAMP[t]} ${className}`} aria-hidden />;
}

export function delayText(min) {
  if (min === null || min === undefined) return "";
  if (min === 0) return "On time";
  return min < 0 ? `${-min} min early` : `${min} min late`;
}

export function DelayChip({ min, big = false }) {
  if (min === null || min === undefined) return null;
  const t = tone(min);
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full font-semibold ${CHIP[t]} ${big ? "px-3 py-1 text-sm" : "px-2 py-0.5 text-xs"}`}>
      <Lamp tone={t} className={big ? "h-2.5 w-2.5" : ""} />{delayText(min)}
    </span>
  );
}

// Headline delay of a train, with the station it applies to ("6 min late · at Agra Cantt").
export function DelayAt({ min, at, big = false }) {
  if (min === null || min === undefined) return null;
  return (
    <span className="inline-flex flex-col items-end">
      <DelayChip min={min} big={big} />
      {at && <span className="mt-1 max-w-32 text-right text-xs leading-tight text-slate-500">at {at}</span>}
    </span>
  );
}

// Likely vs best case. The time shown everywhere is the likely one: how this train really ran on
// past journeys. The best case assumes every spare minute in the timetable is won back. The API
// only sends `best` where it is earlier than the likely time.
export function BestCase({ point, className = "" }) {
  if (!point?.best) return null;
  return (
    <span className={`whitespace-nowrap text-xs text-slate-500 ${className}`}
      title="If the train wins back every spare minute in the timetable">
      best case <span className="tabular font-semibold text-go">{hhmm(point.best)}</span>
    </span>
  );
}

const SOURCES = {
  TIMETABLE: ["Timetable", "bg-slate-100 text-slate-700", CalendarClock],
  SYSTEM: ["Calculated", "bg-rail-soft text-rail", Calculator],
  OPERATOR: ["Crew estimate", "bg-violet-50 text-violet-800", PencilLine],
  ACTUAL: ["Actual", "bg-go-soft text-go", CircleCheck],
};

export function SourceBadge({ point }) {
  if (!point?.source) return null;
  if (point.needs_review)
    return (
      <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-md bg-orange-100 px-1.5 py-0.5 text-xs font-semibold text-orange-800">
        <TriangleAlert className="h-3.5 w-3.5" aria-hidden /> Needs review
      </span>
    );
  const [label, cls, Icon] = SOURCES[point.source] || [point.source, "bg-slate-100 text-slate-700", Clock];
  const ShownIcon = point.clock_adjusted ? Clock : Icon;
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-xs font-medium ${point.clock_adjusted ? "bg-slate-100 text-slate-700" : cls}`}>
      <ShownIcon className="h-3.5 w-3.5" aria-hidden /> {point.clock_adjusted ? "No update yet" : label}
    </span>
  );
}

export function Time({ iso, strike = false, display = false, className = "" }) {
  const day = dayLabel(iso);
  return (
    <span className={`${display ? "time" : "tabular"} ${strike ? "text-slate-400 line-through" : ""} ${className}`}>
      {hhmm(iso)}
      {day && <span className="ml-1 font-sans text-xs font-normal tracking-normal text-slate-500">{day}</span>}
    </span>
  );
}

export function Card({ children, className = "", as: Tag = "div", ...rest }) {
  return <Tag className={`rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card ${className}`} {...rest}>{children}</Tag>;
}

// ───────────── railway objects ─────────────
// Station nameboard: yellow, black frame, Hindi above English, station code on the side.
export function Nameboard({ code, name, size = "md", className = "" }) {
  const hi = HINDI[code];
  const big = size === "lg";
  const sm = size === "sm";
  return (
    <div className={`inline-flex items-stretch overflow-hidden rounded-md border-2 border-black bg-board text-black shadow-[0_2px_0_rgb(0_0_0/0.15)] ${className}`}>
      <div className={`min-w-0 text-center ${big ? "px-5 py-2" : sm ? "px-2 py-0.5" : "px-3 py-1"}`}>
        {hi && !sm && <div lang="hi" className={`font-deva font-semibold leading-tight ${big ? "text-lg" : "text-xs"}`}>{hi}</div>}
        <div className={`font-display font-bold uppercase leading-tight tracking-wide ${big ? "text-3xl" : sm ? "text-sm" : "text-lg"}`}>{name}</div>
      </div>
      {code && (
        <div className={`flex items-center border-l-2 border-black bg-black font-display font-bold tracking-wider text-board ${big ? "px-3 text-xl" : sm ? "px-1.5 text-xs" : "px-2 text-sm"}`}>
          {code}
        </div>
      )}
    </div>
  );
}

// Train number the way it's painted on the coach: a plate.
export function TrainPlate({ number, className = "" }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-md bg-rail px-2 py-0.5 font-display text-lg font-bold tracking-wider text-white ${className}`}>
      <TrainFront className="h-4 w-4 text-board" aria-hidden />{number}
    </span>
  );
}

// Every station as a dot on a line: filled where the train has been, the train where it is now.
// `dark` is for use on the navy train header.
export function RouteStrip({ strip, dark = false, className = "" }) {
  if (!strip?.length) return null;
  const hereIdx = strip.findIndex((s) => s.here);
  const nextIdx = strip.findIndex((s) => !s.passed);
  // Train between stations: halfway along the segment before the next station.
  const trainAt = hereIdx >= 0 ? hereIdx : nextIdx > 0 && strip[nextIdx - 1].passed ? nextIdx - 0.5 : null;
  const n = strip.length - 1;
  const pct = (i) => `${(i / n) * 100}%`;
  const doneTo = trainAt ?? (strip.every((s) => s.passed) ? n : 0);
  const c = dark
    ? { base: "bg-white/20", done: "bg-board", dotDone: "border-board bg-board", dot: "border-white/40 bg-rail", train: "bg-board text-rail ring-rail", label: "text-white/60" }
    : { base: "bg-slate-200", done: "bg-rail", dotDone: "border-rail bg-rail", dot: "border-slate-300 bg-white", train: "bg-rail text-white ring-white", label: "text-slate-500" };
  return (
    <div className={className}>
      <div className="relative mx-2 h-6" role="img"
        aria-label={`Route: ${strip.filter((s) => s.passed).length} of ${strip.length} stations done`}>
        <div className={`absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full ${c.base}`} />
        <div className={`absolute left-0 top-1/2 h-1 -translate-y-1/2 rounded-full ${c.done}`} style={{ width: pct(doneTo) }} />
        {strip.map((s, i) => (
          <span key={s.code} title={s.name}
            className={`absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 ${s.passed ? c.dotDone : c.dot}`}
            style={{ left: pct(i) }} />
        ))}
        {trainAt !== null && (
          <span className={`absolute top-1/2 flex h-6 w-6 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full ring-[3px] ${c.train}`}
            style={{ left: pct(trainAt) }}>
            <TrainFront className="h-3.5 w-3.5" aria-hidden />
          </span>
        )}
      </div>
      <div className={`mt-1 flex justify-between font-display text-xs font-semibold tracking-wider ${c.label}`}>
        <span>{strip[0].code}</span><span>{strip[n].code}</span>
      </div>
    </div>
  );
}

export function LiveBadge({ dark = false, className = "" }) {
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider ${
      dark ? "bg-white/12 text-white ring-1 ring-white/20" : "bg-go-soft text-go"} ${className}`}>
      <span className={`live-dot h-1.5 w-1.5 rounded-full ${dark ? "bg-[#4ade80]" : "bg-go"}`} aria-hidden /> Live
    </span>
  );
}

// Segmented tabs (one row, never wraps on a phone).
export function Tabs({ tabs, value, onChange, className = "" }) {
  return (
    <div role="tablist" className={`inline-flex max-w-full gap-1 overflow-x-auto rounded-xl bg-slate-200/70 p-1 ${className}`}>
      {tabs.map(([k, label, Icon]) => (
        <button key={k} role="tab" aria-selected={value === k} onClick={() => onChange(k)}
          className={`flex h-9 shrink-0 items-center gap-1.5 rounded-lg px-3.5 text-sm font-semibold transition ${
            value === k ? "bg-white text-rail shadow-card" : "text-slate-600 hover:text-ink"}`}>
          {Icon && <Icon className="h-4 w-4" aria-hidden />}{label}
        </button>
      ))}
    </div>
  );
}

// Shown on a run that was archived (demo restarted): read-only, with a way back to today's runs.
export function ArchivedNote({ to, label }) {
  return (
    <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-amber-950">
      <div className="font-semibold">This journey has ended</div>
      <div className="text-sm">
        The demo restarted, so this run was archived. Its full history is kept below.{" "}
        <Link to={to} className="font-semibold underline">{label}</Link>
      </div>
    </div>
  );
}

export function ErrorNote({ error }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-stop-soft px-3 py-2.5 text-sm text-red-900">
      <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <span>{error.message || String(error)}</span>
    </div>
  );
}

// Grey placeholder blocks shaped like the content, instead of a "Loading…" line.
export function Skeleton({ rows = 3 }) {
  return (
    <div className="animate-pulse space-y-3" aria-busy="true" aria-label="Loading">
      <div className="h-7 w-2/3 rounded-lg bg-slate-200" />
      {Array.from({ length: rows }).map((_, i) => <div key={i} className="h-24 rounded-2xl bg-slate-200/70" />)}
    </div>
  );
}

export function Spinner({ className = "h-5 w-5" }) {
  return (
    <svg className={`animate-spin ${className}`} viewBox="0 0 24 24" fill="none" aria-hidden>
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.25" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

// Floating message at the bottom (never moves the page under the operator's thumb).
export function Toast({ children, action, top = false }) {
  return (
    <div role="status" aria-live="polite" className={`fixed inset-x-0 ${top ? "top-[4.5rem]" : "bottom-4"} z-40 mx-auto max-w-md px-4 pb-[env(safe-area-inset-bottom)]`}>
      <div className="sheet-in flex items-center justify-between gap-3 rounded-2xl bg-rail-ink px-4 py-3 font-medium text-white shadow-2xl ring-1 ring-white/10">
        <span className="flex items-center gap-2"><CircleCheck className="h-5 w-5 shrink-0 text-board" aria-hidden />{children}</span>
        {action}
      </div>
    </div>
  );
}

export function Sheet({ open, onClose, title, children }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-rail-ink/50 backdrop-blur-[2px] sm:items-center" onClick={onClose}>
      <div
        className="sheet-in max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-t-3xl bg-white px-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-2 shadow-2xl sm:rounded-3xl sm:pt-5"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <div className="mx-auto mb-3 h-1.5 w-10 rounded-full bg-slate-200 sm:hidden" aria-hidden />
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="text-lg font-bold leading-snug">{title}</h2>
          <button onClick={onClose} className="-mr-2 -mt-1 rounded-full p-2 text-slate-500 hover:bg-slate-100" aria-label="Close">
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
