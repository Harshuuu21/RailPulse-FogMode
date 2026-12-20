// Small shared helpers: API calls, auth storage, time formatting, polling.
import { useCallback, useEffect, useRef, useState } from "react";

// ───────────── auth storage ─────────────
const KEY = "railpulse.session";

export function loadSession() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || null;
  } catch {
    return null;
  }
}

export function saveSession(session) {
  try {
    if (session) localStorage.setItem(KEY, JSON.stringify(session));
    else localStorage.removeItem(KEY);
  } catch {
    /* storage unavailable: session lives in memory only */
  }
}

// ───────────── private demo (sandbox) ─────────────
// Every reviewer gets their own copy of the demo. The code is kept per browser, so the operator and
// passenger tabs of one browser share it; it can be entered on another device to open the same demo.
const SANDBOX_KEY = "railpulse.sandbox";

export function loadSandbox() {
  try {
    return localStorage.getItem(SANDBOX_KEY) || null;
  } catch {
    return null;
  }
}

export function saveSandbox(code) {
  try {
    if (code) localStorage.setItem(SANDBOX_KEY, code);
    else localStorage.removeItem(SANDBOX_KEY);
  } catch {
    /* storage unavailable */
  }
}

// ───────────── guest key (Fog Mode) ─────────────
// A guest passenger's protected journeys belong to this browser: a random key kept here and sent as
// X-Guest-Key (the server stores only its hash). Signing in uses the account instead.
const GUEST_KEY = "railpulse.guestKey";

export function guestKey() {
  try {
    let k = localStorage.getItem(GUEST_KEY);
    if (!k) {
      k = `g-${newId()}`.replace(/[^A-Za-z0-9-]/g, "").slice(0, 64);
      localStorage.setItem(GUEST_KEY, k);
    }
    return k;
  } catch {
    return null;
  }
}

// ───────────── API ─────────────
export class ApiError extends Error {
  constructor(status, message, detail) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

// Empty = same site (Vite proxy locally, Vercel in production). Set VITE_API_BASE to call the API on
// AWS API Gateway when the frontend is hosted elsewhere.
export const API_BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/$/, "");

export async function api(path, { method = "GET", body, token } = {}) {
  const res = await fetch(API_BASE + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(loadSandbox() ? { "X-Sandbox": loadSandbox() } : {}),
      ...(!token && guestKey() ? { "X-Guest-Key": guestKey() } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    let message = "Something went wrong. Please try again.";
    if (typeof d === "string") message = d;
    else if (d && typeof d.message === "string") message = d.message;
    else if (Array.isArray(d) && d[0]?.msg) message = d[0].msg;
    throw new ApiError(res.status, message, d);
  }
  return data;
}

export function newId() {
  return (crypto.randomUUID && crypto.randomUUID()) || `${Date.now()}-${Math.random()}`;
}

// ───────────── time (all display in Indian Standard Time) ─────────────
const TZ = "Asia/Kolkata";
const timeFmt = new Intl.DateTimeFormat("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: TZ });
const dayFmt = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: TZ });
const dateKeyFmt = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: TZ });

export function hhmm(iso) {
  return iso ? timeFmt.format(new Date(iso)) : "--:--";
}

export function dayLabel(iso) {
  if (!iso) return "";
  const d = dateKeyFmt.format(new Date(iso));
  const today = dateKeyFmt.format(new Date());
  const tomorrow = dateKeyFmt.format(new Date(Date.now() + 86400000));
  if (d === today) return "";
  if (d === tomorrow) return "tomorrow";
  return dayFmt.format(new Date(iso));
}

// How long ago, measured on the journey's clock when given (the demo runs journeys on their own clock).
export function ago(iso, nowIso) {
  if (!iso) return "";
  const now = nowIso ? new Date(nowIso).getTime() : Date.now();
  const min = Math.round((now - new Date(iso).getTime()) / 60000);
  if (min < 1) return "just now";
  if (min < 60) return `${min} min ago`;
  const h = Math.floor(min / 60);
  return `${h} h ${min % 60} min ago`;
}

// "2026-12-04T21:15" in IST for <input type="datetime-local">
export function toIstInput(iso) {
  const d = new Date(iso || Date.now());
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", {
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
      hour12: false, timeZone: TZ,
    }).formatToParts(d).map((x) => [x.type, x.value]),
  );
  const hour = p.hour === "24" ? "00" : p.hour;
  return `${p.year}-${p.month}-${p.day}T${hour}:${p.minute}`;
}

// The input value is IST wall-clock time; send it with the +05:30 offset.
export function fromIstInput(value) {
  return value ? new Date(`${value}:00+05:30`).toISOString() : null;
}

export function addMinutes(iso, n) {
  return new Date(new Date(iso).getTime() + n * 60000).toISOString();
}

// ───────────── polling hook ─────────────
export function usePoll(fetcher, deps = [], everyMs = 5000) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const fetchRef = useRef(fetcher);
  fetchRef.current = fetcher;

  const reload = useCallback(async () => {
    try {
      const d = await fetchRef.current();
      setData(d);
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setLoading(true);
    reload();
    const id = setInterval(() => {
      if (document.visibilityState === "visible") reload();
    }, everyMs);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, loading, reload, setData };
}

// Minutes between two ISO times (b - a).
export function minutesBetween(a, b) {
  return Math.round((new Date(b).getTime() - new Date(a).getTime()) / 60000);
}

// Journey clock shown in the app: ticks between polls at the journey's speed.
export function useJourneyNow(clock) {
  const [, setTick] = useState(0);
  const base = useRef({ at: Date.now(), clock });
  if (base.current.clock !== clock) base.current = { at: Date.now(), clock };
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, []);
  if (!clock) return null;
  const elapsed = (Date.now() - base.current.at) / 1000;
  const speed = clock.mode === "SIM" ? clock.speed || 0 : 1;
  return new Date(new Date(clock.now).getTime() + elapsed * speed * 1000).toISOString();
}
