import { useEffect } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Bot, ChevronRight, Clock, TrainFront, TriangleAlert } from "lucide-react";
import { useAuth } from "../auth";
import { ago, usePoll } from "../lib";
import { Card, DelayAt, ErrorNote, Eyebrow, Layout, RouteStrip, Skeleton, TrainPlate } from "../components/ui";

const notCrew = /^(lab|guide):/;   // test-lab and guided-demo journeys

function greeting() {
  const h = Number(new Intl.DateTimeFormat("en-IN", { hour: "numeric", hour12: false, timeZone: "Asia/Kolkata" }).format(new Date()));
  return h < 5 ? "Good night" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export default function OperatorHome() {
  const { call, user } = useAuth();
  const runs = usePoll(() => call("/api/operator/runs"), [], 10000);
  const location = useLocation();
  const navigate = useNavigate();
  const justLoggedIn = !!location.state?.justLoggedIn;

  // The crew app shows only the crew's own journeys: test-lab and guided-demo journeys live in the Demo.
  const mine = runs.data?.filter((r) => !notCrew.test(r.scenario || ""));

  // Straight after logging in, a train manager with one train goes right to it (one tap less).
  useEffect(() => {
    if (justLoggedIn && mine?.length === 1) navigate(`/operator/run/${mine[0].id}`, { replace: true });
  }, [justLoggedIn, mine, navigate]);

  const admin = user.role === "ADMIN";
  return (
    <Layout>
      <Eyebrow>{greeting()} · {admin ? "Control room" : "Train manager"}</Eyebrow>
      <h1 className="mt-1 font-display text-4xl font-bold uppercase leading-none tracking-tight text-rail">Namaste, {user.name.split(" (")[0]}</h1>
      <p className="mb-6 mt-2 text-slate-600">
        {admin ? "Every train running today. Open one to report for it." : "Your train today. Open it to report arrivals, departures and estimates."}
      </p>
      <ErrorNote error={runs.error} />
      {runs.loading && !runs.data ? <Skeleton rows={2} /> : (
        <div className="space-y-3">
          {(mine || []).map((r) => (
            // A journey reported by the simulated crew is a demo: it opens in the Demo, with its clock.
            <Link key={r.id} to={r.autopilot && !r.autopilot.done ? `/demo/run/${r.id}` : `/operator/run/${r.id}`} className="group block">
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
                        <Bot className="h-3 w-3" aria-hidden />Simulated crew · opens in the Demo
                      </div>
                    )}
                  </div>
                  <DelayAt min={r.delay_min} at={r.delay_at} />
                </div>
                <RouteStrip strip={r.strip} className="mt-4" />
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-sm">
                  <span className="flex min-w-0 items-center gap-1.5 font-medium"><TrainFront className="h-4 w-4 shrink-0 text-rail" aria-hidden />{r.position}</span>
                  <span className="flex items-center gap-3">
                    {r.needs_review_count > 0 && (
                      <span className="inline-flex items-center gap-1 rounded-md bg-orange-100 px-2 py-0.5 text-xs font-semibold text-orange-800">
                        <TriangleAlert className="h-3.5 w-3.5" aria-hidden />{r.needs_review_count} to review
                      </span>
                    )}
                    <span className="flex items-center gap-0.5 font-semibold text-rail">Report <ChevronRight className="h-4 w-4 transition group-hover:translate-x-0.5" aria-hidden /></span>
                  </span>
                </div>
                {r.last_update && (
                  <div className="mt-1.5 flex items-center gap-1.5 text-xs text-slate-500">
                    <Clock className="h-3.5 w-3.5" aria-hidden />Last update {ago(r.last_update.at, r.now)} by {r.last_update.by.split(" (")[0]}
                  </div>
                )}
              </Card>
            </Link>
          ))}
          {mine?.length === 0 && <Card className="text-center text-slate-600">No train is assigned to you right now.</Card>}
        </div>
      )}
    </Layout>
  );
}
