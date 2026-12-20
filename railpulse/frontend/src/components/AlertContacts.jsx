// SMS and email alerts for one journey (delivered through Amazon SNS when the server is set up for it).
import { useState } from "react";
import { Mail, MessageSquare, Send, Trash2 } from "lucide-react";
import { useAuth } from "../auth";
import { usePoll } from "../lib";
import { Card, ErrorNote, Eyebrow, Skeleton, Spinner } from "./ui";

const STATUS = { ACTIVE: "Active", PENDING_CONFIRMATION: "Confirm the email from AWS Notifications" };
const DELIVERY = { SENT: "text-go", FAILED: "text-stop", SKIPPED: "text-slate-500" };

export default function AlertContacts({ journeyId }) {
  const { call } = useAuth();
  const c = usePoll(() => call(`/api/journeys/${journeyId}/contacts`), [journeyId], 20000);
  const [channel, setChannel] = useState("SMS");
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [note, setNote] = useState(null);

  async function run(fn, done) {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await fn();
      if (done) setNote(done);
      c.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  const add = (e) => {
    e.preventDefault();
    run(async () => {
      const out = await call(`/api/journeys/${journeyId}/contacts`, { method: "POST", body: { channel, address } });
      setAddress("");
      if (out.status === "PENDING_CONFIRMATION") setNote("Check your inbox: AWS sends one email to confirm alerts.");
    });
  };
  const d = c.data;
  const viaSns = d?.status?.driver === "sns";
  return (
    <Card className="space-y-4">
      <div>
        <Eyebrow>SMS & email alerts</Eyebrow>
        <p className="mt-1 text-sm text-slate-600">
          When the advice changes (for example "consider switching to Plan B"), RailPulse also sends it here.
          Quiet updates stay in the app.
        </p>
        {d && (
          <p className={`mt-2 inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold ${viaSns ? "bg-[#fff4e5] text-[#8a4b00]" : "bg-slate-100 text-slate-600"}`}>
            Delivered by {d.status.label}{viaSns && d.status.region ? ` · ${d.status.region}` : ""}
          </p>
        )}
      </div>
      <ErrorNote error={error || c.error} />
      {c.loading && !d ? <Skeleton rows={2} /> : (
        <>
          <ul className="space-y-2">
            {(d?.contacts || []).length === 0 && <li className="text-sm text-slate-500">No contacts yet.</li>}
            {(d?.contacts || []).map((x) => (
              <li key={x.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 px-3 py-2">
                <span className="flex items-center gap-2 text-sm">
                  {x.channel === "SMS" ? <MessageSquare className="h-4 w-4 text-rail" aria-hidden /> : <Mail className="h-4 w-4 text-rail" aria-hidden />}
                  <b className="tabular-nums">{x.masked}</b>
                  <span className="text-xs text-slate-500">{STATUS[x.status] || x.status}</span>
                </span>
                <span className="flex gap-2">
                  <button disabled={busy} onClick={() => run(() => call(`/api/journeys/${journeyId}/contacts/${x.id}/test`, { method: "POST" }), "Test message sent.")}
                    className="flex h-8 items-center gap-1 rounded-lg border border-slate-300 px-2.5 text-xs font-semibold hover:border-rail disabled:opacity-50">
                    <Send className="h-3.5 w-3.5" aria-hidden />Test
                  </button>
                  <button disabled={busy} onClick={() => run(() => call(`/api/journeys/${journeyId}/contacts/${x.id}`, { method: "DELETE" }), "Removed.")}
                    className="flex h-8 items-center gap-1 rounded-lg border border-slate-300 px-2.5 text-xs font-semibold hover:border-stop disabled:opacity-50" aria-label="Remove contact">
                    <Trash2 className="h-3.5 w-3.5" aria-hidden />
                  </button>
                </span>
              </li>
            ))}
          </ul>
          <form onSubmit={add} className="flex flex-wrap gap-2">
            <select value={channel} onChange={(e) => setChannel(e.target.value)} className="h-10 rounded-lg border border-slate-300 px-2 text-sm">
              <option value="SMS">SMS</option>
              <option value="EMAIL" disabled={d && !d.status.email}>Email</option>
            </select>
            <input value={address} onChange={(e) => setAddress(e.target.value)} required
              type={channel === "SMS" ? "tel" : "email"} placeholder={channel === "SMS" ? "+91 98765 43210" : "name@example.com"}
              className="h-10 min-w-0 flex-1 rounded-lg border border-slate-300 px-3 text-sm outline-none focus:border-rail" />
            <button disabled={busy} className="flex h-10 items-center gap-1.5 rounded-lg bg-rail px-4 text-sm font-semibold text-white disabled:opacity-50">
              {busy ? <Spinner className="h-4 w-4" /> : null}Add
            </button>
          </form>
          {note && <p className="text-sm font-semibold text-go">{note}</p>}
          {(d?.recent || []).length > 0 && (
            <div>
              <Eyebrow>Recent deliveries</Eyebrow>
              <ul className="mt-2 space-y-1 text-sm">
                {d.recent.slice(0, 8).map((r) => (
                  <li key={r.id} className="flex flex-wrap justify-between gap-2">
                    <span>{r.channel === "SMS" ? "SMS" : "Email"} to {r.to}{r.alert_id ? "" : " (test)"}</span>
                    <span className={`text-xs font-semibold ${DELIVERY[r.status]}`}>
                      {r.provider === "sns" ? `${r.status.toLowerCase()} · Amazon SNS`
                        : r.status === "SENT" ? "logged · not sent (AWS not set up)" : r.status.toLowerCase()}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="text-xs text-slate-500">Your number or address is only used for this journey's alerts and is never shown in full. At most 3 contacts and {d?.status?.sms_daily_limit ?? 20} SMS a day per journey.</p>
        </>
      )}
    </Card>
  );
}
