# RailPulse: SPEC (rules, cases, data model)

> The technical spec: the problem, the cascade rule, every case, the data model and the architecture.
> How to run, test and deploy: see the [README](README.md).

## 1. Goals
- An **end-to-end product**, not just an algorithm: prioritised features, every edge case defined.
- **Easy UX for both personas:** the train operator (writes, on a moving train) and the passenger (reads).
- **Working, hosted code** with a **real database** and **authentication/authorization** (log in as a passenger or as a train operator).
- **Mocked parts clearly listed** (see README, "What is mocked"). Maintainable, tested code.

## 2. The problem
Passengers can't tell when a delayed train will reach their station. A delay at Agra may cascade to Nagpur, or be recovered (Chandrapur → Ballarshah is scheduled 30 min but takes ~10). The **train operator** (on the train, the most trusted source) records when the train **enters and leaves** each station and can **override** the expected time of an upcoming station ("not X, X + 30"). The system must **recalculate all later stations** (cascading impact) and show it to the operator, who may override again. **Never overwrite** expected times: keep a **trail of who changed what, and when**, visible in the UI (click Nagpur → 9:00 → 9:15 → 9:10 → actual). Passengers are **read-only**. Assumptions: **infinite tracks at every station** (trains never block each other), operators' phones are online. Rich data collection matters (foundation for future ML).

## 3. Personas and screens
**Entry:** the app opens on the **login page** with three doors: **Loco pilot app** (logs in to 12722 and opens the crew screen: only what the crew needs, no demo controls), **Guided demo** (a fresh journey of its own with step-by-step instructions; demo pages carry a DEMO header) and *Continue as a passenger (no account)*; folded away, the other demo accounts, email login and passenger sign-up. Every other page needs that choice first. Journey clocks, simulated crews, the test lab and the maths live only in the Demo area (`/demo`, `/lab`, `/how`).
**Train operator** (mobile-first, big buttons, minimal typing):
1. Login → My trains (only assigned runs; admin sees all) → **Run console**
2. Console: one **big next-action button** ("ARRIVED AT AGRA" / "DEPARTED FROM AGRA", records the tap time after a **5-second Undo** window; nothing is written if undone; "it happened at a different time…" link); right after every departure a **next station check** card ("Expected arrival at Jhansi 00:54 · Looks right (CONFIRM) / Change (estimate)", from `run_view.next_check`); upcoming stations as two clearly different tiles per station (**↓ Arrives**, sky; **↑ Leaves**, indigo: expected time, delay, scheduled time, a source badge only when it isn't the plain calculated time); **tap a time** → small sheet with **Looks right** (CONFIRM) / **Change this time** (estimate) / history, so the list itself has no buttons; **needs-review banner** (accept system time or enter new estimate); completed stations with **Correct**; **Trail** tab.
3. **Edit sheet:** time (IST), quick chips (−5/+5/+10/+15/+30), **reason required**, **live impact preview** ("4 times change: Nagpur 09:00 → 09:15"), Save.

**Passenger** (read-only, **no account needed**; login/sign-up optional): search trains/stations → **Train view** (asks "Where are you getting off?" first, remembered per train; big "your station: expected HH:MM, X min late, source"; **route timeline** (arrival | track | station | departure; scheduled above, expected/actual below coloured by delay; track filled to the train; train drawn at its station or between two; spare minutes per section from `run_slack_min`; day separators; opens scrolled to the train; also a Route tab in the operator console); last crew update + reason; Updates tab = trail; tap a station → **"How the plan changed"**: plan-vs-actual chart + timeline, ending with a live, unsaved point when only the clock moved the time) → **Station board** (all trains at a station; opening a train pre-selects that station).

**Also for everyone:** **Test lab** (`/lab`, every case below as a one-click journey with independent checks; *Run every case*) · **How it works** (`/how`, the rule, a live what-if calculator with the working per station, learned section times, backtest) · **Why this time?** box in every station history (the engine's working for that time) · download a journey's data (JSON).

## 4. The cascade rule (implemented in `backend/app/engine/cascade.py`)
Per stop: scheduled arr/dep (minutes after origin departure), **fastest run** from previous stop, **shortest halt**, commercial flag, and (learned) **typical run** and **typical halt**.
```
section slack = scheduled run − typical run        halt slack = scheduled halt − typical halt
                (typical = fastest when there is no history; never below fastest)
running:  late  → lateness = max(0, lateness − section slack)     early → stays early
station:  late  → lateness = max(0, lateness − halt slack)
          early → commercial stop: leave at scheduled time;  technical stop: may leave early
precedence: ACTUAL > OPERATOR (estimate) > SYSTEM (calculated) > TIMETABLE
clock:    a time that hasn't happened can't be in the past → pushed to now (flag clock_adjusted),
          but never for stations before the train's last recorded position
override: kept while feasible (≥ earliest possible and ≥ now); if upstream makes it impossible →
          needs_review=True, the system value is used, the override stays visible
confirm:  CONFIRM = "the calculated time is right" → withdraws an earlier override for that time
likely:   the stored and shown forecast uses typical figures; best case = same pass with fastest figures,
          returned as `best` / `best_delay_min` only where earlier than the likely time
learning: (engine/learn.py, pure) typical = median of the latest 30 runs of that section (or halt) by
          earlier journeys of the same train that were ≥ 5 min late there; needs ≥ 3 runs, else none.
          Crew estimates and needs-review are still checked against the FASTEST figure.
```
One forward pass from origin to terminus settles everything (no cross-train dependencies).
Learning uses only trustworthy journeys: the stored history and live-clock journeys outside any demo. Demo, test-lab and
pre-sandbox demo journeys (`scenario = legacy-demo`) never teach the model.
Explanations (`engine/explain.py`, pure) redo every step in words and numbers; the backtest (`engine/backtest.py`, pure)
replays past journeys and scores timetable, best case and likely time (leave-one-out).

### 4.1 Demo simulation (not part of the product rules)
```
journey clock: LIVE: now = real clock.  SIM: now = anchor_sim + (real_now − anchor_real) × speed
               speed 0 = paused, 1 = real time, 120 = 1 real min is 2 h. Re-anchored on every change; never backwards.
taps:          on a SIM clock an ACTUAL later than now moves the clock to it ("it happened then"); LIVE refuses future actuals.
               impact (changes list) is measured from the view before the tap.
skip:          to the simulated crew's next report, else 2 min before the next expected event.
autopilot:     engine/autopilot.py builds the whole journey's reports from a story (late start, incidents warned or not,
               estimates, confirms, typos) with the same learned plan; services.sync_autopilot posts each report through
               apply_event once the journey clock reaches it (same validation as a crew; client_event_id auto-<run>-<i>
               makes concurrent posting safe). Starts when first opened. A train manager can take over (autopilot stops).
private demos: sandboxes; every request names one (X-Sandbox header, default DEMO). Lists, boards and resets are per
               sandbox; writes to another sandbox's journey → 403; reading any journey is allowed.
```

## 5. Cases (all must keep working; most are tests)
| # | Case | Expected behaviour | Test |
|---|---|---|---|
| 1 | On time | timetable shown, source TIMETABLE | engine |
| 2 | Delay fully absorbed | lateness → 0 using slack | engine |
| 3 | Delay partly recovered | lateness shrinks stop by stop, never grows | engine |
| 4 | Delay appears later | new cascade from that station | engine (worked example) |
| 5 | Early running | waits at commercial stops; carries through technical stops | engine |
| 6 | Override later than calculated | accepted, cascades | engine + API |
| 7 | Override earlier than physically possible | **422** with earliest possible time | API |
| 8 | Override made impossible by later upstream delay | needs_review, not silently replaced | engine |
| 9 | Override, upstream improves | override kept | engine |
| 10 | Override then actual | actual wins | engine |
| 11 | No update, time passes | pushed to now, cascades, "No update yet" | engine |
| 12 | Wrong actual | correction = new ACTUAL row with reason + supersedes id | API (validation) |
| 13 | Double tap | `client_event_id` idempotency → duplicate ignored | API |
| 14 | Invalid input (wrong order, future actual, dep before arr, override on passed station) | 422 plain-English message | API |
| 15 | Midnight / multi-day | offsets from origin; UI shows "tomorrow"/date | engine |
| 16 | Passenger writes / operator edits another train | 403 | API |
| 17 | Typed minute vs tapped second (e.g. departure typed in the same minute as a tapped arrival) | accepted and kept in order (snapped to the neighbouring record) | validation |
| 18 | Demo journey archived (manual reset or auto-refresh) | read-only (409 on write), times frozen | demo refresh |
| 19 | Just departed, next arrival not yet checked | `next_check` offered once while that arrival is still ahead (not once overdue); CONFIRM or OVERRIDE clears it | API + read models |
| 20 | Expected time moved only by the clock (no report) | history ends with a live, unsaved point equal to the current view | read models |
| 21 | Guest (no account) | can read everything; any write → 401 | API |
| 22 | Late train, section with history | likely time wins back only what late trains really won back; best case shown beside it | engine + read models |
| 23 | Too little history (< 3 late runs) or none | typical = fastest, likely = best case | engine (learn) |
| 24 | On-time past runs | ignored for learning (no reason to hurry) | engine (learn) |
| 25 | Learned typical faster than "fastest" | clamped to fastest | engine (learn) |
| 26 | Simulated clock: tap "it happened at T" later than now | clock moves to T, recorded at T; live clock refuses | API |
| 27 | Simulated crew journey | every scripted report posts through the normal validation, once; ends COMPLETED; Gitanjali story includes needs-review | simulation |
| 28 | Two reviewers at once | separate sandboxes: different journeys; a write into another demo → 403; reset only archives your own | demo refresh + API |
| 29 | Simulated crew + real crew | "Take over" stops the autopilot and pauses the clock | API |
| 30 | Old demo journeys from before sandboxes | labelled `legacy-demo` once, excluded from learning | simulation |
| 31 | Test lab | all 23 cases pass their own independent recomputation | simulation |
| 32 | Best case only seconds earlier | not shown (compared in whole minutes) | read models |
| — | History tables tampered (UPDATE/DELETE) | DB trigger rejects | API |

**Worked example (must stay true; `test_worked_example_night`, timetable without history, so likely = best case):** Dakshin timetable (SPEC numbers in the test): Nagpur expected **09:00 → 09:00 → 09:00 → 09:11 → 09:23 → 09:33 → 09:30 → actual 09:25**, Ballarshah stays **12:00** throughout (Chandrapur–Ballarshah slack), Itarsi→Nagpur actual 270 min < fastest 275 → `faster_than_model`.

## 6. Data model (`backend/app/models.py`)
`users` (role PASSENGER|OPERATOR|ADMIN, bcrypt hash) · `stations` · `trains` · `route_stops` (offsets, min run, min halt, commercial) · `train_runs` (train + date + scheduled_start + assigned operator + status) · **`run_events` APPEND-ONLY** (ACTUAL | OVERRIDE | CONFIRM, kind arr|dep, value_time, reason, supersedes_event_id, client_event_id unique, created_by, created_at) · **`eta_revisions` APPEND-ONLY** (stop, kind, eta, source, needs_review, caused_by_event_id). `sandboxes` (code, created_at, last_active_at) · `train_runs` also has `sandbox_code`, `scenario` (history | demo:<train> | lab:<case> | legacy-demo), `clock_mode` (LIVE|SIM), `clock_anchor_real`, `clock_anchor_sim`, `clock_speed`, `autopilot` (JSON script), `autopilot_next`; new columns are added by `db.add_missing_columns` (forward-only, idempotent). Typical section/halt times are not stored: they are learned at read time from earlier runs' ACTUAL events (`services.learned_for`). Simulated history (archived runs) is seeded once per train, guarded by a `demo_refreshes` row `history-<number>`. Append-only is enforced by **triggers** (`app/db.py: install_append_only_guards`) on Postgres and SQLite. **Never add code that updates or deletes these tables.** Demo reset archives runs (status) and creates new ones; after `DEMO_AUTO_RESET_MINUTES` without activity this happens automatically, and `demo_refreshes` (unique `replaces` key) ensures only one request does it.

## 7. Architecture
```
frontend/ (React + Vite + Tailwind)  ──/api──▶  api/index.py (Vercel) ─▶ backend/app/main.py (FastAPI)
                                                   routers/ auth · passenger (read) · operator (write) · admin · demo (sandboxes, clock, lab, maths)
                                                   services.py  (load → validate → engine → append event + revisions)
                                                   engine/ cascade · learn · explain · backtest (pure)   autopilot.py (pure)
                                                   clock.py · lab.py · insights.py · db.py · models.py · security.py · seed.py
```
Auth: JWT (HS256, 12 h) with role; read endpoints are open (an optional token must still be valid); every write checks role **and** assignment (`security.ensure_can_operate`). Times are UTC in the DB/API; the UI shows IST. Live updates: polling every 5 s (serverless-friendly).

## 8. Rules for changes
- Keep `engine/cascade.py` pure (no DB, no clock). Add a test for every new rule.
- Never weaken append-only; corrections are new rows.
- Plain-English error messages (operators read them on a moving train).
- Never commit `.env`. Secrets live in `.env` locally and in Vercel env vars.
- Run `pytest -q` (backend) and `npm run build` (frontend) before every commit.
