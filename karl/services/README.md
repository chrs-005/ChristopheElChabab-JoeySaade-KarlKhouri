# Karl Khouri: Sprint II service tooling

Build, test and deployment files for Karl Khouri's three services. The service code itself stays in the existing `karl/` and `joey/` packages; nothing here is a copy of it.

| Folder | Service | App | Local port |
|---|---|---|---|
| `audit-logs/` | Security Audit Logging | `karl.audit_logs:app` | 8107 |
| `playbooks/` | Security Playbook and Response Automation | `karl.playbooks:app` | 8108 |
| `reports/` | Security Reports | `karl.reports:app` | 8109 |

Each service folder holds:

- `build.py`: the PyBuilder configuration.
- `Makefile`: the build targets.
- `requirements.txt`: runtime dependencies, which also become the wheel's `install_requires`.
- `requirements-dev.txt`: test and packaging tools.
- `tests/`: the service's pytest suite.
- `Dockerfile` and `Dockerfile.dockerignore`: the service image and its build-context allowlist.

`compose.yaml` runs the three containers together, and `compose.env.example` lists the secrets it expects. `profiling/` holds the requirement 4 workloads and profiling runner.

Two helpers are shared by all three:

- `buildsupport.py` holds plain functions that the three `build.py` files call.
- `testkit.py` holds test fixtures support: a disposable database, test secrets and one user per role.

## Setup

Use Python 3.12. From the repository root, in PowerShell:

```powershell
py -3.12 -m venv ..\.venv312
..\.venv312\Scripts\Activate.ps1
cd karl\services\audit-logs
make install
```

## Requirement 1: PyBuilder and Makefile

`pyb` (or `make package`) runs these steps in order:

1. **prepare**: creates two virtual environments under `target/venv`. `build` gets the runtime and test requirements; `test` gets the runtime requirements only.
2. **stage**: copies only the modules this service imports into `target/staging`, which PyBuilder uses as its source folder. That is the service module, `karl/common.py`, both `schema.sql` files and the shared `joey/common.py` (plus `joey/outbox.py` for playbooks and reports).
3. **run_unit_tests**: runs the service's pytest suite in the `build` venv. Any failure stops the build. It writes `target/reports/pytest-junit.xml` and `pytest-output.txt`.
4. **package**: assembles `target/dist/<name>-2.0.0/` with a generated `setup.py` and `MANIFEST.in`.
5. **publish**: builds the sdist (`.tar.gz`) and wheel (`.whl`) and runs `twine check`. Nothing is uploaded; PyBuilder's separate `upload` task is never used.
6. **wheel check**: installs the wheel into the clean `test` venv, imports the service from that installed copy, creates the schema in a scratch database and lists the API routes.

| Target | Command | Purpose |
|---|---|---|
| `make help` | — | List the targets |
| `make install` | `pip install -r requirements.txt -r requirements-dev.txt pybuilder` | Prepare the active environment |
| `make build` | `pyb package` | Steps 1–4: venvs, staging, tests, distribution folder |
| `make test` | `pytest tests -v` | Run the suite directly, one line per test |
| `make package` | `pyb publish` | Steps 1–6: adds the sdist, the wheel and the wheel check |
| `make run` | `uvicorn <app> --app-dir ../../.. --port <port>` | Serve the service locally |
| `make profile` | `python ../profiling/run_profile.py <service> --label $(LABEL)` | Requirement 4: profile the fixed workload (`LABEL=before` or `after`) |
| `make compare` | `python ../profiling/run_profile.py <service> --compare before after` | Requirement 4: before/after table |
| `make clean` | `pyb clean` + remove caches | Delete `target/` and the pytest cache |

Each recipe is a single `python` or `pyb` command, so the targets behave the same from PowerShell/cmd and a POSIX shell. `make run` needs these values, either exported or in a `.env` file in the service folder:

- `DATABASE_PATH`
- `AUTH_SECRET`
- `SERVICE_AUTH_SECRET`
- `AUDIT_SERVICE_AUTH_SECRET`

`.env` files are git-ignored.

## Requirement 2: Pytest

**Test isolation.** Every test runs against its own SQLite file under pytest's `tmp_path`, with test-only secrets. Queued outbox deliveries are disabled. The Sprint I database, the demonstration database and real `.env` values are never touched.

**Unit tests** call the services' functions directly. They use `pytest.raises` for:

- the time and date-range parser;
- secret validation;
- the Pydantic request models (boundaries and unknown fields);
- assignee rules and execution-state calculation;
- report grouping, period filtering and figure calculation;
- the mapping of upstream failures to 503, 401 and 403.

**API tests** drive each FastAPI app through `TestClient`. They cover:

- successful and failing requests;
- missing records (404) and invalid input (400, including body and parameter type errors);
- conflicts (409);
- the handout's role matrix (200/201 against 401 and 403);
- side effects, such as outbox rows, history rows and immutability.

**Parametrization.** Role matrices and boundary values are parametrized, so each case is reported as its own test.

| Service | Tests | Representative cases |
|---|---|---|
| Audit Logging | 120 | Event deduplication; forged or notification keys rejected; 5-minute clock tolerance at 4 min (201) and 6 min (400); full read-permission matrix including the caller's own history; inclusive search date boundaries; permanent deletion records; immutability trigger; outbox retry after the audit service was down; read-cache hits, invalidation by any writer and access rules |
| Playbooks | 105 | Next-step-number rule (409/400); Pending → In Progress → Completed only, earlier steps first; completion-date limits; reassignment history, notification and audit event; delete blocked while a step is in progress; IDs never reused; old-schema migration; overdue-action alerts, recipients and duplicate prevention |
| Reports | 112 | Grouping with `Unspecified`; record timestamps parsed exactly like request dates; inclusive period filters and unreadable timestamps; CVSS average from numeric scores only; nine upstream failure shapes mapped to 503/401/403; circuit breaker states, transitions and fallback; summary marks failed sources `null`, never zero; reconciliation against the real Users and Audit Logging apps |

To check that the tests catch real defects, six rules were broken one at a time in the service code. Each break made its suite fail:

- analysts losing search/detail access;
- analysts reading user histories;
- step-number gaps being allowed;
- analysts creating playbooks;
- upstream errors mapped to 503 instead of 502 (Sprint II has since made 503 the code for every upstream failure);
- an exclusive report start date.

The code was then restored.

## Requirement 3: Docker and deployment

**Images.** Each service has its own `Dockerfile`, built from the repository root so it uses the existing `karl/` and `joey/` packages:

1. Start from `python:3.12-slim`.
2. Install the service's `requirements.txt` first, so a code change does not reinstall dependencies.
3. Copy only the modules the service imports.
4. Switch to an unprivileged `app` user (uid 10001).
5. Declare `/data` as a volume, with `DATABASE_PATH=/data/sprint2.db`.
6. Expose the container port and add a health check that requests `/openapi.json`.
7. Start uvicorn on `0.0.0.0`.

`Dockerfile.dockerignore` is an allowlist. BuildKit uses it for that Dockerfile only, so the build context holds just the copied files (about 10 kB). Local databases, `.env` files and the other owners' code never reach the image.

**Secrets** are not in the images or in tracked files. Compose reads `AUTH_SECRET`, `SERVICE_AUTH_SECRET` and `AUDIT_SERVICE_AUTH_SECRET` from a git-ignored `.env` in this folder and refuses to start if one is missing.

**Compose** (`compose.yaml`) holds the three entries for the team's nine-service deployment:

| Service | Image | Host → container port | Depends on |
|---|---|---|---|
| `audit-logs` | `karl-khouri/audit-logs:2.0.0` | 8107 → 8007 | — |
| `playbooks` | `karl-khouri/playbooks:2.0.0` | 8108 → 8008 | `audit-logs` healthy |
| `reports` | `karl-khouri/reports:2.0.0` | 8109 → 8009 | `audit-logs` healthy |

- **Network and storage:** all three join the `security-net` bridge network and mount the `sprint2-data` volume at `/data`. Both have fixed names so the other owners' containers can join them.
- **Container addresses:** containers call each other by service name and container port, for example `AUDIT_SERVICE_URL=http://audit-logs:8007`.
- **Report sources:** Reports reads its upstream data from the other owners' addresses (`http://users:8001/...`, `http://threats:8004/...`). The root `compose.yaml` runs all nine services; with only these three containers, those sources answer 503.
- **Restarts:** every container uses `restart: unless-stopped`.

```powershell
cd karl\services
copy compose.env.example .env      # then replace the three placeholders
docker compose up -d --build --wait
docker compose ps
docker compose logs audit-logs
docker compose stop reports; docker compose start reports; docker compose restart playbooks
docker compose down                # keeps the sprint2-data volume; add --volumes for a fresh database
```

Joey Saade integrates the nine-service file. It can pull these entries in with `include: [karl/services/compose.yaml]` or copy them unchanged.

## Requirement 4: Profiling and optimisation

`profiling/` holds the harness. `workloads.py` defines one fixed workload per service, and `run_profile.py` runs it under each tool. The tools are pinned in `profiling/requirements-profiling.txt`.

**Workload.**
- Each run uses the real FastAPI app in-process through Starlette's `TestClient`, so routing, validation, the token check, SQLite and JSON serialisation are all measured.
- Each run starts from a fresh SQLite file, seeded from a fixed random seed. The data is the same every time:
  - Audit Logging: 20,000 stored log entries.
  - Playbooks: 400 playbooks with 6 steps each.
  - Reports: six simulated upstream services (2,000 to 20,000 records each) that answer after 20 ms.
- Outbox delivery is switched off, as in the test suites.

**Procedure.** Each tool gets its own clean run, so one profiler's overhead never shows up in another's numbers:

| Step | Tool | Output |
|---|---|---|
| Timing | `time.perf_counter`, 3 runs, no profiler | median, min and max per phase in `summary.txt` |
| Functions | `cProfile` (all threads on Python 3.12) | `cprofile.prof`, `cprofile.txt` |
| Lines | `line_profiler` on the service functions | `line-profile.txt` |
| Memory | `memory_profiler`: RSS per phase, plus line-by-line for the heaviest request | `memory.txt` |
| Coverage | `coverage.py` over the workload, `pytest-cov` over the suite | `coverage.txt` |

**Steady CPU.** On this hybrid-core laptop, Windows 11 can move a background process onto the efficiency cores (EcoQoS). In trial runs that made identical code 3–6x slower from one run to the next. The harness therefore opts its own process out of power throttling and raises its priority. Nothing else on the machine changes.

**Same procedure before and after.** `--commit` exports an earlier commit's `joey/` and `karl/` folders with `git archive` into a temporary folder and profiles that code. The "before" and "after" runs therefore use the same harness, workload and machine state, and nothing in the repository is checked out or stashed.

```powershell
python -m pip install -r karl\services\profiling\requirements-profiling.txt
cd karl\services\audit-logs
python ..\profiling\run_profile.py audit-logs --label before --commit 868d9a6
make profile LABEL=after
make compare
```

Results, the three optimisations per service and their limitations are in [`docs/evidence/sprint2/karl/profiling/`](../../docs/evidence/sprint2/karl/profiling/).

## Requirement 5: Status codes

All three services return errors as `{"status": "error", "message": "..."}` through the shared `api_error_handler` (`joey/common.py`):

| Code | When |
|---|---|
| 400 | Invalid input: request-body and parameter validation (`validation_status=400`), unknown fields, bad dates or filters |
| 401 | Missing, invalid or expired token; wrong service key |
| 403 | The caller's role may not perform the operation |
| 404 | The record or route does not exist |
| 409 | Conflict or invalid workflow transition (Playbooks) |
| 500 | Unexpected error that retrying cannot fix, for example a table the request needs is missing. Generic message; the detail goes only to the server log |
| 503 | Temporarily unavailable, with `Retry-After: 5`: the database cannot be reached ("unable to open", locked, busy, disk I/O or read-only; `database_unavailable_status=503`). Reports also answers 503 when an upstream service fails or its circuit is open |

The 503 rule for an unreachable database is the team's rule for all nine services (agreed with Joey Saade and Christophe El Chabab on 2 December 2026).

Each suite tests both server-side cases with controlled faults: the database path pointing at a folder gives 503 with `Retry-After`, and a renamed table gives the generic 500. Neither response contains a path, a SQLite message or a traceback.

**Users throttle.** Reports sends the shared `X-Service-Key` with its calls to the Users and Assets lists, next to the user's token. Joey Saade's Users service then leaves those calls out of its per-address API limit (120 requests per minute), which would otherwise count every report against one limit, because all Reports calls come from one container.

## Enhancement: Circuit breaker on Security Reports

Reports builds its figures by calling six other services. Before this change, a service that was down cost every report the full upstream timeout (5 s by default), on every request. Now each source has its own circuit breaker in `karl/reports.py` (`CircuitBreaker`, `fetch`):

| State | Behaviour | Moves to |
|---|---|---|
| `closed` | Requests go to the upstream. Consecutive failures are counted; a success resets the count. | `open` after `REPORT_BREAKER_FAILURES` (default 3) consecutive failures |
| `open` | Requests fail at once with 503 and `circuit open, retry in N s`, without calling the upstream. | `half_open` once `REPORT_BREAKER_RESET_SECONDS` (default 30) have passed |
| `half_open` | Exactly one trial request goes through; others still fail fast (`trial request in progress`). | `closed` if the trial succeeds, `open` for a full period if it fails |

- **What counts as a failure:** a timeout, a connection error, a non-200 reply, invalid JSON or an unexpected body. An upstream 401/403 means the service is up and only refused this caller, so it counts as a success.
- **Fallback:** a single report returns 503 naming the source. The summary lists the source under `unavailable` with that 503 and still reads the healthy sources. No cached records are substituted, because they were read with another caller's token and would bypass the upstream permission checks.
- **Observability:** `GET /api/Karl-Khouri/reports/circuits` (administrators and auditors, read-only) returns each breaker's state, failure count, settings, time until the next trial and last error. Each state change is logged as `circuit <source>: <old> -> <new> (<reason>)`.
- **Configuration:** `REPORT_BREAKER_FAILURES` and `REPORT_BREAKER_RESET_SECONDS` are in `.env.example` and `compose.yaml`. An invalid value stops the service at startup.
- **Tests:** 24 new tests in `reports/tests/test_reports.py` drive every transition with a controllable clock, the fail-fast and fallback paths, per-source isolation, the status endpoint's access rules and the settings check. Four deliberate breaks were each caught by the suite: a failed trial not reopening, half-open letting every request through, caller denials counting as failures, and the circuit never leaving `open`.
- **Limitations:** state is held in memory per process, so each uvicorn worker has its own breakers, and a restart starts closed. The container runs one worker.

## Enhancement: Caching on Security Audit Logging

Requirement 4 showed that a full log listing of 20,000 entries takes over 100 ms, nearly all of it reading rows and encoding about 7.5 MB of JSON. Auditors repeat the same listings and searches while the data changes far less often. `karl/audit_logs.py` (`ReadCache`, `cached_rows`) now keeps the encoded responses of the three heavy reads:

- `GET /logs` (full listing), keyed on the endpoint;
- `GET /logs/search`, keyed on the normalised SQL and values, so `start_date=2026-10-01` and `2026-10-01T00:00:00Z` share one entry;
- `GET /logs/user/{user_id}`, keyed on the user ID.

Single-entry reads are not cached: they are one indexed lookup.

**Invalidation.**
- Triggers in `karl/schema.sql` add 1 to an `audit_log_version` counter on every insert, deletion or update of `audit_logs`. This includes the update SQLite makes when the Users service deletes a user (`ON DELETE SET NULL`) from another process.
- Each cached read reads the counter and runs its query in the same read transaction. When the counter differs from the one the cache was built at, the whole cache is cleared first.
- A random `generation` stored with the counter tells databases apart, so a replaced database file whose counter happens to match is still a change.
- A response built while the data changed is not stored.

**Access rules.** The role check runs before the cache is consulted, and the cached body is the same for every role allowed to read it. A cached listing is therefore never served to an analyst or employee (still 403), and a denied request still writes its `unauthorized_access` entry, which invalidates the cache like any other insert.

**Limits and visibility.**
- Least-recently-used eviction above `AUDIT_CACHE_MAX_ENTRIES` (default 256) or `AUDIT_CACHE_MAX_MB` (default 64). A body larger than the byte limit is never stored, and `AUDIT_CACHE_MAX_ENTRIES=0` turns the cache off. Invalid values stop the service at startup.
- Every cached read returns `X-Cache: HIT` or `X-Cache: MISS`, with the same bytes either way.
- `GET /api/Karl-Khouri/logs/cache` (administrators and auditors, read-only) returns entries, bytes, hits, misses, hit ratio, invalidations and evictions.

**Measurements.** `profiling/cache_benchmark.py` uses the requirement 4 data (20,000 entries, fixed seed). Its output is in [`docs/evidence/sprint2/karl/caching/`](../../docs/evidence/sprint2/karl/caching/):

| Read | Cache off | Hit | Faster |
|---|---|---|---|
| Full listing (20,000 rows, 7.5 MB) | 131.1 ms | 6.0 ms | 21.8x |
| Search `start_date=2026-10-15` (3,287 rows) | 26.6 ms | 2.5 ms | 10.5x |
| Search `action=login_failed` (1,649 rows) | 16.3 ms | 2.1 ms | 7.9x |
| User history (979 rows) | 8.4 ms | 1.9 ms | 4.5x |
| Search `subject_id=123` (36 rows) | 2.2 ms | 1.8 ms | 1.2x |

- **Mixed sequence:** 400 requests, about 5% of them inserts, took 10.9 s with the cache off and 3.8 s with it on (2.9x), with a 73% hit ratio and 14 invalidations.
- **Misses:** a miss costs the same as the cache being off, within run-to-run variation.
- **Inserts:** service-key inserts took 4.34 ms with the version triggers and 4.45 ms without them. The triggers' cost is below the variation between runs.
- **Fixed floor:** about 1.8 ms of every request is routing, the token check and the version read. Small searches therefore gain little.

**Tests.** 23 new tests in `audit-logs/tests/test_audit_logs.py` cover:
- hits with identical bodies;
- invalidation by service inserts, deletions, recorded denials and a user deletion made through a separate SQLite connection;
- a replaced database;
- role checks on cached data;
- shared and separate search keys;
- LRU and byte-limit eviction, the in-flight change guard and the disabled mode;
- the status endpoint's access rules and the settings check.

Four deliberate breaks were each caught: never clearing the cache, no trigger for updates, storing a response built during a change, and ignoring the database generation.

**Limitations.**
- The cache is in memory per process: each uvicorn worker has its own, and a restart starts empty.
- Restoring an older backup of the same database file while the service runs keeps its generation. Restart the service after a restore.
- The requirement 4 profiling harness runs with the cache off (`AUDIT_CACHE_MAX_ENTRIES=0`), so those numbers stay comparable with the commit they were measured on.

## Enhancement: Incomplete Workflow Alerts on Security Playbooks

A response action that nobody starts holds up its whole playbook, because later steps cannot begin before it. `karl/playbooks.py` (`scan_overdue_actions`, `alert_loop`) now finds actions left `Pending` too long and tells the person responsible.

**Detection.**
- An action is overdue when its status is still `Pending` and it was created more than `PLAYBOOK_ALERT_PENDING_MINUTES` ago (default 1440, one day).
- Actions that are `In Progress` or `Completed` are never alerted.
- The responsible user is the assignee. An unassigned action goes to the playbook's creator, and the message says it has no assignee.

**When it runs.**
- A background task started with the app checks every `PLAYBOOK_ALERT_INTERVAL_SECONDS` (default 300). A failed run is logged and the next one tries again. `0` turns the background check off.
- An administrator can run the same check at once with `POST /api/Karl-Khouri/actions/alerts/scan`.
- `GET /api/Karl-Khouri/actions/alerts` (administrators, analysts, auditors) lists the alerts sent and each action's current status.

**Notification.**
- Each new alert is written in one transaction: an `action_alerts` row, a `Security Alert` notification in the outbox, and a `response_action_overdue` audit event.
- The notification uses the playbook's severity, with the title "Response action overdue" and a message naming the step, playbook, wait and limit.
- The existing outbox delivers the notification to the Notifications service and retries it if that service is down.

**Duplicate prevention**, in three layers:
1. `action_alerts` has `UNIQUE(original_action_id, user_id)`, written with `INSERT OR IGNORE`, so a repeated check, overlapping checks or a second worker add nothing.
2. The notification's `event_id` (`playbook-action-{id}-overdue-{user}`) is unique in the outbox.
3. The Notifications service returns the stored notification when the same `event_id` arrives again, so a delivery retried after a lost reply is not stored twice.

A reassigned action alerts its new assignee once, and the previous assignee is not alerted again.

**Tests.** 24 new tests in `playbooks/tests/test_playbooks.py` cover:
- the threshold boundary (1439 vs 1441 minutes) and a configurable threshold;
- the assignee and creator recipients, and the message;
- repeated and overlapping checks (four threads at once);
- reassignment, and started or completed actions;
- delivery to the real Notifications app, including a redelivery that must not duplicate;
- the scan and list endpoints and their access rules;
- history after a playbook is deleted;
- the background task running on its own;
- the settings check.

Four deliberate breaks were each caught: removing the duplicate guard, ignoring the threshold, alerting in-progress actions, and not routing unassigned actions to the creator.

**Live check.** Real uvicorn servers for Playbooks and Notifications shared one temporary database, with a 3-second limit and a 2-second check:
- the background check alerted the analyst within one cycle;
- the Notifications service stored one "Response action overdue" notification;
- seven more checks and a manual scan added nothing (`already_alerted: 1`).

**Limitations and assumptions.**
- The wait is measured from the action's creation, so a reassigned action that is already overdue alerts its new assignee at the next check.
- An action is alerted once per responsible user; there are no repeat reminders.
- With several workers, each runs the background check, which is safe because of the unique row.
- The requirement 4 profiling harness turns the background check off.

Recorded output is in [`docs/evidence/sprint2/karl/`](../../docs/evidence/sprint2/karl/).
