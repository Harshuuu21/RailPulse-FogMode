# MASTER DEVELOPMENT PROMPT — v2

# RailPulse 2.0 — Fog Mode
## Uncertainty-Aware Intelligent Railway Journey Protection

> **How to read v2.** This is your original master prompt with its structure and wording kept.
> - **🆕 v2** marks something new.
> - **✏️ v2** marks something changed or fixed. The reason is given in italics.
> - Unmarked text is your original.

### v2 change summary

| # | Change | Where | Tier |
|---|---|---|---|
| 1 | **Delay Budget**: the extra delay the connection can still absorb, as the main dashboard number | §6.5, §16 | Must |
| 2 | **Wait or Act**: Last Safe Decision Time knows when the next train report is due and whether it could change the decision | §10.4A | Must |
| 3 | **Uncertainty model**: spread grows with silence, a missed milestone is evidence, shared fog factor, originating vs through trains, best-case floor | §6.2, §8.5 | Must |
| 4 | **Fog Score consistency**: the score and the ETA range come from one uncertainty state | §8.3 | Must (fix) |
| 5 | **Home-By**: P50/P90 arrival home and stranding risk, simulated over the Plan B chain | §9.3A | Must |
| 6 | **Split state enums**: risk, outcome and lifecycle kept separate | §6.1 | Must (fix) |
| 7 | **LSDT formula** defined | §10.3 | Must (fix) |
| 8 | **Plan B weights** without double-counting confidence | §9.3 | Must (fix) |
| 9 | **Core alert rule**: notify when the recommended action changes | §11.1 | Must (fix) |
| 10 | **"What would change this"** counterfactual on every risk card | §6.6, §22 | Must |
| 11 | **Judge Mode** plus **baseline side-by-side** in the UI | §20A, §20B | Must |
| 12 | **Priority tiers** Must / Should / Could, plus a vertical-slice build order | §2A, §28 | Must |
| 13 | **Family share link**: "Someone is waiting for me" | §11.6, Page 9 | Should |
| 14 | **Transfer presets**: luggage, elderly, wheelchair, children | §7 | Should |
| 15 | **Cold-wait awareness**: long late-night waits | §9.3, §9.5 | Should |
| 16 | **Invariant tests** and a **calibration chart** | §25, §26 | Should |
| 17 | **AWS mapping table** for the later migration | §27 | Should |
| 18 | **Passenger as a sensor**: "My train is at X now" | §11.7 | Could |
| 19 | **Hindi + English** alert templates | §11.3 | Could |
| 20 | **Offline last assessment (PWA)** | §24 | Could |
| 21 | **3-minute demo video script** | Part M | Must |

---

## 1. ROLE AND OBJECTIVE

Act as a senior full-stack software engineer, software architect, predictive analytics engineer, database engineer, UI/UX designer and quality assurance engineer.

You are working on an existing application called RailPulse.

Your objective is to extend the existing application into a complete, intelligent railway connection protection platform called RailPulse Fog Mode.

Do not create a separate application. Do not rebuild the existing project from scratch.

Inspect the entire existing repository, understand its architecture, preserve its existing functionality and implement the new features as a fully integrated extension.

The final application should not merely track individual trains. It should:

* Predict whether a passenger can catch a connecting train.
* Understand when railway information is unreliable.
* Make intelligent decisions under uncertain conditions.
* Identify alternative connecting services.
* Determine when passengers should take action.
* Generate timely, actionable notifications.
* Continue monitoring journeys independently of the frontend when the monitoring worker is running.
* 🆕 v2: Tell the passenger how much more delay the connection can absorb (Delay Budget).
* 🆕 v2: Tell the passenger whether to **wait for the next update** or **act now** (Wait or Act).
* 🆕 v2: Tell the passenger when they will realistically get home, including what happens if a train is missed (Home-By).
* 🆕 v2: Let the people waiting for the passenger follow the journey through a read-only share link.

Product name: RailPulse — Fog Mode
Product positioning: Intelligent Predictive Railway Journey Protection

Primary tagline:
Don't just track your train. Protect your entire journey.

Secondary tagline:
Never miss the next move.

🆕 v2: **The one question every screen must answer first:** *"Do I need to do anything right now?"*

## 2. ORIGINAL HACKATHON PROBLEM STATEMENT

A passenger is taking two trains home, and the first train is running late.

The passenger should be able to enter both legs of the journey and receive a warning if their connection is at risk, along with the next available service they could take.

The difficult part is deciding when to send an alert when train updates are patchy and the time required to change platforms varies.

The application must solve this problem using predictive intelligence, uncertainty-aware calculations and proactive journey recovery rather than simple train delay notifications.

The three primary innovations are:

1. Fog Score — Intelligence when data is missing.
2. Smart Plan B Engine — Intelligent alternative journey recommendations.
3. Last Safe Decision Time — Proactive passenger decision intelligence.

All three systems must work together as part of a single connected journey protection platform.

🆕 v2: **Supporting innovations** (they make the three primary ones understandable at a glance):

4. **Delay Budget**: "Your connection survives up to +14 min more delay."
5. **Wait or Act**: "No need to decide yet. The next update is due before your deadline."
6. **Home-By**: "90% chance you're home by 12:15."
7. **Someone is waiting**: a live, read-only share link for family.

🆕 v2: **Winter theme tie-in.** Fog delays in north India are a winter problem. Late-night waits at an interchange in the cold, and family members doing 2 AM pickups, are the human story. Every demo and every piece of writing should come back to one person in one winter moment.

### 🆕 v2 — 2A. PRIORITY TIERS

*Why: the original says "implement everything" with no order of importance. Without tiers, nothing is demo-ready until everything is done.*

Build so that a complete, demo-ready **Must** path exists before any **Should** or **Could** work starts. Never leave a Must feature half-finished to start a Should feature.

**MUST: the demo-critical path**
- Journey planner (two legs, interchange, transfer preset, buffer)
- Connection risk engine (Monte Carlo + uncertainty model + Delay Budget + counterfactual)
- Fog Score (consistent with the uncertainty model) + automatic Fog Mode
- Smart Plan B (discovery, feasibility, ranking, Home-By, switching)
- Last Safe Decision Time + Wait or Act
- Alert engine (action-change rule) + in-app notification centre
- Standalone monitoring worker (one-shot and loop)
- Shared journey clock + Fog Mode Simulation Lab
- Judge Mode + baseline side-by-side
- Journey Protection Dashboard

**SHOULD**
- Family share link
- Transfer presets (luggage, elderly, wheelchair, children)
- Cold-wait awareness
- Journey Intelligence Timeline page with charts
- Connection backtest with calibration chart
- Invariant (property) tests
- AWS mapping documentation

**COULD**
- Passenger-as-sensor reports
- Hindi + English alert templates
- Offline last assessment (PWA)
- Optional SMTP email delivery
- Browser notifications

## 3. STRICT DEVELOPMENT CONSTRAINTS

Follow these constraints throughout implementation:

* Do not integrate AWS services at this stage.
* Do not implement Amazon EventBridge.
* Do not implement AWS Lambda.
* Do not implement Amazon DynamoDB.
* Do not implement Amazon SNS.
* Do not introduce AWS SDKs, IAM or cloud infrastructure.
* Do not migrate the existing database.
* Retain the existing React and Vite frontend.
* Retain the existing Python FastAPI backend.
* Retain SQLAlchemy ORM.
* Maintain compatibility with PostgreSQL, Neon and the existing local SQLite development environment.
* Preserve existing authentication and authorization.
* Preserve the passenger, operator and administrator roles.
* Preserve the existing private demo sandbox architecture.
* Preserve existing train tracking, station boards, operator reporting, historical learning, audit history and simulation functionality.
* Maintain compatibility with the existing Vercel deployment configuration wherever practical.
* Do not introduce unnecessary external APIs or paid services.
* Do not introduce a chatbot or external generative AI model.
* Do not introduce hardcoded prediction results in the frontend.
* Do not create non-functional buttons or placeholder pages.
* All intelligence calculations must originate from the backend.
* All features must be properly integrated with the existing repository.

The architecture must remain modular and provider-independent so that individual components can later be migrated to AWS without rewriting their business logic.

Do not implement that migration now.

Implement the complete working system. Do not stop after providing an architecture plan, pseudocode or UI mockup.

🆕 v2: **Note for later.** Using AWS will be mandatory and must be visible in the demo video when this is entered in the hackathon. Every boundary in Part K must make the later migration take about a day, not a rewrite.

## 4. EXISTING REPOSITORY ANALYSIS

Before making changes, inspect the complete existing repository.

Identify the existing architecture, dependencies, database models, authentication flow, frontend routes, backend APIs, prediction logic and simulation functionality.

Pay particular attention to the following existing files and directories, verifying their actual paths before making changes.

**Backend**

* backend/app/main.py
* backend/app/models.py
* backend/app/services.py
* backend/app/db.py
* backend/app/config.py
* backend/app/deps.py
* backend/app/security.py
* backend/app/seed.py
* backend/app/clock.py
* backend/app/autopilot.py
* backend/app/lab.py
* backend/app/insights.py

**Existing prediction engines**

* backend/app/engine/cascade.py
* backend/app/engine/learn.py
* backend/app/engine/explain.py
* backend/app/engine/backtest.py

**Existing API routers**

* backend/app/routers/passenger.py
* backend/app/routers/operator.py
* backend/app/routers/admin.py
* backend/app/routers/auth.py
* backend/app/routers/demo.py

**Frontend**

* frontend/src/App.jsx
* frontend/src/auth.jsx
* frontend/src/lib.js
* frontend/src/index.css
* frontend/src/pages/PassengerHome.jsx
* frontend/src/pages/TrainView.jsx
* frontend/src/pages/StationBoard.jsx
* frontend/src/pages/OperatorConsole.jsx
* frontend/src/pages/OperatorHome.jsx
* frontend/src/pages/Lab.jsx
* frontend/src/pages/DemoHome.jsx
* frontend/src/pages/HowItWorks.jsx
* frontend/src/components/

**Documentation, configuration and tests**

* README.md
* SPEC.md
* backend/tests/
* requirements.txt
* vercel.json
* .env.example

Reuse the existing:

* Cascade prediction engine.
* Historical learning engine.
* Train and station database.
* Authentication system.
* API request helpers.
* Database session management.
* Simulation infrastructure.
* Frontend components.
* Design system.
* Operator event reporting.
* Prediction explanation engine.
* Audit history.

Do not duplicate existing business logic.

Identify any existing defects or architectural limitations that directly affect the new functionality and address them without introducing unrelated breaking changes.

🆕 v2: **Integration points to reuse specifically:**
- `cascade.recompute(...)` gives the **likely** ETA, which is the centre of the distribution.
- `cascade.best_case(...)` gives the **fastest physically possible** ETA, which is the hard **lower bound** of the distribution (§6.2).
- `TimePoint.clock_adjusted` already marks "should have happened but wasn't reported". This is the trigger for the missed-milestone evidence rule (§8.5).
- `engine/backtest.py` already measures forecast error **by horizon** (next station, 2–4 ahead, 5+ ahead). Fit σ₀ and the uncertainty growth rate q from these residuals (§8.5).
- `RunEvent` (append-only) with `client_event_id` gives idempotency for simulation and passenger reports.
- `clock.py` journey clock: extend it to the shared journey clock (§19). Don't replace it.

---

# PART A — CORE JOURNEY PROTECTION FOUNDATION

## 5. TWO-TRAIN JOURNEY PLANNER

Introduce a new passenger-facing feature called Protect My Journey.

Allow passengers to enter:

* Journey date.
* First train number or name.
* Origin station.
* Interchange station.
* Connecting train number or name.
* Final destination.
* Estimated platform transfer duration.
* 🆕 v2: Transfer preset (§7): travelling light / heavy luggage / with elderly person / wheelchair user / with young children.
* Additional safety buffer.
* Notification preferences.
* 🆕 v2 (Should): "Someone is waiting for me": optionally create a family share link (§11.6).

Provide searchable train and station selection using the existing database.

Automatically filter possible interchange stations based on the selected train routes.

Automatically filter connecting trains that serve both the interchange station and the final destination.

Show an initial connection assessment before journey protection is activated.

🆕 v2: The initial assessment must show the **Delay Budget**, **risk level**, **Home-By (P50/P90)** and the number of **feasible Plan B services**. That lets the passenger see the product's value before activating protection.

### 5.1 Journey validation

Validate that:

* Both train runs exist.
* Both trains serve the selected interchange station.
* Passenger alighting is permitted from the first train at the interchange.
* Passenger boarding is permitted on the second train.
* The origin occurs before the interchange on the first train's route.
* The destination occurs after the interchange on the second train's route.
* The selected journey dates are valid.
* Both train runs belong to the appropriate sandbox or authorized data scope.
* Overnight and multi-day journeys are handled correctly.

If the selected connection is already at risk, allow the passenger to inspect the journey and receive alternatives instead of silently rejecting it.

### 5.2 Journey management

Allow registered users and guest passengers to:

* Create a protected journey.
* View active journeys.
* View upcoming journeys.
* Edit journey preferences.
* Pause monitoring.
* Resume monitoring.
* Cancel monitoring.
* Confirm a successful connection.
* View completed journeys.
* View previous journeys.
* Delete or archive journeys according to the retention policy.

Guest journey access must use securely scoped guest credentials or equivalent secure authorization.

Do not expose private journeys through predictable IDs.

## 6. DYNAMIC CONNECTION RISK ENGINE

Create a pure Python connection intelligence engine that consumes predictions from the existing RailPulse cascade engine.

The engine must monitor both trains independently.

Use:

* Predicted arrival of Train 1 at the interchange station.
* Predicted departure of Train 2 from the interchange station.
* Current delays of both trains.
* Historical travel-time variation.
* Estimated transfer duration.
* Additional passenger-selected safety buffer.
* Data freshness.
* Prediction uncertainty.
* Confirmed arrival and departure events.
* Platform information when available.
* 🆕 v2: Whether Train 2 **originates** at the interchange or **passes through** it (§6.2).
* 🆕 v2: Whether both trains run through the same fog-affected region (§6.2).

Calculate:

* Available Transfer Time = Predicted Departure of Train 2 − Predicted Arrival of Train 1.
* Required Transfer Time = Estimated Transfer Duration + Additional Safety Buffer.
* Connection Safety Margin = Available Transfer Time − Required Transfer Time.

A negative safety margin indicates that the estimated transfer window is insufficient.

Do not assume that the connecting train is always on time.

If the second train is delayed, immediately reassess the connection.

If the first train recovers time through the existing cascade engine, reassess the connection.

### ✏️ v2 — 6.1 Connection states (split into three independent enums)

*Why: the original list mixed risk levels, outcomes and lifecycle in one enum, while also asking to keep them separate. One enum can't do both.*

**RiskLevel** (prediction, from miss probability; §6.3):
`LIKELY_SAFE`, `WATCH`, `AT_RISK`, `HIGH_RISK`, `CRITICAL`, `UNKNOWN`

**ConnectionOutcome** (evidence-based facts only):
`PENDING`, `CONNECTION_CONFIRMED`, `MISSED_CONFIRMED`

- `MISSED_CONFIRMED` requires evidence. Either Train 2 has an ACTUAL departure before Train 1's ACTUAL arrival plus the minimum transfer, or the passenger confirms the miss.
- A predicted miss is never `MISSED_CONFIRMED`. It is `RiskLevel = CRITICAL` with the explanation "predicted, not confirmed".

**JourneyStatus** (lifecycle):
`ACTIVE`, `PAUSED`, `COMPLETED`, `CANCELLED`, `ARCHIVED`

Keep journey lifecycle status, risk classification and data-confidence classification separate. The three enums are stored in separate columns.

Do not present a predicted missed connection as a confirmed missed connection without supporting evidence.

### 6.2 Probabilistic connection prediction

Implement a lightweight Monte Carlo simulation or equivalent statistical method.

Generate possible values for:

* First train arrival.
* Second train departure.
* Passenger transfer duration.

For each simulation, determine whether:

First Train Arrival + Required Transfer Time > Second Train Departure.

Calculate the estimated missed-connection probability from the proportion of unsuccessful simulated connections.

Use approximately 1,000 samples as a configurable starting point.

Use historical prediction errors and travel-time observations where sufficient evidence exists.

If historical evidence is insufficient, use configurable and explicitly documented fallback assumptions.

Support deterministic random seeds for reproducible testing.

Account for shared disruptions when there is evidence that both trains are affected by the same railway conditions.

If a meaningful numerical probability cannot be calculated, return an unknown or uncertain assessment rather than fabricating precision.

Do not present simulation-derived probabilities as validated real-world predictions.

🆕 v2 — **The sampling model** (all parameters centrally configurable and documented):

1. **Centre.** Each train's sampled time is centred on the cascade engine's **likely** ETA. Never re-implement the cascade.
2. **Right-skewed error.** Train delays skew late. Sample the error from empirical residual quantiles where there is enough history. Otherwise use a documented skewed fallback, for example a shifted lognormal.
3. **Hard floor.** A sample can never be earlier than the cascade **best case** (the fastest physically possible time). For Train 2 at a commercial stop, it can never depart before its scheduled departure.
4. **Spread grows with silence.** σ(Δt) = √(σ₀² + q·Δt), where Δt = minutes since the train's **last meaningful observation** (§8.2A) and σ₀ and q come from backtest residuals by horizon. With no history, use the documented fallback values.
5. **Missed milestone as evidence.** If the train's expected arrival at an intermediate station has passed without a report, then with probability `1 − r` (where r = configurable probability that a real arrival goes unreported) the sample is conditioned on "has not yet arrived there". The sample is shifted later than now plus the remaining minimum run time.
6. **Shared fog factor.** For each sample, draw one shared fog severity `Z`. Each train's delay gets `β_train · Z` plus its own independent noise. `β > 0` only when that train's remaining route passes through the scenario's fog-affected region (a configurable set of stations, or a simulation-scenario fog intensity). With `β = 0` the trains are independent.
7. **Originating vs through trains.** If Train 2 **originates** at the interchange, its departure spread is small (departure-punctuality prior) and it gets no upstream fog. If it **passes through**, it inherits its own upstream uncertainty and fog.
8. **Transfer duration.** Sample from the transfer profile range (§7), including the preset.
9. **Common random numbers.** Use the same seed and sample set when comparing the original connection, the alternatives and Delay Budget shifts, so that differences come from the inputs and not from noise.
10. **Caching.** Recompute only when an input hash changes (observations, clock bucket, preferences, scenario). Never cache in a way that makes data appear fresher than its observations.

### 6.3 Risk classification thresholds

Use the following configurable starting thresholds:

* 0–19%: Likely Safe.
* 20–39%: Watch.
* 40–69%: At Risk.
* 70–89%: High Risk.
* 90–100%: Critical.

These are prototype thresholds and must be centrally configurable.

All classifications must be calculated by the backend.

🆕 v2: Classification uses **hysteresis**. Moving **up** a level needs the probability to cross the threshold. Moving **down** needs it to drop below the threshold minus a configurable band (default 5 points). This stops a journey bouncing between WATCH and AT_RISK at 39–41%.

### 6.4 Example assessment

* First train expected arrival: 09:23 AM.
* Connecting train expected departure: 09:30 AM.
* Available transfer time: 7 minutes.
* Required transfer time: 12 minutes.
* Connection safety margin: −5 minutes.

The system should assess the connection as potentially unsafe, calculate uncertainty and determine whether an alert or alternative recommendation is appropriate.

### 🆕 v2 — 6.5 Delay Budget (hero metric)

*Why: a probability is hard to feel. "You can absorb 14 more minutes" is instantly understood and changes visibly on every event, which makes it ideal for the dashboard and the video.*

**Definition.** Delay Budget = the largest extra delay Δ (in minutes) that can be added to Train 1's current predicted interchange arrival while the miss probability stays **below the AT_RISK threshold**.

* Compute it by bisection over Δ, re-running the Monte Carlo with **common random numbers** (§6.2, point 9). Cap the search (for example 0–240 min).
* If the connection is already at or above AT_RISK, the Delay Budget is **negative**. Show it as "Over budget by N min".
* Also return the **point Delay Budget** (= Connection Safety Margin) for the explanation text.
* If the probability is UNKNOWN, the Delay Budget is unknown. Never invent one.

**Display.** "Your connection survives up to **+14 min** more delay on Train 1." Add a small meter: green while the budget is comfortably positive, amber near zero, red when negative.

### 🆕 v2 — 6.6 "What would change this" (counterfactual)

Every risk assessment returns **one** counterfactual sentence, computed and never hardcoded. Choose the most informative of:

* "If Train 1 loses **N more minutes** before {next station}, this becomes **{next level up}**." (from the Delay Budget search)
* "If Train 2 is delayed by **N minutes**, your original connection becomes Likely Safe again."
* "If your transfer takes **N minutes longer**, this becomes {level}."

## 7. BASIC PLATFORM TRANSFER ESTIMATION

Implement a lightweight transfer-time calculator.

Do not build an advanced station digital twin or indoor navigation system at this stage.

Support:

* Same-platform transfers.
* Different-platform transfers.
* Unknown platform assignments.
* Passenger-defined walking duration.
* Station-specific default transfer durations.
* Boarding buffers.
* Additional safety buffers.
* Transfer-time uncertainty ranges.
* 🆕 v2: **Transfer presets** (Should). Each preset multiplies or extends the base transfer duration and widens its range. All values are configurable and documented:
  * Travelling light: ×1.0
  * Heavy luggage: ×1.3
  * With elderly person: ×1.6
  * Wheelchair user: ×2.0, plus "lift/ramp availability not verified"
  * With young children: ×1.4

When the platform assignment is unknown, apply a conservative configurable fallback.

Explain why the fallback is being used.

Store the source, verification status and freshness of platform information.

Allow transfer estimates to be updated dynamically when platform information changes.

Never present simulated station information as verified railway infrastructure data.

Never recommend unsafe shortcuts or encourage passengers to run through stations.

---

# PART B — PRIMARY INNOVATION 1: FOG SCORE

## 8. FOG SCORE — INTELLIGENCE WHEN DATA IS MISSING

Build a dedicated uncertainty intelligence subsystem called Fog Score.

The purpose of Fog Score is to determine how reliable the information supporting the connection prediction is.

Traditional railway applications continue displaying the last available train location even when information becomes outdated.

RailPulse must recognize when its information is becoming unreliable and modify its confidence, uncertainty ranges and passenger recommendations accordingly.

### 8.1 Separate connection risk from data confidence

Implement two independent measurements:

1. Connection Risk — Estimated likelihood of missing the connection.
2. Data Confidence — Reliability of the information used to calculate that prediction.

Example:

* Connection miss probability: 68%.
* Data confidence: 42/100.

These values must never be treated as interchangeable.

A journey may have:

* High risk and high confidence.
* High risk and low confidence.
* Low risk and high confidence.
* Low risk and low confidence.

The frontend must communicate these distinctions clearly.

🆕 v2: They are separate *measurements* but not separate *models*. Low confidence must widen the distribution that produces the risk (§6.2). It must never sit beside the risk as a disconnected number (§8.3 consistency rule).

### 8.2 Confidence calculation factors

Calculate data confidence using the following factors.

**A. Update freshness**

Evaluate how much time has elapsed since the last meaningful train observation.

A newly recalculated prediction based on old train information must not be considered a fresh observation.

Track separately:

* Actual observation timestamp.
* Report receipt timestamp.
* Forecast generation timestamp.
* Last meaningful station milestone.
* Expected next observation.

As time passes without new information, confidence should generally decrease.

**B. Source reliability**

Differentiate between:

* Confirmed actual railway observations.
* Authorized operator reports.
* Operator estimates.
* 🆕 v2: Passenger reports (§11.7, Could): lowest observational weight, never override ACTUAL.
* System-generated predictions.
* Historical estimates.
* Scheduled timetable information.
* Unknown or unavailable observations.

Use configurable source-reliability weights.

An authorized operator report should not automatically be treated as guaranteed factual accuracy.

**C. Historical evidence**

Evaluate:

* Number of relevant historical observations.
* Historical journey-time variation.
* Historical ETA errors.
* Previous section performance.
* Previous station halt performance.
* Reliability of the historical sample.

Use the existing historical learning engine wherever possible.

Extend it to support statistical uncertainty estimates where appropriate.

**D. Observation consistency**

Evaluate:

* Contradictory observations.
* Unexpected timing corrections.
* Missing expected station milestones.
* Abnormal journey durations.
* Out-of-order train reports.
* Disagreement between available sources.

Do not fabricate a source-agreement measurement when only one source is available.

### 🆕 v2 — 8.2A Definition of a meaningful observation

*Why: freshness is only honest if "observation" is strictly defined.*

A **meaningful observation** is one of:
- an `ACTUAL` arrival or departure event (including corrections) for a station **later** than the previous meaningful one, or
- a verified operator report, or
- (Could) a passenger report, at its lower weight.

These are **not** observations:
- `CONFIRM` events
- `OVERRIDE` estimates (they affect source reliability, not freshness)
- cascade recalculations
- clock pushes (`clock_adjusted`)
- monitoring-worker runs
- cached responses

### 8.3 Confidence score formula

Use the following starting weights:

* Update freshness: 35%.
* Source reliability: 25%.
* Historical evidence: 20%.
* Observation consistency: 20%.

Normalize factors appropriately.

Document how missing factors affect the overall score.

Calculate:

* Data Confidence = Weighted Confidence Score.
* Fog Index = 100 − Data Confidence.

Both values must remain between 0 and 100.

A higher Fog Index represents greater uncertainty.

Use the following initial confidence classifications:

* 80–100: High Confidence.
* 60–79: Moderate Confidence.
* 40–59: Low Confidence.
* 0–39: Severe Uncertainty.

These are configurable heuristics, not statistically validated confidence probabilities.

✏️ v2 — **Consistency rule.** *Why: two independent calculations could show "High Confidence" next to a 40-minute range, and judges notice contradictions.*

* The Fog Score and the ETA uncertainty ranges must both be computed from **one shared `UncertaintyState` object** per train. It holds Δt since the last meaningful observation, the source mix, history sample counts and consistency flags.
* The freshness factor must use the **same Δt** that drives σ(Δt) in §6.2.
* Add a test that, with everything else fixed, a larger Δt never **raises** Data Confidence and never **narrows** the range.

### 8.4 Automatic Fog Mode activation

Activate Fog Mode when configured conditions occur, including:

* Train updates become stale.
* Expected train milestones are missed.
* Platform information becomes uncertain.
* Historical evidence is insufficient.
* Contradictory reports appear.
* Prediction uncertainty grows significantly.

Do not automatically classify a connection as unsafe merely because its information is uncertain.

Instead:

* Widen the prediction uncertainty range.
* Recalculate connection probability.
* Increase monitoring priority where appropriate.
* Prepare alternatives.
* Generate precautionary alerts when justified.

🆕 v2: Fog Mode activation and recovery use hysteresis. For example, activate when Data Confidence falls below 55 and recover only when it rises above 65 (configurable).

### 8.5 ETA uncertainty ranges

Extend existing ETA predictions to support estimated arrival and departure ranges.

Instead of displaying only:

> Expected arrival: 09:23 AM.

Display:

> Expected arrival: 09:23 AM.
> Estimated arrival range: 09:17 AM–09:35 AM.
> Data confidence: 52/100.
> Last meaningful update: 18 minutes ago.

Use percentile-based, empirically derived or explicitly documented scenario-based uncertainty ranges.

When sufficient historical evidence is unavailable, label the interval as an estimated scenario range.

As information becomes stale, uncertainty should generally increase unless other evidence justifies a narrower range.

Do not artificially change the central ETA solely because confidence has decreased.

🆕 v2 additions:

* The range is the P10–P90 of the same Monte Carlo samples used for risk (§6.2). It is never computed separately.
* The lower end can never be earlier than the cascade best case.
* **Missed milestone:** when the train's expected arrival at an intermediate station has passed with no meaningful observation (detected through `clock_adjusted` or the expected-observation tracker), apply the evidence rule from §6.2 point 5. Explain it: *"Train 1 was expected at Itarsi 20 min ago and hasn't been reported, so it has probably not arrived yet. The range has moved later."*
* This rule **may** move the median. That is allowed because it is evidence, not just lower confidence.

### 8.6 Fog Score frontend interface

Create a dedicated Fog Score component displaying:

* Data confidence score.
* Fog Index.
* Confidence classification.
* Fog Mode activation status.
* Last meaningful train update.
* Freshness of Train 1.
* Freshness of Train 2.
* Source reliability.
* Historical evidence strength.
* Observation consistency.
* Missing information.
* Estimated arrival and departure ranges.
* Human-readable explanation.
* Recommended passenger action.
* 🆕 v2: **Next expected observation**: "Next report expected: Itarsi, around 08:40".
* 🆕 v2: **What would restore confidence**: "A report from Itarsi would bring confidence back to about 75."

Use a circular gauge or another clear visualization for the overall score.

Provide an expandable confidence breakdown.

Example explanation:

> "Fog Mode is active because the first train has not reported a meaningful station milestone for 24 minutes. The current ETA is based on historical travel times and the last confirmed position. Your connection remains possible, but confidence in the prediction has decreased."

All explanations must originate from actual backend assessments.

### 8.7 Fog Mode recovery

When a fresh and valid observation arrives:

* Recalculate data confidence.
* Recalculate uncertainty ranges.
* Recalculate connection risk.
* Recalculate alternative recommendations.
* Recalculate Last Safe Decision Time.
* Update the journey dashboard.
* Generate a recovery notification when appropriate.

Record significant confidence changes in the journey activity history.

---

# PART C — PRIMARY INNOVATION 2: SMART PLAN B ENGINE

## 9. INTELLIGENT ALTERNATIVE JOURNEY RECOMMENDATIONS

Build a dedicated subsystem called Smart Plan B.

The system must not simply display every train departing after the original connecting train.

It must identify alternative services the passenger has a realistic opportunity to catch and rank those services intelligently.

### 9.1 Alternative service discovery

Search the existing railway timetable and train-run database.

An alternative train must:

* Serve the selected interchange station.
* Permit passenger boarding at the interchange.
* Serve the final destination after the interchange.
* Have a valid departure date and time.
* Not be cancelled.
* Not have already departed.
* Belong to the appropriate data scope or simulation sandbox.
* Offer a potentially feasible transfer window.

Consider the predicted arrival of the first train rather than only its scheduled arrival.

Support overnight and next-day alternatives.

Exclude definitively infeasible alternatives.

If no feasible alternative exists, display an honest no-alternative state.

Do not invent trains, schedules, fares or ticket availability.

Synthetic services are permitted only within clearly labelled simulation datasets.

### 9.2 Alternative feasibility calculations

For each available alternative, calculate:

* Predicted departure time.
* Predicted destination arrival time.
* Required transfer duration.
* Available transfer duration.
* Connection safety margin.
* Estimated connection success probability.
* Data confidence.
* Expected waiting time at the interchange.
* Additional destination arrival delay.
* Transfer difficulty.
* Alternative feasibility.
* 🆕 v2: **Cold-wait exposure** (Should): minutes of waiting at the interchange between 22:00 and 06:00 IST.

Use the same connection risk engine for evaluating alternatives.

Do not create a separate inconsistent probability formula.

### ✏️ v2 — 9.3 Intelligent alternative ranking

Implement a configurable multi-factor ranking algorithm.

*Why changed: the original gave Data Confidence 5% on top of Connection Reliability 45%. Reliability already includes uncertainty (§6.2), so confidence was counted twice.*

Suggested initial ranking weights:

* Connection reliability: 45%.
* Destination arrival time: 25%.
* Waiting time: 15%.
* Transfer simplicity: 10%.
* ✏️ v2: Cold-wait exposure: 5% (replaces Data confidence. Data confidence is still **displayed** on every card, just not scored twice.)

Normalize all factors to compatible numerical ranges before calculating the ranking score.

Document the normalization strategy.

Apply minimum feasibility requirements before ranking.

If an alternative is highly risky, do not recommend it as the primary Plan B merely because it departs sooner.

When two options have similar scores, use deterministic tie-breaking.

Provide an explanation for every recommendation.

### 🆕 v2 — 9.3A Home-By (expected arrival home, counting fallbacks)

*Why: passengers think "when will I get home?", not "what is my miss probability?". Home-By also balances speed against reliability without arbitrary weights, and it cross-checks the weighted ranking.*

* Build the **service chain**: the original connection followed by all feasible alternatives, in departure order.
* For each Monte Carlo sample (same samples as §6.2), walk the chain. The passenger takes the first service whose sampled departure is at or after their sampled arrival plus the sampled transfer. Record that service's predicted destination arrival.
* If no service in the timetable horizon is catchable in that sample, it is **stranded**.
* Output: **Home-By P50**, **Home-By P90**, and **P(stranded)**.
* Compute the same per option ("If you commit to the 10:45: home by 13:05 (P90 13:30)"). **"Stay with the original connection"** is ranked as one more option.
* Display: "**90% chance you're home by 12:15**" and, if relevant, "**3% chance of no train tonight within the timetable we have**."
* Never claim "no train tonight" unless the timetable coverage supports it (§10.7).

### 9.4 Recommendation categories

Classify available alternatives as:

* **Recommended:** the best overall balance of connection reliability, waiting time and final arrival time.
* **Fastest Feasible Arrival:** the feasible service that reaches the destination earliest.
* **Safest Connection:** the service with the strongest estimated connection reliability.
* **Earliest Feasible Departure:** the earliest service the passenger is reasonably expected to catch.
* **Last Available Service:** the final applicable service within the available timetable horizon.

Do not display the same train multiple times unnecessarily.

A train may have multiple recommendation labels.

Do not force a category when no service meets its requirements.

🆕 v2: If the weighted ranking (§9.3) and the best Home-By P90 (§9.3A) disagree on "Recommended", show both and explain the trade-off: *"The 10:10 gets you home earliest if you make it; the 10:45 is the safer bet for getting home by 13:30."*

### 9.5 Alternative journey cards

Each alternative card must display:

* Train name.
* Train number.
* Boarding station.
* Destination.
* Expected departure.
* Expected arrival.
* Transfer duration.
* Waiting time.
* Estimated connection success probability, when supportable.
* Data confidence.
* Additional destination delay.
* Recommendation label.
* Explanation.
* Ticket availability status.
* 🆕 v2: Home-By P50 / P90 if you commit to this option.
* 🆕 v2 (Should): Cold-wait flag: "62 min wait at Nagpur after midnight". Waiting rooms or facilities are not verified, and none may be invented.

When booking information is unavailable, display:

> "Seat availability and ticket validity have not been verified."

Selecting an alternative must not imply that a railway ticket has been booked.

### 9.6 Alternative journey comparison

Allow passengers to compare:

* Original connecting train.
* Recommended alternative.
* Safest alternative.
* Fastest alternative.

Show differences in:

* Departure time.
* Destination arrival time.
* Connection reliability.
* Transfer duration.
* Waiting duration.
* Data confidence.
* Decision deadline.
* 🆕 v2: Home-By P90.

Use a clean comparison interface.

### 9.7 Switching to Plan B

Allow passengers to select an alternative connecting service.

Before switching, display:

* Original train details.
* Proposed alternative train details.
* Expected destination arrival difference.
* Risk difference.
* Waiting-time difference.
* Ticket verification disclaimer.

Require explicit confirmation.

After confirmation:

* Update the monitored connecting train.
* Preserve the original itinerary in journey history.
* Recalculate connection risk.
* Recalculate Fog Score.
* Recalculate Last Safe Decision Time.
* Continue monitoring the updated connection.
* Record the journey switch in the activity timeline.
* Generate a confirmation notification.
* 🆕 v2: Update the family share link view, if one exists.

Switching a protected journey changes monitoring only.

It does not purchase, cancel or modify an actual railway ticket.

### 9.8 Continuous alternative reevaluation

Reevaluate alternative services when:

* Train 1 becomes delayed.
* Train 1 recovers time.
* Train 2 becomes delayed.
* Train 2 is cancelled.
* An alternative is delayed.
* An alternative is cancelled.
* Platform information changes.
* Transfer duration changes.
* Fog Mode activates.
* Fog Mode recovers.
* Passenger preferences change.
* The decision deadline approaches.

Avoid unnecessary recommendation changes caused by insignificant timing fluctuations.

Implement reasonable ranking stability and hysteresis.

🆕 v2: **Stability rule.** A new option replaces the current "Recommended" only if its score beats the current one by more than a configurable margin (default 5%), or the current one becomes infeasible.

### 9.9 Example alternative scenario

Original connection:

* Departure: 09:30 AM.
* Connection reliability: 32%.

Alternatives:

* Alternative A: departure 10:10 AM, connection reliability 79%.
* Alternative B: departure 10:45 AM, connection reliability 94%.
* Alternative C: departure 12:00 PM, connection reliability 98%.

The engine should evaluate whether Alternative B offers the best balance between reliability and destination arrival time rather than blindly recommending the earliest or latest train.

All example timings and probabilities are illustrative. Actual application values must be generated from backend data and calculations.

---

# PART D — PRIMARY INNOVATION 3: LAST SAFE DECISION TIME

## 10. PROACTIVE DECISION INTELLIGENCE

Build a dedicated subsystem called Last Safe Decision Time, abbreviated as LSDT.

Traditional railway applications show passengers when their train is departing.

RailPulse should tell passengers when they need to start making a decision.

The engine must identify when waiting for additional information could cause the passenger to lose a valuable recovery opportunity.

### 10.1 Decision engine objectives

Determine:

* Whether the passenger can continue monitoring the original connection.
* When the passenger should begin preparing Plan B.
* When the passenger should review alternatives.
* When a decision becomes urgent.
* Whether waiting for another update is reasonable.
* Whether available recovery options are becoming limited.
* Whether the estimated transfer window has expired.

### 10.2 Latest safe interchange arrival

Calculate:

Latest Safe Interchange Arrival = Conservative Connecting Departure − Conservative Required Transfer Duration.

Use:

* Predicted departure of the connecting train.
* Departure uncertainty.
* Transfer duration.
* Transfer-duration uncertainty.
* Boarding buffer.
* Additional passenger safety buffer.

Use conservative timing estimates based on the uncertainty model.

This represents the estimated latest time a passenger could reach the interchange and still complete the transfer.

It is not necessarily the same as the passenger's decision deadline.

🆕 v2: "Conservative" = P10 of the connecting departure samples minus P90 of the transfer-duration samples (configurable percentiles).

### ✏️ v2 — 10.3 Suggested decision deadline

*Why changed: the original listed inputs but no formula, which would produce an arbitrary countdown.*

**Definition.** The suggested decision deadline is the latest time at which committing to the best Plan B is still worth it.

```
For each feasible Plan B option b:
    commit_time(b) = conservative_departure(b)
                     − conservative_required_transfer(b)
                     − preparation_buffer            # configurable; labelled as a planning assumption
                                                     # (e.g. arranging a ticket, informing family)
                     − remaining_travel_slack(b)     # if Train 1 must still reach the interchange in time for b

Recommended option r = the current "Recommended" Plan B (§9.4).
Decision deadline D  = commit_time(r)

If the original connection's risk < WATCH  → D is shown as informational ("no decision needed").
If no feasible Plan B exists                → D = Latest Safe Interchange Arrival − preparation_buffer,
                                              with the explanation "no alternatives found in the timetable".
If inputs are insufficient                  → no countdown; explain what is missing.
```

Calculate a separate suggested decision deadline using:

* Original connection risk.
* Available alternative services.
* Estimated preparation time.
* Remaining travel time.
* Transfer requirements.
* Known booking deadlines, if verified.
* Alternative boarding opportunities.
* Data confidence.
* Remaining recovery options.

When actual booking deadlines are unavailable, label the result as a suggested decision time based on planning assumptions.

Do not invent railway booking policies or ticketing deadlines.

If insufficient information exists to calculate a meaningful deadline, explain the limitation instead of generating an arbitrary countdown.

### 10.4 Decision states

Implement:

* MONITOR
* PREPARE
* DECIDE_SOON
* DECISION_URGENT
* WINDOW_EXPIRED

Each state must have:

* A meaningful status label.
* A recommended passenger action.
* A human-readable explanation.
* A timestamp.
* Relevant evidence.

Examples:

* **MONITOR:** "Your connection currently appears feasible. We will continue monitoring both trains."
* **PREPARE:** "Your connection is becoming uncertain. Review available alternative services."
* **DECIDE_SOON:** "Your opportunity to prepare a reliable alternative is decreasing."
* **DECISION_URGENT:** "Consider an alternative now. Waiting for more information may reduce your available recovery options."
* **WINDOW_EXPIRED:** "The estimated safe transfer window has passed. Review confirmed train status and remaining alternatives."

Do not treat WINDOW_EXPIRED as confirmation that a train has actually departed.

### 🆕 v2 — 10.4A Wait or Act (value of the next update)

*Why: this is the most original part of the product. No railway app tells you whether it's worth waiting for the next update. It turns LSDT from a countdown into real decision support.*

**Inputs:**
- `next_obs` = when the next meaningful observation for Train 1 is expected: its predicted arrival at the next reporting station plus a configurable reporting lag. Use the P90 of that arrival for a conservative estimate.
- `D` = decision deadline (§10.3).
- `P` = current miss probability.

**Decision stability test.** Simulate the two plausible outcomes of the next observation: Train 1 reaches the next station at its **P25** and at its **P75** time. Recompute P(miss) for each (cheap, with common random numbers). Then:
- if the recommended action is the **same** under both outcomes, the next update **cannot change the decision**;
- if it **differs**, the next update is **worth waiting for**.

**Rule:**

| Situation | Output | Example message |
|---|---|---|
| P < WATCH | `MONITOR` | "Nothing to do. We're watching both trains." |
| P ≥ WATCH, `next_obs` < D, and the update could change the decision | `WAIT_FOR_UPDATE` (shown within PREPARE) | "No need to decide yet. Next update from Itarsi around 08:40; your deadline is 09:10." |
| P ≥ WATCH, and either `next_obs` ≥ D or the update can't change the decision | `ACT_NOW` (shown within DECIDE_SOON / DECISION_URGENT) | "Decide now. No new information will arrive before your deadline." |
| now > D | `WINDOW_EXPIRED` | (as in §10.4) |

Wait or Act is a **field on the decision assessment**. The five decision states in §10.4 are unchanged, so nothing in your original design breaks.

### 10.5 Decision countdown interface

Display a prominent Last Safe Decision Time card.

Include:

* Suggested decision deadline.
* Dynamic countdown.
* Latest safe interchange arrival.
* Current decision state.
* Current risk.
* Recommended action.
* Explanation.
* Deadline assumptions.
* 🆕 v2: Wait or Act badge and the next expected update time.

Example:

> **Last Safe Decision Time**
> 09:10 AM
> Time remaining: 18 minutes.
> Recommended action:
> "Prepare an alternative journey. Your original connection may still be possible, but waiting for more information could reduce your recovery options."

The countdown must follow the correct journey clock.

In simulation mode, it must respect simulation speed, paused states and clock advancement.

Do not rely exclusively on the user's device clock.

🆕 v2: The backend returns `journey_now`, `clock_speed` and `paused`. The frontend ticks locally from those values and refetches only on the polling interval, so it never sends one request per second.

### 10.6 Dynamic decision deadlines

Recalculate the decision deadline whenever:

* The first train is delayed.
* The first train recovers time.
* The second train is delayed.
* The second train is cancelled.
* Transfer duration changes.
* Data confidence decreases.
* Data confidence recovers.
* An alternative becomes unavailable.
* A new alternative becomes available.
* The passenger switches journeys.

A connecting train delay may extend the decision window.

The cancellation of an alternative service may shorten it.

Record significant deadline changes and explain their causes.

### 10.7 Last-service urgency

Detect when the passenger is at risk of missing the last available feasible train.

Increase urgency appropriately.

Display clear warnings when no later services exist within the available timetable.

Do not claim a service is the last train of the day unless the timetable coverage supports that claim.

### 10.8 Recommended passenger action

The decision engine should provide one primary actionable recommendation:

* Continue monitoring.
* Prepare Plan B.
* 🆕 v2: Wait for the next update (with time).
* Review available alternatives.
* Consider switching to a safer service.
* Verify the latest railway information.
* Review remaining recovery options immediately.

Do not automatically switch the passenger to an alternative without confirmation.

---

# PART E — SMART NOTIFICATION SYSTEM

## 11. INTELLIGENT ALERT ENGINE

Implement a complete notification decision engine without AWS SNS or any AWS service.

The system must not send a new notification every time a prediction changes.

Generate alerts for meaningful events such as:

* Connection risk escalates.
* Fog Mode activates.
* Data confidence deteriorates significantly.
* Last Safe Decision Time approaches.
* Decision urgency increases.
* A reliable alternative becomes available.
* A recommended alternative becomes unavailable.
* The original connection recovers.
* The original train is cancelled.
* A connection is confirmed missed.
* A connection is confirmed successful.
* The passenger switches to Plan B.
* 🆕 v2: Wait or Act flips from "wait" to "act now".

### ✏️ v2 — 11.1 Alert policy

*Why changed: a core rule makes most of the cooldown and hysteresis machinery a safety net instead of the main logic, so the passenger gets fewer, better alerts.*

**Core rule (applied first).** Notify when the **recommended passenger action changes** (§10.8, including Wait → Act), or when the decision deadline is within the configured warning window. Everything else is informational, goes to the activity timeline, and does not create a push or toast.

**Exceptions that always notify:** a cancellation of Train 2 or of the recommended Plan B, `MISSED_CONFIRMED`, `CONNECTION_CONFIRMED`, and a confirmed journey switch.

Implement:

* Alert severity.
* Configurable risk thresholds.
* State-transition tracking.
* Escalation rules.
* Recovery rules.
* Notification cooldowns.
* Duplicate prevention.
* Hysteresis.
* Alert history.
* Read and unread status.
* Acknowledgement.
* Dismissal.

Urgent decision deadlines may override normal notification cooldowns when justified.

Avoid repeated notifications when risk fluctuates around a single threshold.

🆕 v2: The idempotency key = `journey_id + alert_type + new_action + decision_deadline_bucket`. A rerun of the worker can never create a duplicate.

### 11.2 Alert severity levels

Support:

* INFO
* SUCCESS
* WARNING
* HIGH_RISK
* CRITICAL

Use meaningful notification titles and descriptions.

### 11.3 Notification content

Every important alert must explain:

1. What changed.
2. Why it matters.
3. How reliable the information is.
4. What action the passenger should consider.

Example connection alert:

> "Your connection at Nagpur is at risk. Your first train is expected to arrive at 09:23 AM, while your connecting train is expected to depart at 09:30 AM. Your estimated transfer requires 12 minutes. An alternative service is available at 10:45 AM."

Example Fog Mode alert:

> "Train information has become uncertain. No meaningful update has been received for 24 minutes. Your estimated arrival range has widened, and we recommend reviewing alternative services."

Example recovery alert:

> "Your connection outlook has improved because the connecting train has also been delayed. The original journey may now be feasible."

🆕 v2: Every alert also includes the current **Delay Budget** and **Home-By P90** in one line, for example "Budget: −5 min · Home by 13:30 (90%)".

🆕 v2 (Could): **Hindi + English.** All alert and explanation templates are deterministic, so give each a Hindi version and add a language preference. No machine translation at runtime.

### 11.4 Notification delivery

For the current development phase, implement:

* Persistent in-app notifications.
* Toast notifications.
* Notification centre.
* Unread notification badge.
* Browser notifications where supported and explicitly authorized.

Create an abstract notification provider interface.

Implement local and in-app providers first.

Optionally support SMTP email delivery using environment variables.

SMTP must not be required for local application functionality.

Do not claim browser notifications work after the application has been closed unless the necessary push-notification infrastructure has actually been implemented.

### 11.5 Standalone background monitoring worker

Create a standalone Python monitoring worker.

The worker must run independently of the frontend.

Use a configurable monitoring interval, such as 30 or 60 seconds.

The worker must:

* Fetch active protected journeys.
* Obtain relevant train information.
* Recalculate connection risk.
* Recalculate Fog Score.
* Update uncertainty ranges.
* Reevaluate alternative services.
* Recalculate decision deadlines.
* Persist meaningful changes.
* Generate alerts.
* Handle individual journey failures without terminating the entire worker.

Implement safe concurrency, transaction handling and idempotency.

Avoid duplicate processing and duplicate alerts.

Support a one-shot monitoring command for testing and demonstrations.

Do not depend exclusively on frontend polling.

Do not assume a persistent worker can run inside the existing Vercel serverless application.

Document how to run the worker locally or on a persistent server.

🆕 v2: The worker's per-journey function (`evaluate_journey(journey_id, now)`) must be a **pure orchestration function**: load, then engines, then persist, then alerts. That way the same function can later run inside one AWS Lambda invocation unchanged (§27).

### 🆕 v2 — 11.6 Family share link: "Someone is waiting for me" (Should)

*Why: a 2 AM pickup in fog is the human winter story judges will remember, and it costs little.*

* The owner can create, copy and **revoke** a read-only share link per journey.
* Token: at least 128-bit random, URL-safe, stored **hashed**. It expires automatically 24 h after the journey completes. It is never derived from the journey ID.
* The public page `/s/:token` shows only:
  * the passenger's chosen display name (optional)
  * the final destination
  * **Home-By range (P50–P90)**
  * a plain status ("On track" / "Running late, now expected 01:40–02:10" / "Switched to a later train")
  * the last update time
* It never shows the email, other journeys, alerts or exact train positions unless the owner opts in.
* The page polls lightly (for example every 60 s) and works without an account.
* Audit every create, view count and revoke in the journey activity.

### 🆕 v2 — 11.7 Passenger as a sensor (Could)

*Why: patchy updates are the stated hard part. Letting passengers on the train fill the gap directly reduces the fog.*

* One tap: "My train is at {station} now" / "We just arrived at {station}" / "We just left {station}".
* Stored append-only with `source = PASSENGER_REPORT`, rate-limited per user, idempotent through `client_event_id`.
* Counts as a meaningful observation **at the lowest source weight** (§8.2B). It **never** overrides an ACTUAL. If it conflicts with an ACTUAL, it lowers observation consistency instead.
* It shrinks the uncertainty growth (resets Δt with a reduced effect, configurable) and is explained as "based on a passenger report".

---

# PART F — DATABASE AND BACKEND ARCHITECTURE

## 12. DATABASE EXTENSIONS

Extend the existing SQLAlchemy database models without destroying existing data.

Use a non-destructive schema migration strategy compatible with PostgreSQL and SQLite.

Introduce the following models or equivalent structures consistent with the repository architecture.

### 12.1 ProtectedJourney

Store:

* Unique journey ID.
* User or guest owner.
* Sandbox identifier.
* First train run ID.
* Second train run ID.
* Origin station.
* Interchange station.
* Final destination.
* Relevant route-stop sequences.
* Journey date.
* Transfer preferences.
* Monitoring status.
* Journey lifecycle status.
* Created timestamp.
* Updated timestamp.
* ✏️ v2: `journey_status`, `connection_outcome` (§6.1) as separate columns.
* 🆕 v2: `transfer_preset`, `language` (Could), `public_id` (unguessable, used in URLs).

### 12.2 ConnectionAssessment

Store:

* Journey ID.
* Predicted first-train arrival.
* Predicted connecting departure.
* Available transfer duration.
* Required transfer duration.
* Safety margin.
* Estimated miss probability.
* Arrival uncertainty range.
* Departure uncertainty range.
* Risk classification.
* Prediction assumptions.
* Assessment timestamp.
* 🆕 v2: `delay_budget_min`, `point_delay_budget_min`, `counterfactual_text`, `home_by_p50`, `home_by_p90`, `p_stranded`, `input_hash`, `samples`, `seed`.

### 12.3 FogAssessment

Store:

* Journey ID.
* Data confidence.
* Fog Index.
* Freshness score.
* Source reliability score.
* Historical evidence score.
* Observation consistency score.
* Latest meaningful observation timestamps.
* Fog Mode status.
* Confidence classification.
* Explanation.
* Assessment timestamp.
* 🆕 v2: `next_expected_observation` (station + time) per train, `restore_confidence_estimate`.

### 12.4 AlternativeRecommendation

Store or derive:

* Journey ID.
* Alternative train run ID.
* Estimated departure.
* Estimated destination arrival.
* Required transfer duration.
* Waiting duration.
* Safety margin.
* Estimated connection reliability.
* Ranking score.
* Recommendation categories.
* Explanation.
* Assessment timestamp.
* 🆕 v2: `home_by_p50`, `home_by_p90`, `cold_wait_min`.

### 12.5 DecisionAssessment

Store:

* Journey ID.
* Latest safe interchange arrival.
* Suggested decision deadline.
* Decision state.
* Recommended action.
* Deadline assumptions.
* Explanation.
* Assessment timestamp.
* 🆕 v2: `wait_or_act` (MONITOR | WAIT_FOR_UPDATE | ACT_NOW | WINDOW_EXPIRED), `next_obs_at`, `update_could_change_decision` (bool).

### 12.6 JourneyAlert

Store:

* Alert ID.
* Journey ID.
* Alert type.
* Severity.
* Title.
* Message.
* Read status.
* Acknowledgement status.
* Delivery status.
* Idempotency key.
* Created timestamp.

### 12.7 StationTransferProfile

Store:

* Station identifier.
* Known platform pairs, when available.
* Estimated transfer duration.
* Transfer uncertainty range.
* Information source.
* Last verified timestamp.
* Simulation-data indicator.

### 12.8 JourneyActivity

Store meaningful journey events, including:

* Journey creation.
* Journey updates.
* Connection risk changes.
* Fog Mode activation.
* Fog Mode recovery.
* Alternative recommendation changes.
* Alternative service selection.
* Decision deadline changes.
* Notification generation.
* Journey completion.
* 🆕 v2: Share link created / revoked; passenger reports; Wait or Act changes.

### 🆕 v2 — 12.9 JourneyShareLink (Should)

`id`, `journey_id`, `token_hash` (unique), `display_name`, `created_at`, `revoked_at`, `expires_at`, `view_count`.

### 🆕 v2 — 12.10 Passenger reports (Could)

Reuse `run_events` with a new `event_type = PASSENGER_REPORT` if the append-only triggers allow it. Otherwise use a new append-only `passenger_reports` table with the same guarantees.

### 🆕 v2 — 12.11 DomainEvent (outbox)

`id`, `type`, `schema_version`, `sandbox_code`, `payload_json`, `created_at`, `processed_at`. See §13.1 and §27.

Use appropriate:

* Foreign keys.
* Database indexes.
* Unique constraints.
* Transaction boundaries.
* Ownership relationships.

Avoid storing excessive identical history records during frequent monitoring.

🆕 v2: Store a new assessment row **only when `input_hash` or a displayed value changes**. Otherwise update `last_checked_at` on the latest row.

## 13. BACKEND MODULE STRUCTURE

Extend the existing project structure.

Suggested new files:

* backend/app/engine/connection.py ← 🆕 v2: includes Delay Budget + counterfactual
* backend/app/engine/uncertainty.py ← 🆕 v2: the shared `UncertaintyState` and sampler (§6.2, §8.3)
* backend/app/engine/fog_score.py
* backend/app/engine/transfer.py ← 🆕 v2: includes presets
* backend/app/engine/alternatives.py ← 🆕 v2: includes Home-By chain simulation
* backend/app/engine/decision_time.py ← 🆕 v2: includes Wait or Act
* backend/app/engine/alert_policy.py
* 🆕 v2: backend/app/engine/baselines.py (timetable-only and constant-delay policies, §20B, §26)
* backend/app/routers/journeys.py
* backend/app/routers/fog.py
* backend/app/routers/alerts.py
* 🆕 v2: backend/app/routers/share.py (Should)
* backend/app/journey_services.py
* backend/app/monitor.py
* backend/app/notifications/base.py
* backend/app/notifications/in_app.py
* backend/scripts/monitor_journeys.py

Adjust names and organization to fit the actual repository.

Separate:

* Pure business logic.
* Database access.
* API handling.
* Background monitoring.
* Notification delivery.
* Simulation controls.
* Infrastructure adapters.

The core prediction engines must not depend directly on FastAPI, SQLAlchemy sessions or cloud services.

### 13.1 Existing service integration

Identify the existing function responsible for applying operator train events and recalculating predictions.

Extend it so that meaningful committed train updates trigger journey reevaluation or record a durable internal event.

Do not publish or process an event as successfully committed if the underlying database transaction fails.

Use a database-backed event or transactional outbox mechanism where appropriate.

Maintain the existing audit trail.

## 14. API ENDPOINTS

Implement REST API endpoints consistent with existing repository conventions.

**Journey management**

* POST /api/journeys
* GET /api/journeys
* GET /api/journeys/{id}
* PATCH /api/journeys/{id}
* DELETE /api/journeys/{id}
* POST /api/journeys/{id}/pause
* POST /api/journeys/{id}/resume
* 🆕 v2: POST /api/journeys/preview (initial assessment before activation, no write)

**Connection intelligence**

* GET /api/journeys/{id}/risk
* GET /api/journeys/{id}/confidence
* GET /api/journeys/{id}/alternatives
* GET /api/journeys/{id}/decision-time
* GET /api/journeys/{id}/timeline
* POST /api/journeys/{id}/switch
* POST /api/journeys/{id}/evaluate
* POST /api/journeys/{id}/confirm-connection
* 🆕 v2: GET /api/journeys/{id}/dashboard (consolidated: risk + Delay Budget + Fog + Plan B top 3 + decision + Wait or Act + Home-By + unread count + journey clock)

**Notifications**

* GET /api/alerts
* GET /api/alerts/unread-count
* PATCH /api/alerts/{id}/read
* POST /api/alerts/{id}/acknowledge
* POST /api/alerts/read-all

**Supporting services**

* GET /api/stations/{code}/transfer
* GET /api/fog/status
* POST /api/fog/simulate

🆕 v2 **additions**

* POST /api/journeys/{id}/share · DELETE /api/journeys/{id}/share (Should)
* GET /api/share/{token} (public, read-only, minimal payload) (Should)
* POST /api/journeys/{id}/passenger-report (Could)
* GET /api/fog/compare?scenario=… (baseline side-by-side, §20B)
* POST /api/fog/judge/start · POST /api/fog/judge/next · POST /api/fog/judge/reset (Judge Mode, §20A)

Implement a consolidated journey dashboard response where appropriate to minimize unnecessary network requests.

Use Pydantic request and response validation.

Protect all private journey and notification endpoints.

Preserve existing X-Sandbox behavior.

Restrict simulation controls to authorized demo users or operators.

---

# PART G — COMPLETE FRONTEND EXPERIENCE

## 15. UI/UX DESIGN DIRECTION

Extend the existing RailPulse design system.

The application should feel like a premium railway journey companion rather than a generic administrative dashboard.

Maintain:

* Existing brand identity where practical.
* Clean typography.
* Strong visual hierarchy.
* Modern responsive layouts.
* Accessible colour contrast.
* Consistent icons.
* Mobile-first usability.
* Meaningful data visualizations.
* Smooth but restrained transitions.
* Proper loading states.
* Empty states.
* Error states.
* Confirmation dialogs.

Use semantic colours consistently:

* Green: Likely safe.
* Amber: Watch or uncertain.
* Red: High risk or critical.
* Blue: Informational.
* Grey: Unknown or unavailable.

Do not rely exclusively on colour to communicate status.

Avoid excessive gradients, animations and visual clutter.

Prioritize the passenger's most important question:

"What should I do right now?"

🆕 v2 — **Information hierarchy on the dashboard (top to bottom, mobile first):**

1. **Recommended action + Wait or Act** (one sentence and one badge)
2. **Delay Budget** meter ("+14 min to spare" / "Over by 5 min")
3. **Home-By** ("90% home by 12:15")
4. Risk card + Fog Score card, side by side on desktop and stacked on mobile
5. LSDT countdown
6. Plan B top card
7. Timeline and activity

Everything below item 3 is detail for people who want to dig in.

## 16. FRONTEND PAGES

### PAGE 1 — Fog Mode Overview

Route: /fog

Include:

* RailPulse Fog Mode introduction.
* Protect My Journey button.
* Active journey summary.
* Explanation of connection protection.
* Fog Score introduction.
* Smart Plan B introduction.
* Last Safe Decision Time introduction.
* How It Works section.
* Launch Demo button.
* 🆕 v2: **Judge Mode** button (§20A).

### PAGE 2 — Journey Planner

Route: /fog/plan

Include:

* First train selection.
* Journey date selection.
* Origin station selection.
* Interchange station selection.
* Connecting train selection.
* Final destination selection.
* Basic transfer preferences.
* 🆕 v2: Transfer preset picker.
* Additional safety buffer.
* Notification preferences.
* Initial connection assessment.
* 🆕 v2: Delay Budget + Home-By in the initial assessment.
* Activate Protection button.

Use a guided step-by-step journey planning experience.

### PAGE 3 — My Journeys

Route: /journeys

Include:

* Active journeys.
* Upcoming journeys.
* Paused journeys.
* Completed journeys.
* Journey history.
* Connection risk status.
* Latest assessment timestamp.
* Fog Mode status.
* Unread alerts.
* Journey management actions.
* 🆕 v2: Delay Budget chip per journey card.

### PAGE 4 — Journey Protection Dashboard

Route: /journeys/:id

This is the primary passenger-facing product interface.

* **Section A — Journey overview.** Display: origin; destination; interchange station; first train; connecting train; current journey progress; current monitoring status.
* **Section B — Recommended passenger action.** Display one prominent actionable recommendation. Examples: your connection looks safe; continue monitoring; prepare an alternative journey; review Plan B now; your connection outlook has improved.
  * 🆕 v2: Wait or Act badge plus the next update time.
* **🆕 v2 — Section B2 — Delay Budget + Home-By.** The Delay Budget meter, Home-By P50/P90, and the "what would change this" sentence.
* **Section C — Connection risk card.** Display: estimated miss probability; connection classification; safety margin; available transfer time; required transfer time; explanation.
* **Section D — Journey timeline.** Display: scheduled first-train arrival; predicted first-train arrival; estimated arrival range; scheduled connecting departure; predicted connecting departure; estimated departure range; available transfer window; confirmed station milestones.
* **Section E — Fog Score card.** Display: circular confidence gauge; data confidence score; Fog Index; freshness of both trains; confidence classification; confidence breakdown; missing information; active Fog Mode indicator; explanation.
  * 🆕 v2: Next expected observation + what would restore confidence.
* **Section F — Last Safe Decision Time card.** Display: dynamic countdown; suggested decision deadline; latest safe interchange arrival; decision state; recommended action; explanation; important assumptions.
* **Section G — Smart Plan B card.** Display: recommended alternative; estimated departure; estimated destination arrival; connection reliability; additional waiting duration; additional destination delay; recommendation reason; ticket verification disclaimer; View All Alternatives button.
  * 🆕 v2: Home-By if you switch; cold-wait flag.
* **Section H — Recent activity.** Display: train reports; risk changes; confidence changes; alternative changes; decision deadline changes; recent notifications.
* **🆕 v2 — Section I (Should).** "Someone is waiting for me": create, copy or revoke the share link.
* **🆕 v2 — Section J (Could).** "I'm on this train": passenger report buttons.

### PAGE 5 — Alternative Journeys

Route: /journeys/:id/alternatives

Include:

* Original connection summary.
* Recommended alternative.
* Safest alternative.
* Fastest feasible alternative.
* Other available services.
* Sorting by reliability.
* Sorting by departure.
* Sorting by destination arrival.
* 🆕 v2: Sorting by Home-By P90.
* Side-by-side comparison.
* Switch journey button.
* Confirmation modal.

### PAGE 6 — Notification Centre

Route: /alerts

Include:

* All notifications.
* Unread notifications.
* Critical notifications.
* Connection recovery notifications.
* Fog Mode notifications.
* Decision deadline notifications.
* Alternative recommendation notifications.
* Mark as read.
* Mark all as read.
* Acknowledge alert.
* Navigate to related journey.

### PAGE 7 — Journey Intelligence Timeline

Route: /journeys/:id/timeline

Display:

* Train observation history.
* ETA evolution.
* Connection risk evolution.
* Data confidence evolution.
* Fog Score evolution.
* Alternative recommendation changes.
* Decision deadline changes.
* Alert history.
* Journey switch history.
* 🆕 v2: Delay Budget evolution (one line chart with risk-level bands as the background).

Use charts and activity timelines backed by actual database records.

### PAGE 8 — Fog Mode Simulation Lab

Route: /fog/lab

Extend the existing simulation infrastructure.

Provide interactive controls that allow judges and demo users to test the complete intelligence system.

### 🆕 v2 — PAGE 9 — Shared Journey View (Should)

Route: /s/:token. Public, read-only, minimal. See §11.6.

Large Home-By range, plain-language status, last updated time. Works well on a phone, with no login and no navigation chrome.

### 🆕 v2 — PAGE 10 — Judge Mode

Route: /fog/judge. See §20A.

**Existing pages**

Add appropriate Fog Mode entry points to:

* PassengerHome.
* TrainView.
* StationBoard.
* OperatorConsole.
* DemoHome.
* Lab.
* HowItWorks.

Do not remove or break existing functionality.

The operator console must continue supporting train reports that affect the new connection engine.

Do not build an advanced cooperative operator analytics dashboard at this stage.

## 17. REUSABLE FRONTEND COMPONENTS

Build reusable components such as:

* JourneyCard
* JourneyPlanner
* TrainLegSelector
* ConnectionRiskCard
* RiskProbabilityGauge
* ConnectionTimeline
* SafetyMarginIndicator
* FogScoreGauge
* ConfidenceBreakdown
* DataFreshnessIndicator
* ETAUncertaintyRange
* DecisionCountdown
* DecisionTimeline
* AlternativeJourneyCard
* AlternativeComparison
* RecommendedActionCard
* NotificationBell
* NotificationToast
* JourneyActivityTimeline
* FogModeBadge
* SimulationControlPanel
* ConnectionStatusBadge
* 🆕 v2: DelayBudgetMeter
* 🆕 v2: WaitOrActBadge
* 🆕 v2: HomeByCard
* 🆕 v2: CounterfactualNote
* 🆕 v2: TransferPresetPicker
* 🆕 v2: BaselineComparison
* 🆕 v2: JudgeModePlayer
* 🆕 v2: ShareJourneyPanel (Should)
* 🆕 v2: PassengerReportButtons (Could)

Reuse existing components where possible.

Use the existing authentication context and API wrapper.

Preserve X-Sandbox headers.

Prevent overlapping polling requests, stale response overwrites and unnecessary API calls.

Ensure countdown timers do not cause unnecessary backend requests every second.

---

# PART H — SIMULATION AND HACKATHON DEMONSTRATION

## 18. EXTEND THE EXISTING RAILWAY DATASET

Extend the existing seeded demonstration dataset.

Create at least one complete simulated two-train journey.

Include:

* One first-leg train.
* One original connecting train.
* At least three alternative connecting services.
* One interchange station.
* One final destination.
* Different departure windows.
* Historical timing variation.
* Transfer-duration profiles.
* Missing-data scenarios.
* Cancellation scenarios.
* 🆕 v2: At least one alternative that **originates** at the interchange, and one that **passes through** it (§6.2 point 7).
* 🆕 v2: A configurable **fog region** (a set of stations) covering Train 1's route and part of Train 2's upstream route (§6.2 point 6).
* 🆕 v2: At least one late-night alternative that creates a **cold-wait** of over 60 min (§9.2).

An illustrative journey can be: New Delhi → Nagpur → Gondia.

Ensure all synthetic schedules and train runs are explicitly labelled as simulation data.

Represent all train services through actual database records.

Do not hardcode alternative journey cards in the frontend.

Make seed operations idempotent.

## 19. SHARED SIMULATION CLOCK

The existing application supports train simulation clocks.

Introduce a shared simulation clock for all trains participating in a protected journey scenario.

Both journey legs and all alternative trains must use the same virtual reference time.

Support:

* Start simulation.
* Pause simulation.
* Resume simulation.
* Adjustable simulation speed.
* Advance simulation time.
* Reset scenario.

Preserve compatibility with existing individual-train simulations.

Ensure private simulation sandboxes remain isolated.

Do not accidentally evaluate connecting trains against different virtual clocks.

Risk assessments, Fog Score freshness calculations, alternative availability and decision countdowns must all respect the same journey clock.

## 20. FOG MODE SIMULATION LAB

Create an interactive demonstration environment.

Allow authorized demo users to:

* Delay the first train.
* Delay the connecting train.
* Increase transfer duration.
* Decrease transfer duration.
* Simulate missing train reports.
* Simulate stale information.
* Simulate contradictory observations.
* Restore fresh information.
* Change platform assignments.
* Cancel the connecting train.
* Cancel an alternative train.
* Simulate delay recovery.
* Advance the journey clock.
* Pause and resume the simulation.
* Reset the complete scenario.
* 🆕 v2: Set fog intensity for the fog region.
* 🆕 v2 (Could): Submit a passenger report.

Every simulation control must trigger actual backend events and recalculations.

Do not simply manipulate frontend values.

Display before-and-after comparisons for:

* Predicted arrival.
* Predicted departure.
* Available transfer time.
* Required transfer time.
* Safety margin.
* Connection miss probability.
* Data confidence.
* Fog Index.
* Fog Mode status.
* Recommended alternative.
* Last Safe Decision Time.
* Notifications generated.
* 🆕 v2: Delay Budget.
* 🆕 v2: Home-By P90.
* 🆕 v2: Wait or Act.

Provide an event timeline so judges can see how each event affects the entire system.

### 🆕 v2 — 20A. Judge Mode (Must)

*Why: judges watch a 3-minute video. Judge Mode makes the demo reliable and repeatable, and your video becomes a screen recording of it.*

* One button starts a **scripted foggy morning** in a fresh private sandbox, about 90 seconds of real time.
* Each step **posts real backend events** through the same simulation APIs (no frontend fakery). It advances the shared clock and shows a one-line caption of what just happened and why the app reacted.
* Controls: Play / Pause / Next step / Restart. Speed is set so each step is readable.
* **Script** (uses the seeded data; times come from the backend):
  1. Both trains on time → MONITOR, Delay Budget comfortably positive, "Nothing to do."
  2. Train 1 reports +25 min at an early station → Delay Budget shrinks, WATCH.
  3. Train 1 goes silent past its next expected station → Fog Mode activates, range widens, "missed milestone" evidence, risk rises.
  4. Next update due before the deadline → **WAIT_FOR_UPDATE**: "No need to decide yet."
  5. The update arrives showing a bigger delay → **ACT_NOW**, Plan B recommended, Home-By "90% home by …", alert sent.
  6. Train 2 (passing through the fog region) is also delayed → **recovery**: connection back to WATCH, recovery alert.
  7. (Should) The family share link updates live in a second panel.
  8. Show the baseline side-by-side (§20B) for the same morning.

### 🆕 v2 — 20B. Baseline side-by-side (Must)

*Why: a measured comparison against simpler approaches is the most persuasive thing you can show a judge.*

* Run the **same scenario timeline** through three alert policies:
  * Timetable-only (assumes both trains run to schedule)
  * Constant-delay (Train 1's current delay carries forward, no uncertainty, alerts on every change)
  * RailPulse Fog Mode
* Show for each: **time of first warning**, **number of alerts sent**, **whether a feasible Plan B still existed at the first warning**, **final outcome**.
* Example display shape (values must come from the backend):
  > Timetable-only: warned **never** · Constant-delay: warned **09:05**, **9 alerts** · **Fog Mode: warned 08:22, 3 alerts, Plan B ready.**
* Label clearly: "Simulated scenario. Not a real-world accuracy claim."

## 21. MANDATORY DEMONSTRATION SCENARIOS

**Scenario 1 — Initially safe connection.** Both trains are on time. The passenger has sufficient transfer time. Expected behavior:
* Low connection risk.
* Appropriate data confidence.
* No unnecessary warning.
* Background monitoring continues.

**Scenario 2 — First train delayed.** Introduce a significant first-train delay. Expected behavior:
* Reduced safety margin.
* Increased connection risk.
* Alternative recommendations.
* Appropriate warning.
* Updated decision deadline.

**Scenario 3 — Missing train information.** Stop meaningful train observations for an extended period. Expected behavior:
* Data freshness decreases.
* Confidence decreases.
* Fog Index increases.
* ETA uncertainty widens.
* Fog Mode activates.
* Precautionary action is recommended when justified.

**Scenario 4 — Connecting train also delayed.** Delay Train 2 so the transfer window becomes larger. Expected behavior:
* Original connection becomes more feasible.
* Risk decreases.
* Decision deadline is reassessed.
* Recovery notification is generated when appropriate.

**Scenario 5 — Transfer duration increases.** Increase the passenger's required transfer duration. Expected behavior:
* Safety margin decreases.
* Connection risk increases.
* Alternatives are reevaluated.
* Decision timeline updates.

**Scenario 6 — Alternative becomes unavailable.** Cancel or otherwise invalidate the recommended alternative. Expected behavior:
* Alternative ranking is refreshed.
* Another feasible service is recommended if available.
* Decision deadline is reassessed.
* Relevant notification is generated.

**Scenario 7 — Last available connection.** Place the final available feasible service at risk. Expected behavior:
* Decision urgency increases.
* The passenger receives an actionable warning.
* No alternative is invented.

**Scenario 8 — Original train recovers time.** Simulate delay recovery using the existing cascade engine. Expected behavior:
* Improved safety margin.
* Updated connection probability.
* Revised decision deadline.
* Alternative recommendations change only when justified.

**Scenario 9 — Decision deadline approaches.** Advance the shared journey clock. Expected behavior:
* Countdown updates correctly.
* Decision state escalates.
* An appropriate notification is generated.
* Duplicate alerts are prevented.

**Scenario 10 — Passenger switches to Plan B.** Select and confirm an alternative service. Expected behavior:
* Monitoring switches to the selected service.
* Original itinerary is preserved.
* Risk and confidence are recalculated.
* The new decision deadline is calculated.
* Confirmation appears in the activity timeline.

**Scenario 11 — Duplicate and out-of-order observations.** Submit duplicate reports and older train observations. Expected behavior:
* Audit behavior is preserved.
* Older observations do not incorrectly overwrite newer information.
* Duplicate notifications are prevented.

**Scenario 12 — Overnight journey.** Create a journey that crosses midnight. Expected behavior:
* Correct journey dates.
* Correct departure ordering.
* Correct transfer duration.
* Correct alternative availability.
* Correct decision countdown.

**Scenario 13 — Passenger closes the application.** Close the frontend while the standalone monitoring worker remains active. Introduce a train update or advance time. Expected behavior:
* Monitoring continues.
* Risk and confidence are recalculated.
* Notifications are persisted.
* Updated results appear when the application is reopened.

**Scenario 14 — Fog Mode recovery.** Restore fresh and valid train information. Expected behavior:
* Confidence improves where supported.
* Uncertainty is reassessed.
* Fog Mode recovers where appropriate.
* The passenger receives a meaningful recovery explanation.

🆕 v2 — **additional scenarios**

**Scenario 15 — Wait or Act.**
* (a) The next update is due before the deadline and could change the decision → WAIT_FOR_UPDATE, no "act now" alert.
* (b) Advance the clock so the next update would arrive after the deadline → ACT_NOW, exactly one alert.

**Scenario 16 — Missed milestone as evidence.** Train 1 passes its expected time at an intermediate station with no report. Expected behavior:
* The range moves **later**, with an explanation.
* Risk rises more than with staleness alone.
* Fog Mode activates.

**Scenario 17 — Originating vs through connecting train.** Same Train 1 delay with fog on:
* (a) Train 2 originates at the interchange → risk stays high.
* (b) Train 2 passes through the fog region → its expected delay partially protects the connection, and risk is lower.

Show both side by side in the Lab.

**Scenario 18 — Delay Budget consistency.** Add delay to Train 1 equal to its Delay Budget. Expected behavior:
* The risk level reaches AT_RISK (within tolerance).
* The counterfactual sentence on the previous assessment named this exact change.

**Scenario 19 — Cold-wait (Should).** The recommended alternative creates a 75-minute wait after midnight. Expected behavior:
* The cold-wait flag is displayed and affects ranking.
* No facility information is invented.

**Scenario 20 — Family share link (Should).** Create a link, switch to Plan B, then revoke it. Expected behavior:
* The shared view updates Home-By after the switch.
* After revoking, the link returns 404 with a neutral message.
* No private data appears at any point.

**Scenario 21 — Passenger report (Could).** A passenger reports "at Itarsi" during Fog Mode. Expected behavior:
* Confidence partially recovers.
* The explanation names the passenger report.
* A later conflicting ACTUAL wins and lowers consistency.

---

# PART I — EXPLAINABILITY, SECURITY AND RELIABILITY

## 22. EXPLAINABLE INTELLIGENCE

Every important system decision must include human-readable reasoning.

Avoid unexplained percentages and black-box recommendations.

Use deterministic explanation templates derived from actual backend calculations.

Generate explanations for:

* Connection risk.
* Data confidence.
* Fog Mode activation.
* ETA uncertainty.
* Alternative feasibility.
* Alternative ranking.
* Decision deadline.
* Alert escalation.
* Recovery decisions.
* 🆕 v2: Delay Budget and the counterfactual ("what would change this").
* 🆕 v2: Wait or Act ("why waiting is or isn't worth it").
* 🆕 v2: Home-By ("which trains the 90% figure includes").

Example:

> "Your first train is expected to recover 8 minutes before Nagpur. However, your connecting train remains on schedule, leaving an estimated 7-minute transfer window. Your required transfer duration is 12 minutes. The latest confirmed train observation is 18 minutes old, reducing confidence in this assessment."

No external large language model is required.

## 23. SECURITY AND DATA INTEGRITY

Ensure:

* Existing authentication remains functional.
* Private journeys are owner-scoped.
* Guest access is securely scoped.
* Private demo sandboxes remain isolated.
* Operator privileges are preserved.
* Unauthorized users cannot modify simulation data.
* Invalid train references are rejected.
* Request payloads are validated.
* Sensitive information is not exposed in logs.
* Duplicate events are handled safely.
* Older observations do not incorrectly replace newer observations.
* Database transactions preserve consistent state.
* Journey switching is atomic where necessary.
* Background monitoring is idempotent.
* Cancelled and completed journeys are not monitored unnecessarily.
* Notification content is visible only to its intended recipient.
* 🆕 v2: Share tokens are random, stored hashed, revocable and expiring, and the public payload is minimal (§11.6).
* 🆕 v2: Passenger reports are rate-limited and can never override ACTUAL events.

Use consistent timezone-aware timestamps.

Present Indian Standard Time in the interface according to existing formatting conventions.

Use full dates and times rather than time-only values for backend calculations.

## 24. PERFORMANCE AND RELIABILITY

Implement reasonable optimizations.

Avoid:

* Repeated unnecessary database queries.
* Recalculating every protected journey for every unrelated train event.
* Running expensive simulations when relevant inputs have not changed.
* Excessive history records.
* Excessive frontend polling.
* Duplicate worker processing.
* Uncontrolled notification generation.

Use train-to-journey relationships or suitable database indexes to identify affected journeys.

Cache or reuse calculation results when appropriate.

Do not allow caching to make train information appear fresher than its underlying observations.

Ensure the system remains functional when:

* No historical data exists.
* Platform information is missing.
* One train has no recent observations.
* No alternative services exist.
* The database temporarily fails.
* A monitoring evaluation fails.
* A passenger loses internet connectivity.

Provide meaningful error states rather than misleading predictions.

🆕 v2:
* **Performance budget:** one full journey evaluation (risk + Delay Budget bisection + up to 6 alternatives + Home-By + Wait or Act) must finish in **under 300 ms** on a laptop with 1,000 samples. Use NumPy if it is already acceptable as a dependency; otherwise use plain Python with common random numbers and early exits.
* **(Could) Offline last assessment:** cache the latest dashboard response in the browser (PWA service worker or localStorage) and show it offline with a clear "**as of 08:14, offline**" banner. Never show cached data without that stamp.

---

# PART J — TESTING AND EVALUATION

## 25. TESTING REQUIREMENTS

Preserve all existing tests.

Add comprehensive unit and integration tests for the following.

**Connection engine**
* Positive safety margins.
* Negative safety margins.
* Both trains running late.
* First-train delay recovery.
* Transfer uncertainty.
* Historical-data fallback.
* Unknown probability.
* Confirmed versus predicted missed connections.
* 🆕 v2: Delay Budget bisection, negative budget, unknown budget.
* 🆕 v2: Shared fog factor (β = 0 equals independent sampling).
* 🆕 v2: Originating vs through Train 2.
* 🆕 v2: Best-case floor never violated.

**Fog Score**
* Fresh observations.
* Stale observations.
* Missing observations.
* Source reliability.
* Historical evidence.
* Contradictory observations.
* Missing optional confidence factors.
* Fog Mode activation.
* Fog Mode recovery.
* Uncertainty-range calculation.
* 🆕 v2: Missed-milestone evidence shifts the range later.
* 🆕 v2: Fog Score and range consistency.

**Plan B**
* Alternative discovery.
* Infeasible alternative filtering.
* Alternative ranking.
* Cancelled services.
* No available alternatives.
* Overnight alternatives.
* Recommendation stability.
* Journey switching.
* 🆕 v2: Home-By chain simulation, P(stranded), "stay with original" as an option.

**Decision engine**
* Latest safe interchange arrival.
* Suggested decision deadline.
* Decision state transitions.
* Expired decision window.
* Missing booking information.
* Dynamic deadline extension.
* Dynamic deadline reduction.
* Simulation countdown behavior.
* 🆕 v2: Wait or Act for all four rows of the §10.4A table.

**Notification engine**
* Alert escalation.
* Recovery notifications.
* Cooldown behavior.
* Duplicate prevention.
* Hysteresis.
* Notification acknowledgements.
* Unread notification counts.
* 🆕 v2: Core rule. A risk change without an action change creates no push alert.

**Security and monitoring**
* Guest authorization.
* Journey ownership.
* Sandbox isolation.
* Worker failure recovery.
* Concurrent evaluations.
* Duplicate events.
* Out-of-order events.
* Shared simulation clocks.
* Overnight journey handling.
* 🆕 v2: Share token scope, revocation and expiry; minimal public payload.

🆕 v2 — **Invariant (property-based) tests** (Should; use `hypothesis` if acceptable, otherwise seeded random loops). With everything else fixed:
1. More Train 1 delay → miss probability **never decreases**.
2. A later Train 2 departure → miss probability **never increases**.
3. Longer transfer time → miss probability **never decreases**.
4. A staler last observation → range width **never decreases** and Data Confidence **never increases**.
5. Adding a feasible alternative → Home-By P90 **never gets later**.
6. Re-running the worker with no input changes → **zero** new alerts and **zero** new assessment rows.
7. Same seed + same inputs → **identical** outputs.

Add frontend tests where appropriate.

Run the complete available backend test suite.

Run the frontend production build.

Fix regressions introduced by the implementation.

Report any tests that cannot run and explain the actual reason.

Never claim that tests have passed without executing them.

## 26. CONNECTION PROTECTION BACKTESTING

Extend the existing backtesting functionality to evaluate the quality of connection predictions.

Compare three approaches using identical reproducible scenarios.

* **Baseline 1 — Timetable-only assessment.** Assume both trains follow scheduled timings.
* **Baseline 2 — Constant-delay assessment.** Assume the first train's current delay continues unchanged.
* **Proposed system — RailPulse Fog Mode.** Use: slack-aware ETA forecasting; both train predictions; transfer duration; prediction uncertainty; data confidence; alternative availability; intelligent notification decisions.

Evaluate:

* Missed-connection detection recall.
* False warning rate.
* Prediction accuracy.
* Average alert lead time.
* Brier score where numerical probabilities are available.
* Alternative journey feasibility.
* Duplicate notification rate.
* Robustness when observations are missing.
* 🆕 v2: **Alerts per journey** (lower is better at equal recall).
* 🆕 v2: **Plan B still available at first warning** (% of journeys).

Use identical simulation scenarios across all compared methods.

Include scenarios with fresh data, stale data, shared disruptions and varying transfer durations.

Report the actual measured results.

Do not fabricate accuracy percentages, performance metrics or improvement claims.

Clearly distinguish simulation-based evaluations from validated real-world performance.

🆕 v2:
* **Calibration chart (Should):** bucket predicted miss probabilities into deciles and plot predicted vs observed miss rate on the simulated scenarios. Show it on the How It Works page, labelled as simulation.
* **Show results in the UI:** the backtest summary appears on How It Works and in the Lab, not only in documentation.

---

# PART K — FUTURE AWS READINESS WITHOUT AWS INTEGRATION

## 27. PROVIDER-INDEPENDENT ARCHITECTURE

Although AWS integration is excluded from this development phase, prepare the application for future migration.

Define clean interfaces for:

* Train data provider.
* Journey repository.
* Train observation repository.
* Assessment repository.
* Event publisher.
* Monitoring scheduler.
* Notification provider.

Implement these interfaces using the existing local technologies.

Keep core engines independent of deployment infrastructure.

Create a durable local database-backed event mechanism where appropriate.

Record meaningful events such as:

* TrainStatusUpdated.
* JourneyCreated.
* ConnectionRiskChanged.
* FogModeActivated.
* FogModeRecovered.
* AlternativeRecommendationChanged.
* DecisionDeadlineChanged.
* AlertRequested.
* JourneySwitched.
* 🆕 v2: WaitOrActChanged.
* 🆕 v2: ShareLinkCreated / ShareLinkRevoked.
* 🆕 v2: PassengerReportReceived.

Use structured event payloads containing identifiers, timestamps, data scope and schema versions where appropriate.

Ensure future infrastructure adapters can consume these events without changing the core algorithms.

The eventual architecture should allow:

* Local monitoring scheduler to be replaced by EventBridge.
* Pure Python intelligence functions to run inside Lambda.
* Selected monitoring-state repositories to be migrated to DynamoDB.
* Local notification delivery to be extended or replaced by SNS.

These are architectural boundaries only.

Do not create AWS resources, install AWS SDKs or deploy anything to AWS at this stage.

🆕 v2 — **AWS mapping table** (document in SPEC.md; do not implement):

| Local component (now) | Interface | Future AWS service | Migration note |
|---|---|---|---|
| `scripts/monitor_journeys.py` loop | `MonitoringScheduler` | **EventBridge Scheduler** (rate 1 min) | The schedule triggers the Lambda below |
| `monitor.evaluate_journey()` | pure orchestration | **AWS Lambda** (Python) | Same function; package `engine/` as is |
| FastAPI app | — | **Lambda + API Gateway** (Mangum adapter) | No business-logic change |
| Assessment / alert repositories | `AssessmentRepository` | **DynamoDB** (PK journey_id, SK assessed_at) | Only the repository changes |
| `DomainEvent` outbox | `EventPublisher` | **EventBridge** event bus | Payloads already versioned |
| In-app / SMTP provider | `NotificationProvider` | **SNS** (email topic) | SMS in India needs DLT registration; use email |
| React build (Vercel) | — | **Amplify Hosting** | Static build, same API base URL env var |
| Share link page | — | Amplify + API Gateway | Unchanged |
| (optional) explanation text | template engine | Strands Agents / Bedrock | Only if allowed later; templates remain the fallback |

---

# PART L — DEVELOPMENT EXECUTION

## ✏️ v2 — 28. IMPLEMENTATION ORDER

*Why changed: the original order builds every backend phase before any UI. With v2, a thin end-to-end slice works first, so there's always something demo-ready.*

Implement the project in the following order.

**Phase 1 — Repository inspection**
* Inspect existing frontend and backend.
* Understand existing prediction engines.
* Identify integration points.
* Run existing tests where possible.
* Preserve existing functionality.

**🆕 Phase 1.5 — Thin vertical slice (Must)**

One seeded journey, end to end:
1. planner (minimal) →
2. connection engine with Monte Carlo + Delay Budget →
3. `/dashboard` endpoint →
4. dashboard page showing the recommended action, Delay Budget and risk →
5. one Lab control (delay Train 1) that changes it.

Only after this works, deepen each part.

**Phase 2 — Journey foundation**
* Extend database models.
* Implement journey creation.
* Implement journey validation.
* Implement two-train journey planner.
* Implement journey management.

**Phase 3 — Connection intelligence**
* Implement transfer-time calculator.
* Implement connection safety margin.
* Implement probabilistic risk assessment.
* Integrate existing cascade predictions.
* 🆕 v2: Uncertainty model (§6.2), Delay Budget, counterfactual.

**Phase 4 — Fog Score**
* Track observation freshness.
* Implement confidence factors.
* Implement uncertainty ranges.
* Implement automatic Fog Mode.
* Implement confidence explanations.
* 🆕 v2: Shared `UncertaintyState`, missed-milestone evidence, next expected observation.

**Phase 5 — Smart Plan B**
* Implement alternative discovery.
* Implement feasibility assessment.
* Implement multi-factor ranking.
* Implement alternative comparison.
* Implement journey switching.
* 🆕 v2: Home-By chain simulation.

**Phase 6 — Last Safe Decision Time**
* Implement latest safe interchange arrival.
* Implement suggested decision deadlines.
* Implement decision states.
* Implement countdown functionality.
* Implement recommended actions.
* 🆕 v2: Wait or Act.

**Phase 7 — Notifications and monitoring**
* Implement alert policies.
* Implement notification storage.
* Implement notification centre.
* Implement standalone background monitoring.
* Implement event processing.
* Implement duplicate prevention.

**Phase 8 — Complete frontend integration**
* Build all required pages.
* Integrate API endpoints.
* Implement reusable components.
* Ensure responsive layouts.
* Implement loading, empty and error states.

**Phase 9 — Simulation**
* Extend demonstration data.
* Introduce shared journey clock.
* Build Fog Mode Simulation Lab.
* Implement all mandatory demonstration scenarios.
* 🆕 v2: Judge Mode + baseline side-by-side.

**🆕 Phase 9.5 — Should / Could features**

Share link → transfer presets → cold-wait → timeline charts → calibration → invariant tests → AWS mapping docs → passenger reports → Hindi → PWA.

**Phase 10 — Final validation**
* Execute tests.
* Run frontend production build.
* Run connection backtesting.
* Fix identified defects.
* Update documentation.
* Verify the complete end-to-end workflow.
* 🆕 v2: Record a dry run of the Part M demo script using Judge Mode.

Do not introduce unnecessary complexity before the core features work.

Prioritize a complete functional journey protection workflow over secondary visual enhancements.

## 29. FINAL ACCEPTANCE CRITERIA

The application is considered complete only when a passenger can:

1. Select two valid train legs.
2. Choose an interchange station.
3. Specify transfer requirements.
4. Activate journey protection.
5. View current connection risk.
6. View the connection safety margin.
7. Understand the data-confidence assessment.
8. See uncertainty increase when observations become stale.
9. See Fog Mode activate when appropriate.
10. Receive meaningful connection warnings.
11. View alternative connecting services.
12. Understand why a particular alternative is recommended.
13. Compare original and alternative journeys.
14. View the suggested Last Safe Decision Time.
15. See a dynamic countdown.
16. Receive decision urgency notifications.
17. Switch to an alternative with confirmation.
18. Continue monitoring the updated itinerary.
19. Receive recovery notifications when conditions improve.
20. View the complete journey activity history.
21. Experience all important features through an interactive simulation.
22. 🆕 v2: See the **Delay Budget** and a "what would change this" sentence.
23. 🆕 v2: See **Wait or Act** with the time of the next expected update.
24. 🆕 v2: See **Home-By** (P50/P90) for the current plan and every alternative.
25. 🆕 v2: Run **Judge Mode** end to end without manual steps.
26. 🆕 v2: See the **baseline side-by-side** for the Judge Mode scenario.
27. 🆕 v2 (Should): Share a read-only journey link and revoke it.

Additionally:

* The standalone monitoring worker must operate independently of the frontend when running.
* Existing RailPulse functionality must remain operational.
* Private user data and simulation sandboxes must remain isolated.
* All prediction results must originate from actual backend calculations.
* All alternative services must originate from actual database records.
* All significant decisions must be explainable.
* No AWS services must be integrated.
* No critical features should remain as placeholders.

## 30. DOCUMENTATION AND FINAL DELIVERY

Update README.md and SPEC.md.

Include:

* Product overview.
* Complete feature descriptions.
* System architecture.
* Connection risk algorithm.
* Fog Score calculation.
* Uncertainty model.
* Smart Plan B ranking algorithm.
* Last Safe Decision Time calculation.
* Notification policy.
* Database models.
* API documentation.
* Local installation instructions.
* Required environment variables.
* Database initialization and migration instructions.
* Backend startup commands.
* Frontend startup commands.
* Monitoring worker startup commands.
* Simulation instructions.
* Testing commands.
* Known limitations.
* Simulation versus real-data distinctions.
* Future AWS migration boundaries.
* 🆕 v2: Delay Budget, Wait or Act and Home-By definitions, with worked examples.
* 🆕 v2: The AWS mapping table (§27).
* 🆕 v2: The demo video script (Part M).
* 🆕 v2: A list of every configurable parameter, its default and why.

At the end of implementation, provide a development report containing:

1. All features implemented.
2. Existing functionality preserved.
3. Files created.
4. Files modified.
5. Dependencies installed.
6. Database schema changes.
7. API endpoints added.
8. Tests executed.
9. Actual test results.
10. Backtesting results.
11. Known limitations.
12. Remaining production requirements.
13. Exact commands required to start the complete application.

Do not leave non-functional buttons, unfinished core pages, hardcoded analytics, mock notification histories or fake prediction results.

Do not claim a capability works unless it has been implemented and appropriately verified.

---

# 🆕 v2 — PART M — DEMO VIDEO SCRIPT (under 3 minutes)

*Why: judges see only the video. There is no live demo. Plan it now so the build serves it.*

| Time | Shows | Says (voice-over) |
|---|---|---|
| 0:00–0:15 | A cold, foggy station at night (stock photo) → app title | "Every December, fog delays trains across north India. If you're changing trains, one late train can leave you stranded at 2 AM." |
| 0:15–0:30 | Planner: Delhi → Nagpur → Gondia, "with elderly parent" preset | "Enter both legs once. RailPulse protects the whole journey, not just one train." |
| 0:30–1:30 | **Judge Mode**, steps 1–6 | Narrate each caption: Delay Budget shrinking → Fog Mode activating because a milestone was missed → "No need to decide yet" → "Act now", Plan B with "90% home by" → recovery when Train 2 is also late. |
| 1:30–1:50 | Family share link on a second phone | "Her son, waiting at Gondia, sees the same live estimate." |
| 1:50–2:15 | Baseline side-by-side | "On the same morning, a basic tracker warned late and sent 9 alerts. Fog Mode warned earlier, sent 3, and had Plan B ready." (values from the backend) |
| 2:15–2:40 | Architecture (and later the AWS console) | "Pure-Python engines, a monitoring worker that runs without the app open, and boundaries that map directly to EventBridge, Lambda, DynamoDB and SNS." |
| 2:40–2:55 | Dashboard close-up | "Don't just track your train. Protect your entire journey." |

---

## FINAL PRODUCT VISION

RailPulse Fog Mode must evolve the existing railway tracking application into an uncertainty-aware, proactive railway journey protection system.

It must answer five essential passenger questions:

1. Will I catch my connecting train?
2. How reliable is that prediction?
3. What happens if railway information stops arriving?
4. What is my best alternative journey?
5. When should I make a decision?
6. 🆕 v2: **Do I need to do anything right now, or can I wait for the next update?**
7. 🆕 v2: **When will I actually get home?**

The system must recognize uncertainty instead of hiding it, evaluate recovery options instead of merely reporting delays, and provide actionable recommendations before passenger opportunities disappear.

The three central innovations must remain the defining features of the product:

* **Fog Score** — Know when information cannot be trusted.
* **Smart Plan B** — Always identify the best available recovery option.
* **Last Safe Decision Time** — Know when to act before it is too late.

🆕 v2, made tangible by:

* **Delay Budget** — Know how much more delay you can absorb.
* **Wait or Act** — Know whether the next update is worth waiting for.
* **Home-By** — Know when you'll really get home.

Build the complete functional application using the existing RailPulse technology stack.

Do not integrate AWS services at this stage.

Begin by inspecting the existing repository, then implement the complete system in the specified development order.
