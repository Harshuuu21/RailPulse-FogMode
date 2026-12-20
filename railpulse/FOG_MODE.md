# RailPulse Fog Mode

**"Will I make my connection?" For passengers who change trains in winter fog, when train reports are late, patchy or missing.**

RailPulse already turns crew reports into live arrival times for one train. Fog Mode protects a **two-train journey**:

- It watches Train 1 (the one you are on) and Train 2 (your connection) together.
- It tells you how likely you are to miss the change and **how sure it is**.
- It tells you **when you need to decide**, and whether it's worth waiting for the next report first.
- It notifies you only when the advice changes.
- If the connection breaks, it ranks a **Plan B** with a decision time.

## What the passenger sees

| Question | What RailPulse answers | Where it comes from |
|---|---|---|
| Will I make it? | Chance of missing (e.g. 64%), risk level (Likely safe / Watch / At risk / High risk / Critical) | 1000-sample Monte Carlo over both trains + transfer time + shared fog factor |
| How much can go wrong? | **Delay budget**: "Train 1 can lose 16 min more before this becomes At risk" | Bisection on the same model |
| How sure are you? | **Fog Score** 0–100: freshness, source, history, consistency, with reasons | `fog_score.py` |
| What should I do now? | One action: Nothing to do / Wait for the next update / Prepare Plan B / Consider switching / Decide now | `decision_time.py` |
| Should I wait or act? | "Could the next report change the advice? Yes/No" | Re-runs the advice at the next report's 25th and 75th percentile |
| Until when can I wait? | **Decision time**: last moment Plan B is still reliable | P10 of Plan B departure − P90 transfer − buffer − 60 min preparation |
| What's my Plan B? | Ranked trains: reliability, arrival, wait, transfer, night wait; **Home by** time | `alternatives.py` |
| Did I miss it? | "Connection missed" **only** when both reported times prove it, never from a prediction | evidence rule in `connection.py` |

**Fog Mode switches on** (with hysteresis, so it doesn't flicker) when data confidence drops below 55 or an expected report is missing. While it's on, ranges widen and every number says why.

**Alerts are calm by design.** A push notification goes out only when the recommended action changes, or for cancellation, a confirmed miss, or the recommended Plan B disappearing. Fog on/off and confidence changes are quiet updates in the notification centre. Every alert has an idempotency key and a cooldown, so re-evaluating never duplicates one. A paused journey keeps tracking without notifying.

## Try it (no account needed)

1. Open the app and choose **Continue as a passenger**, then go to **Fog Mode** in the header.
2. **Judge Mode** (`/fog/judge`) plays a 3-minute story in 8 moments:
   - Delhi → Nagpur → Gondia in dense fog.
   - A late report and then a missing one turn Fog Mode on.
   - The advice moves from "wait" to "consider switching".
   - The miss is finally confirmed by both reported times.
   - Shown side by side with a timetable-only app and a basic delay tracker.
3. **Fog Lab** (`/fog/lab`): drive it yourself.
   - Report the next station late or early, correct a report, or go silent.
   - Set fog to clear, patchy or dense.
   - Delay or cancel any connecting train.
4. **Evidence** (`/fog/evidence`): the three policies on 120 seeded synthetic journeys, plus a calibration chart.
5. On any journey: Plan B, Fog Score, Timeline (every report, assessment and alert), My transfer (luggage, wheelchair, platforms, buffer), **Share with family** (read-only link that can be revoked), Pause / Stop.

Background monitoring (optional): `python backend/scripts/monitor_journeys.py --interval 60` re-evaluates every active journey. Opening a journey or the notification centre also re-evaluates it.

## What is simulated (honestly)

- **The four fog-scenario trains** are fictional and marked "(sim)" everywhere: 09801 Delhi–Nagpur Express, 09811 Nagpur–Gondia Intercity, 09815 Delhi–Gondia Fog Special and 09817 Nagpur–Gondia Night Passenger. 12105 and 12859 use RailPulse's existing realistic (not official) timetables.
- **Fog** is a scenario setting (clear / patchy / dense over Mathura–Itarsi), not a weather feed.
- **Transfer times** at Nagpur, Gondia and Itarsi are labelled "a default estimate (not verified station data)".
- **History** for the uncertainty ranges is RailPulse's simulated past journeys. The spread is 1.25× the measured backtest error per distance bucket. 09817 deliberately has no history, to show the "no history" case.
- **Evidence** numbers come from seeded synthetic journeys. They show how the policies behave on that simulation, **not real-world accuracy**. The page says so.
- Scenario trains never appear in the public train list, station boards or operator lists.

### Evidence results (seeded, n = 120, 49 missed)

| Measure | Timetable | Delay tracker | Fog Mode |
|---|---|---|---|
| 2 h before arrival: missed connections being warned about | 0% | 76% | **96%** |
| 2 h before arrival: made connections being warned about | 0% | 9% | 28% |
| Missed connections warned about at least once | 0% | 88% | 100% |
| Made connections warned about at least once | 0% | 21% | 75% |
| Warning lead time | — | 308 min | 459 min |
| Probability error (Brier, lower is better) | 0.42 | 0.23 | **0.13** |
| Notifications per journey | 0 | 1.70 | 2.17 |

**The trade-off:** Fog Mode warns earlier and misses fewer broken connections. In exchange it warns on more connections that end up being made. Its advice in those cases is usually "prepare Plan B" or "wait for the next report", not "switch now".

Calibration is good at the low and high ends but uneven in the middle-high buckets. When a report is missing, the model can't tell a late train from a lost report. Its prior for a lost report is 15%, and this simulation loses reports more often. With real data, that prior should be learned per station.

## Architecture

```text
backend/app/engine/          pure functions, no database
  fog_config.py              every tunable number in one frozen dataclass
  uncertainty.py             leg state → samples (skewed error, missed-milestone mixture, shared fog, floors)
  transfer.py                station profile + platforms + traveller preset → transfer time range
  connection.py              P(miss), risk level with hysteresis, delay budget, counterfactual, evidence outcome
  fog_score.py               data confidence 0–100, Fog Mode on/off, reasons
  alternatives.py            Plan B ranking, labels, stable recommendation, Home-by, chance of being stranded
  decision_time.py           decision deadline, state, wait-or-act, action text
  alert_policy.py            what to notify, idempotency keys, cooldowns, quiet updates
  baselines.py               timetable / delay tracker / Fog Mode on identical synthetic journeys
backend/app/journeys.py      loads runs → leg states, evaluates a journey, stores assessments and alerts
backend/app/fog_lab.py       scenarios: shared paused clock, simulated crew, lab actions, Judge script
backend/app/routers/fog.py   /api/journeys, /api/alerts, /api/share, /api/fog/*
frontend/src/pages/          FogPages (home, plan, alerts, shared), JourneyPage, FogLab (+ Judge), Evidence
```

New tables (append-only where it matters):
- fog_scenarios, station_transfer_profiles
- protected_journeys, connection_assessments
- journey_alerts (unique idempotency key), journey_activity
- journey_share_links (only a hash of the token is stored)

Guests own journeys through an `X-Guest-Key` header kept in the browser; the server stores only its SHA-256.

### API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/journeys/candidates` | Connections you could protect among running trains |
| GET/POST | `/api/journeys` | My journeys / protect a connection |
| GET/PATCH | `/api/journeys/{id}` | Full assessment / transfer settings |
| POST | `/api/journeys/{id}/pause\|resume\|stop` | Controls |
| POST | `/api/journeys/{id}/switch` | Take Plan B (only a feasible alternative) |
| GET | `/api/journeys/{id}/timeline` | Reports, assessments, alerts, actions |
| POST/DELETE | `/api/journeys/{id}/share` | Create / revoke a family link |
| GET | `/api/share/{token}` | Read-only redacted view |
| GET | `/api/alerts` | Notification centre (`include_silent`) |
| POST | `/api/alerts/{id}/read`, `/api/alerts/read-all` | Read state |
| POST | `/api/fog/scenarios?kind=LAB\|JUDGE` | Start a scenario |
| POST | `/api/fog/scenarios/{id}/act`, `/api/fog/judge/{id}/next` | Lab action / next Judge moment |
| GET | `/api/fog/backtest`, `/api/fog/config` | Evidence, model settings |

## Tests

```text
backend: 137 passed (run the suite for the current count)
  10 AWS tests (tests/test_aws.py): SNS SMS/email through a fake client, idempotent delivery, limits,
    masking, failures recorded, both Lambda handlers, Lambda requirements in step
  37 engine tests (tests/test_fog_engines.py), including seeded invariant loops:
    a later Train 1, an earlier Train 2 or a longer transfer never lowers P(miss); staler data never
    raises confidence; the evidence rule; hysteresis; alert idempotency and cooldowns
  10 API tests (tests/test_fog_api.py): Judge story end to end, guest ownership, share links,
    pause/resume/stop, switch, validation, alerts idempotency, scenario trains hidden from public lists
  78 original RailPulse tests, unchanged and passing
frontend: npm run build succeeds
```

## On AWS

Fog Mode runs on AWS from one SAM template: `aws/template.yaml` with the SAM CLI, or `aws/console-template.yaml` from the AWS console alone, which also creates the database and secrets. Full guide: [aws/README.md](aws/README.md).

| Need | AWS service | Status |
|---|---|---|
| Run the FastAPI backend | AWS Lambda + Amazon API Gateway (HTTP API), Mangum | Built (`app/aws_lambda.py`) |
| Re-check journeys every minute | Amazon EventBridge Scheduler → Lambda running `monitor_once` | Built |
| SMS and email when the advice changes | Amazon SNS: SMS direct, email through a topic filtered by journey | Built (`app/notify.py`), with delivery records |
| Database | Amazon RDS for PostgreSQL, tables created by a one-time setup function (CloudFormation custom resource) | Built (`console-template.yaml`, `init_handler`) |
| Frontend hosting | Served by the API Lambda through API Gateway (`STATIC_DIR`), one address for site and API; Amplify Hosting also supported | Built, live |
| Lambda code and dependency layers | Amazon S3 | Built |
| Learn real transfer times and lost-report rates per station | Amazon S3 + Athena | Future |
| Secrets | AWS Secrets Manager: database password and login-token secret generated by AWS | Built (`console-template.yaml`) |

In the app, every journey has an **SMS & email** tab:
- add up to 3 contacts (shown masked), and send a test message;
- see each delivery (sent / failed / skipped) with its channel.

Without AWS credentials the local **log** driver records deliveries and sends nothing. The badge says so.
