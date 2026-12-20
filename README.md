# 🚆 RailPulse

**When will my train *really* reach my station, and who says so?**

Indian Railways passengers rarely know when a delayed train will actually arrive: a delay at one station ripples down the route, and trains also win time back where the timetable has slack. The person who knows best is the crew on the train. RailPulse gives the **train operator** a one-tap app to record arrivals and departures and to correct upcoming times. A **cascade engine** instantly recalculates every later station, and **passengers** see it live. **Nothing is ever overwritten**: every change is kept with who, what, when and why.

> Where Is My Train tells you where the train is. RailPulse tells you when it will reach *your* station, why, and who said so. And every update teaches the system the real running times.

> **New: Fog Mode.** Changing trains in winter fog? RailPulse watches both trains, says how likely you are to miss the change and how sure it is, tells you when you need to decide, and ranks a Plan B. Try **Fog Mode → Judge Mode** in the app. Details, simulated data and evidence: [FOG_MODE.md](FOG_MODE.md).

**Live on AWS:** https://r03a0bfd8c.execute-api.ap-south-1.amazonaws.com (click *Guided demo*, then *Fog Mode → Judge Mode*)

## Architecture
![RailPulse Fog Mode low-level architecture on AWS](assets/architecture.png)

1. **Client:** the React app calls `/api/...` over HTTPS with a JWT bearer token.
2. **Amazon API Gateway (HTTP API)** forwards every request (`ANY /{proxy+}`, `GET /`) to **AWS Lambda**.
3. **Lambda** runs the FastAPI app through Mangum and also serves the website files, so one address serves both.
4. **Routers → services → Fog Engine:** the engine (pure Python, seeded) samples both trains 1,000 times with shared fog, works out the transfer time, the chance of missing the change, the Fog Score, Plan B and the decide-by time.
5. **Amazon RDS for PostgreSQL** stores trains, reports, journeys, assessments, alerts and deliveries. **AWS Secrets Manager** generates the database password and the login secret.
6. **Amazon EventBridge Scheduler** runs the monitor function every minute, so watched journeys are re-checked even when nobody has the app open.
7. When the advice changes, an alert is recorded and **Amazon SNS** emails it to the confirmed subscribers of that journey only (filter policy on the journey id).
8. Everything is created by one **AWS SAM / CloudFormation** template; code and dependency layers are uploaded to **Amazon S3**. Steps: [aws/README.md](aws/README.md).

## Elevator pitch
Every day, millions of Indian Railways passengers wait without knowing when their train will really reach their station: a delay at Agra may ripple to Nagpur, or be won back where the timetable has spare time. The person who knows best is the crew on the train. **RailPulse gives the train manager a one-tap app** to record arrivals and departures and correct upcoming times. A **cascade engine** recalculates every later station instantly, including time the train can make up, and **passengers see it live, no account needed**. Every change is kept forever with who made it and why, which builds trust today and a dataset for predicting delays tomorrow.

| | |
|---|---|
| **Problem** | Arrival times can't be trusted; delays cascade or recover unpredictably; crew knowledge ("this section always runs faster") is never captured. |
| **Personas** | Train manager (writes, on a moving train, needs speed) · passenger (reads, wants "when at *my* station?"). |
| **Solution** | Crew-reported milestones + slack-aware cascade engine + next-station check + live passenger view + append-only trail. |
| **Why now** | The crew is the most trusted source and already knows; every update becomes training data for real prediction. |
| **Metrics** | ETA error 60 min before arrival · time from tap to passenger screen (< 10 s) · operator taps per station (≤ 2). |

## Live demo
- App on AWS: **https://r03a0bfd8c.execute-api.ap-south-1.amazonaws.com** (Lambda + API Gateway + RDS, Mumbai region)
- Earlier deployment of the core app: https://rail-pulse-lilac.vercel.app (Vercel + Neon)
- Demo password for all accounts: `railpulse123`

Opening the link shows the **login page first**, with three separate doors:
- **Loco pilot app**: the app as a train manager would get it (12722 Dakshin Express). Only what is needed to run the journey: the big *Arrived / Departed* button, the next-station check, estimates, corrections and the changes trail. **No demo controls** (no journey clock, no test lab, no shortcuts). Because nobody can wait 24 hours, this practice journey's clock moves to each event as you report it; on a real train every tap records the real time.
- **Guided demo** (about 2 minutes): its own fresh journey of 12722 with one instruction at a time, and the button to tap glows yellow. Nothing moves by itself, so you never wait.
- **Continue as a passenger (no account)**: read-only live times.

The other demo accounts and email login are one tap further down. Demo pages have a black, striped **DEMO** header; the crew app never shows demo controls.

### The guided demo (7 steps)
1. Report **Agra 30 minutes late** (tap **+30 late**).
2. Watch every station ahead change: changed times are ringed with their old value ("was 12:35"), and the delay shrinks where the timetable has spare time (Agra +30 → Jhansi +23 → Itarsi +7 → Nagpur on time).
3. Leave Agra with the big button.
4. Answer the **next station check** (Looks right / Change).
5. **Fix a mistake**: correct the Agra arrival. The old time is kept, never overwritten.
6. Open **Changes**: who changed what, when and why.
7. Open **Passenger view**: the same times, read-only.

### Then, if you have time
- **Self-reporting trains** (Demo page → *Watch a simulated crew*): **12105 Vidarbha** or **12859 Gitanjali**. Nothing to tap: a simulated crew reports the journey by itself on a fast **journey clock** (1 real minute = 2 or 4 journey hours).
- **Test lab:** press **Run every case**. There are 23 cases: on time, absorbed, partly recovered, delay appears later, early at passenger and technical stops, estimates, needs-review, no report, correction, double tap, overnight, wrong order, append-only, roles, private demo, archived. Each builds a real journey and **recomputes the numbers independently** to check the engine.
- **How it works:** the rule, a live what-if calculator with the working at every station, the learned section times, and a backtest of how far off each forecasting method was.

| Account | Email (password `railpulse123`) | What it shows |
|---|---|---|
| Train manager, 12722 Dakshin Express | `op.dakshin@railpulse.demo` | You drive it: Agra due in 10 min |
| Train manager, 12951 Mumbai Rajdhani | `op.rajdhani@railpulse.demo` | 7 h in, delays recorded, a crew estimate for Kota |
| Train manager, 12002 Bhopal Shatabdi | `op.shatabdi@railpulse.demo` | Leaves New Delhi in 15 min |
| Train manager, 12105 Vidarbha Express | `op.vidarbha@railpulse.demo` | Simulated crew: late start, a warned signal failure, a typo corrected. **Take over** any time |
| Train manager, 12859 Gitanjali Express | `op.gitanjali@railpulse.demo` | Simulated crew, 31 h: a delay that appears later, an estimate that becomes impossible (needs review), a technical halt |
| Admin | `admin@railpulse.demo` | Every train |
| Passenger | `passenger@railpulse.demo` (or no account) | Read-only |

**The journey clock (demo only, never in the crew app or the passenger view).** Real trains run on the real clock. You never need to press Play: reporting moves the clock to that moment. Play lets time run by itself, to see what happens when nobody reports or to watch a simulated crew. In the demo each journey has its own clock so a 31-hour journey can be watched in minutes: **Play / Pause**, speed **×1 to ×480**, **Next event** (jump to just before the next thing that happens) and **Restart**. The engine never knows: it only ever receives "now". A tap on a simulated clock may say *when* it happened; the clock moves forward to it. Simulated-crew journeys start when someone first opens them.

**Private demos.** Every browser gets its own copy of every journey (a 6-letter demo code), so two reviewers testing at the same time never see each other's taps. The operator and passenger tabs of one browser share it; `/join/CODE` opens the same demo on another device (Demo header → *Demo code*).

**Design.** Built to look like the railway it serves: Indian Railways navy, yellow station nameboards with Hindi and English names, a platform-style display board for each station, and signal-lamp colours for lateness everywhere (green on time, yellow up to 15 min late, red beyond). Big condensed numerals for times, one big button for the crew, and a route strip on every train card showing where the train is.

## How it works (one minute)
- **Map:** each train's timetable stores, per section, the *scheduled* and *fastest possible* run, and per station the *scheduled* and *shortest possible* halt. The difference is **slack**: time a late train can win back.
- **Memory:** from earlier journeys of the same train, RailPulse learns the **typical** time each section and halt really takes when the train is running late (median of the latest late runs; on-time runs are ignored because an on-time train has no reason to hurry). Every "Arrived"/"Departed" tap adds to it.
- **Sensor:** the operator records `Arrived` / `Departed` (one tap), or estimates a future time with a reason.
- **Calculator:** after every input, one forward pass recalculates every later station:
  - late → lateness shrinks by the slack while running and at stations (never below on-time). The time shown is the **likely** one (typical figures); the **best case** (fastest figures, every spare minute won back) is shown next to it when it is earlier. Crew estimates are still checked against the fastest figure.
  - early → stays early, but **never leaves a passenger station before its scheduled time**
  - precedence: **actual > crew estimate > calculated > timetable**
  - an estimate that becomes impossible is **flagged for review**, never silently replaced
  - an event that should have happened but wasn't reported is pushed to "now" (**the clock is an input**)
- **Diary:** `run_events` (what people did) and `eta_revisions` (how every expected time changed, and which event caused it) are **append-only, enforced by database triggers**. Corrections are new rows that point to the old one.
- **Explained:** every expected time carries its working ("left Jhansi 39 late; timetable allows 280 min, late trains need 268, so 12 can be won back: 27 late"), shown under *How has this time changed, and why?*
- **Measured:** a backtest replays past journeys and scores the timetable, the best case and the likely time against what really happened (leave-one-out). On the demo's simulated history: about 41, 15 and 1.6 minutes average error.

Full rules and every edge case: [SPEC.md](SPEC.md).

## Stack
| Part | Tech |
|---|---|
| Backend | Python 3.12/3.13, **FastAPI**, SQLAlchemy 2, Pydantic, PyJWT, bcrypt; Mangum on AWS Lambda |
| Engine | Pure Python function `recompute(plan, facts, now)`, no I/O, fully unit-tested |
| Fog engine | Pure Python, seeded Monte Carlo (1,000 samples): uncertainty, transfer, connection risk, Fog Score, Plan B, decide-by, alert policy |
| Database | **PostgreSQL** (Amazon RDS on AWS, or Neon), SQLite locally; append-only triggers on history tables |
| Frontend | React 18, Vite, Tailwind CSS 4, React Router 7, lucide icons; polls every 5 s |
| Hosting | **AWS**: API Gateway + Lambda (API and website), RDS PostgreSQL, EventBridge Scheduler, SNS email alerts, Secrets Manager, S3, all from one SAM/CloudFormation template. Vercel + Neon also supported |
| Tests | pytest (137 backend tests), cfn-lint on both AWS templates |

## What is mocked
- **Timetables** for 3 trains (12722 Dakshin Express, 12951 Mumbai Rajdhani, 12105 Vidarbha Express): realistic, not official.
- **Fastest run / shortest halt** per section: estimates (~90–95% of scheduled, plus known slack such as Chandrapur → Ballarshah: 33 min scheduled, ~10–13 min actual). An actual run faster than our "fastest" is flagged as a learning signal.
- **Past journeys** (10 per train) are **simulated** so the typical section times have something to learn from. They are stored exactly like reported journeys (archived runs with actual times), so in production the history is simply what crews reported. Demo and test-lab journeys never teach the model.
- **Demo only:** the journey clock, the simulated crew on 12105 and 12859, and private demos per browser. Five trains with realistic (not official) timetables, including an overnight 31-hour journey and one technical halt (Chakradharpur, crew change).
- **Demo journeys** are created relative to the current time so the demo works at any hour. *Start every journey again* (bottom of the Demo page, or Demo header → Demo code) archives old runs (never deletes them) and starts new ones. After `DEMO_AUTO_RESET_MINUTES` (default 60, `0` = off) without anyone using a demo, its next visit does this automatically. A unique row in `demo_refreshes` makes sure only one request refreshes, even with several serverless instances.
- **Users** are seeded. Passengers can self-register; operators are created by the railway.
- **Connectivity:** operators are assumed online; an offline queue is future work.

## Run locally
```bash
# backend (SQLite, demo data created automatically)
cd backend
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q                                  # engine, learning, simulation, test lab and API tests
DATABASE_URL= uvicorn app.main:app --reload --port 8000   # empty DATABASE_URL = local SQLite even if .env points at Neon

# frontend (new terminal)
cd frontend
npm install
npm run dev                                # http://localhost:5173
```

## Deploy on AWS
Two templates in [aws/](aws/README.md):
- `aws/console-template.yaml`: deploy from the AWS console alone (upload the zips to S3, create the CloudFormation stack). This is how the live demo was deployed.
- `aws/template.yaml`: for the AWS SAM CLI (`sam build && sam deploy --guided`).

## Deploy (Vercel + Neon)
1. Create a Neon project; copy the **pooled** and **direct** connection strings.
2. Put them in `.env` as `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct), plus a `JWT_SECRET`.
3. `cd backend && python -m scripts.init_db` creates tables, append-only triggers and demo data in Neon.
4. Import the GitHub repo in Vercel (or run `vercel --prod` from the repo root). Set env vars `DATABASE_URL` (pooled), `JWT_SECRET`, `ENVIRONMENT=production` (optional: `DEMO_AUTO_RESET_MINUTES`). Deploy.
   - After a schema change, run `python -m scripts.init_db` again. It only adds missing tables and never drops data.
   - `vercel.json` builds the frontend, routes `/api/*` to `api/index.py` (FastAPI), and pins the function to `sin1` (Singapore) next to the Neon database (`ap-southeast-1`). Change both together.
   - `.vercelignore` keeps `.env` and local files out of CLI uploads.
   - `"framework": null` in `vercel.json` forces the **Other** preset. Vercel otherwise auto-detects FastAPI and routes every request (including the frontend) to the Python app with the rewritten path, so everything returns 404.

## API (all under `/api`, JWT bearer auth)
| Method | Path | Who |
|---|---|---|
| POST | `/auth/login`, `/auth/register`; GET `/auth/me` | anyone |
| GET | `/runs`, `/runs/{id}`, `/runs/{id}/trail`, `/runs/{id}/stops/{seq}/history?kind=arr`, `/runs/{id}/export` | anyone (no account needed) |
| GET | `/stations?q=`, `/stations/{code}/board` | anyone (no account needed) |
| GET | `/trains`, `/insights/{train}` (learned figures + backtest); POST `/whatif` | anyone (read-only maths) |
| GET | `/operator/runs` | operator (own) / admin (all) |
| POST | `/operator/runs/{id}/preview` (no write), `/operator/runs/{id}/events`, `/operator/runs/{id}/takeover` | assigned operator / admin |
| POST | `/sandbox`; GET `/sandbox/{code}`; POST `/sandbox/reset` | demo: private demos |
| POST | `/runs/{id}/clock` (play, pause, speed, skip), `/runs/{id}/restart` | demo: anyone in that demo |
| GET | `/lab`; POST `/lab/{case}` | demo: test lab |
| POST | `/admin/demo/reset` | operator / admin |
| GET/POST | `/journeys`, `/journeys/{id}`, `/journeys/{id}/timeline`, `/journeys/{id}/switch`, `/journeys/{id}/share`, `/share/{token}` | Fog Mode: protected journeys, family link |
| GET/POST | `/alerts`, `/journeys/{id}/contacts`, `/notify/status` | Fog Mode: alerts and email contacts |
| GET/POST | `/fog/scenarios`, `/fog/judge/{id}/next`, `/fog/backtest`, `/fog/config`, `/fog/monitor` | Fog Mode: Fog Lab, Judge Mode, evidence, monitor |

Requests carry the private demo as an `X-Sandbox` header (no header = the shared `DEMO` demo). Changes to a journey of another demo are refused (403); reading is allowed.

## Product metrics we would track
- ETA error at 60 minutes before arrival (forecast vs actual)
- Time from operator tap to passenger screen (< 10 s)
- Operator effort: taps per station (target ≤ 2)
- Share of stations with a crew update; share of estimates that needed review

## Roadmap
Offline queue for operators · SMS alerts in production (built, needs an SMS-enabled AWS account) · real visibility data for fog · learn by time of day and season, and let typical times also predict delays that grow · station-master persona · cross-train conflicts (platform/track capacity) · GPS/RTIS feed as an extra sensor.

## Team
| Member | Role | Key deliverables |
|---|---|---|
| **Team lead** | Fog Mode engine | Uncertainty model, Monte Carlo connection risk (1,000 samples, shared fog), Fog Score, Plan B ranking, decide-by and wait-or-act, alert policy, Judge Mode story, Evidence backtest against two simpler approaches |
| **Team member** | Core platform | Crew reporting app (one-tap arrived/departed, corrections), slack-aware cascade engine, learned section times, append-only history with database triggers, passenger live views and station boards, 23-case test lab, login and roles |
| **Team member** | Cloud, alerts and experience | AWS architecture and deployment (SAM, Lambda, API Gateway, RDS, EventBridge Scheduler, Secrets Manager, S3), SNS email alerts and family share links, Fog Mode pages (journey view, Fog Lab), architecture diagram, demo video |
| **Together** | Product and quality | Problem framing for winter fog, data model, testing and review of every flow, submission |
