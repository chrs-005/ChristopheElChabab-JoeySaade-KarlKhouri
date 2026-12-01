# Joey Saade handoff

## 2026-10-17 — planning session

Changed: initialized repository documentation, task inventory, and draft auth/API contracts from the supplied brief. Files: README, CONTRIBUTING, `.env.example`, and `docs/`. No endpoints or application code exist.

Checks: inspected empty GitHub clone and extracted brief; generated task inventory. No runtime, automated, Postman, database, or integration checks could run. Remaining: choose stack and topology with team; finish auth/role contract; implement Joey's users, assets, notifications and their tests/evidence. Blockers: stack/database decisions; audit/notification contracts for integrations. Teammates can review the route list and initial ownership; no running API is ready to integrate.

Next unblocked: S-01 setup decision and S-02 authentication/role contract.

## 2026-10-17 — confirmed names and detailed handoff

Joey confirmed all three full names: Joey Saade, Karl Khoury, Christophe El Chabab. The task board, route prefixes and handoffs now use those names. Added the [Joey implementation plan](../joey-implementation-plan.md), including endpoint-by-endpoint real evidence and open architecture decisions. Documentation checks confirmed 54 required endpoint tasks and no source code or runnable tests. Remaining: team stack/database agreement, Joey's own implementation, Postman, running tests and screenshots. Teammates can use the confirmed route prefixes and review the proposed contracts; no API is running yet.

## 2026-10-17 — Joey implementation session

Implemented three FastAPI apps in `joey/users.py`, `joey/assets.py`, and `joey/notifications.py`, with shared auth/database code, SQLite schema, admin bootstrap and retryable outbox. Added `tests/test_joey.py`, `postman/joey.collection.json`, environment template and API docs. All 18 brief routes use `/api/Joey-Saade`; extra admin-role and asset-history routes are documented. Check: `python -m pytest tests/test_joey.py -q` → 5 passed; `python -m compileall -q joey postman` passed. Actual test output is in [evidence](../evidence/joey-pytest-2026-10-17.txt). No Postman screenshots or database screenshots were captured.

Additional check: `python tests/live_smoke.py` passed after starting all three services as separate processes, making real HTTP registration/login calls, and verifying automatic welcome notification delivery plus the database outbox record. [Actual output](../evidence/joey-live-http-2026-10-17.txt). The test uses a temporary database and records no screenshot.

Commits `5b067bb` (implementation) and `8f8fa69` (documentation/evidence) were pushed to `origin/main` on 2026-10-17 using the configured Joey Git identity. The local working tree was clean before this final handoff update.

Remaining: run the apps and Postman against a real local database, capture screenshots, settle team database topology, integrate Karl's assignment/threat/vulnerability triggers and asset FK deletion behavior, and deliver queued audit events once Christophe's API agrees on the schema. Teammates can now consume Joey's signed bearer token conventions and notification creation route. Next unblocked: capture Joey's live Postman/database evidence and review the shared contract with the team.

## 2026-10-19 - Postman correction and nine-service verification

Corrected `postman/generate.py` and regenerated `postman/joey.collection.json` and `postman/joey.environment.template.json`. Asset reads/history now precede cleanup; cleanup deletes the asset and both the created and automatic welcome notifications before deleting the sample user. Each run creates a fresh sample username, email, and notification event ID. Added `tests/postman_joey.py`, which boots all nine real services against a disposable database, runs Newman, checks server logs for tracebacks, and stops the processes.

Checks actually run: `python -m pytest tests/test_joey.py -q` -> 5 passed; `python tests/postman_joey.py` -> 27 requests, 29 assertions, zero failures, no server tracebacks; `python -m pytest tests -q` -> 60 passed, 42 dependency deprecation warnings. Transcripts: [Newman](../evidence/joey-postman-newman-2026-10-19.txt) and [pytest](../evidence/joey-final-pytest-2026-10-19.txt). The first local Newman attempt failed because the new runner bootstrapped `karl_admin` while logging in as `joey_admin`; the runner was corrected before the passing run. No Joey service endpoint behavior changed. Teammates can run the corrected collection and use its ordered cleanup. Remaining: actual Postman GUI and database screenshots, report sections, and review of incident/vulnerability asset references. Next unblocked: capture Joey's U/A/N evidence from a persistent demo database before running Cleanup.

## 2026-10-19 - Deleted user identity regression

Fixed the register-delete-register 500 by adding a durable `user_id_allocations` table. Registration and administrator bootstrap reserve an ID before inserting a user. `joey/common.py` seeds older databases once from live users and historical welcome/user audit events. This preserves outbox event uniqueness and prevents an old bearer token from identifying a new account. The API route and response shapes did not change; database identity behavior did. Files: `joey/schema.sql`, `joey/common.py`, `joey/users.py`, `joey/bootstrap_admin.py`, `tests/test_joey.py`, API/database docs.

Actual checks: focused Joey suite 7 passed after the final token-isolation assertion ([output](../evidence/joey-id-reuse-pytest-2026-10-19.txt)); full suite 62 passed with 42 dependency deprecation warnings before that last test-only assertion; nine-service Newman 27 requests / 29 assertions, zero failures after the ID fix ([output](../evidence/joey-postman-newman-2026-10-19-after-id-fix.txt)). An earlier full-suite attempt was interrupted after repeated migration seeding caused excessive runtime; seeding now runs once and the subsequent full run completed. No new screenshots, commit, or push. Teammates can integrate the durable user IDs and existing welcome event format. Remaining: Postman GUI/database screenshots, common report, and asset references review. Next unblocked: capture U/A/N evidence from the persistent demo database before Cleanup.

## 2026-10-20 - Joey report text and shared section names

Added Joey Saade to the common LaTeX report's non-service section headings already carrying Christophe ElChabab, while retaining Karl's service placeholder and Christophe's screenshot captions. Added `report/joey-implementation.tex` and `report/joey-api.tex` for Joey's Users, Assets and Notifications design, database relationships, permissions, validation, all 18 required route suffixes and two supporting routes. Updated `report/main.tex` and `report/README.md`. Described only checks already recorded in `docs/evidence/`; no Joey GUI/database screenshots or new runtime execution were produced.

Checks: source-to-report route and file review, TeX brace/input structural check and `git diff --check` (results recorded in this session's final response). A TeX compiler was not available locally, so no compiled PDF is claimed. Teammates can integrate the named Joey report sections. Remaining: Joey captures and embeds his actual Postman/database screenshots with captions, reviews the final PDF with the team, and adds genuine Git/CREATES evidence. Next unblocked: capture U/A/N screenshot evidence and place it in the report appendix.

## 2026-10-20 - Screenshot slots and capture order

Added `report/joey-evidence.tex`, 36 named pending-image slots in `report/main.tex`, tracked destination folders under `report/joey-screenshots/`, and `report/JOEY-SCREENSHOT-GUIDE.md`. The guide maps each Postman request and SQLite query to an exact PNG filename and puts populated database views before Cleanup. `report/README.md` now documents automatic loading after recompilation. No screenshot, persistent demo database, runtime request or compiled PDF was created this session.

Checks: compared every guide filename with the 36 LaTeX image paths, checked all destination folders, verified TeX input/brace structure and ran `git diff --check`; see actual local check output in the session. No TeX compiler is installed here, so visual PDF verification remains open. Teammates can compile the report with named pending boxes and replace them with Joey's real PNGs as captured. Next unblocked: Joey runs the persistent demo and captures Postman/database screenshots using the guide; only then can U/A/N-EVID-01 advance.

## 2026-10-20 - One image per evidence category

Joey supplied a Postman Runner view showing all six Users requests in one image and asked to reduce the report evidence slots to one image per category. Replaced the 36 per-request LaTeX slots with 10 folder/database category slots in `report/joey-evidence.tex` and revised `report/JOEY-SCREENSHOT-GUIDE.md`, `report/README.md` and the screenshot-folder README. The three previously saved individual Users PNGs were preserved without alteration; the new whole-folder Users image has its own filename. No image was created from the chat attachment or represented as a saved report screenshot.

Checks: matched all 10 manifest paths to guide filenames and existing destination folders; verified TeX braces/input and `git diff --check`. A TeX compiler is unavailable locally, so PDF layout remains unverified. Teammates can use the concise category capture plan. Next unblocked: save the Users Runner image at its named path, run the remaining folders with Postman's Keep variable values setting, capture populated database categories, then run Cleanup.

## 2026-10-20 - Detailed evidence naming and literal service URLs

At Joey's request, restored one LaTeX slot per Postman request (27) and five numbered database slots in `report/joey-evidence.tex`. The first Users request is `11-Register-employee.png`; remaining files follow the same section/request numbering. Updated `report/JOEY-SCREENSHOT-GUIDE.md`, both report READMEs and report statements about available screenshots. Copied five existing real database PNGs unchanged to their new numbered paths. Existing whole-folder Runner screenshots remain supplementary. Updated `postman/generate.py` and regenerated Joey's exported collection/environment so all three service base URLs are literal. The collection still keeps dynamic IDs and credential variables for repeatable runs without committing secrets; its executed request details show resolved values.

Checks: manifest has 32 unique paths, every path is documented in the guide, and five database paths exist. The exported collection has 27 requests and all 27 URLs begin with a literal localhost service URL. Focused Joey tests passed: 7 passed. A nine-service Newman attempt failed with 22 assertions because ports 8001-8003 were already occupied by the persistent screenshot demo services, so the runner contacted those existing processes rather than its disposable database; registration returned 201 but bootstrap-admin login returned 401. The existing demo servers were left running and their database was not reset by the runner. No successful Newman rerun or PDF build is claimed here. Teammates can use the numbered manifest and retain the existing folder-run results. Remaining: Joey captures 27 individual executed-request images with actual responses, reviews a compiled report, and completes team Git/CREATES evidence. Next unblocked: capture request details from the saved successful Postman run with response persistence enabled; later rerun Newman when ports 8001-8009 are free.

## 2026-10-20 - Report merge resolution

Resolved four merge conflicts in `docs/CONTRIBUTIONS.md`, `report/README.md`, `report/joey-evidence.tex` and `report/main.tex`. Retained the incoming redesigned report, shared API contracts, workflows and Karl's staged work while keeping Joey's 27 per-request slots and five numbered database slots. The five numbered PNGs are byte-identical to Joey's original real database captures. Updated captions and appendix wording to distinguish record views from table schemas and queued events from delivered audit records. The guide still maps all 32 slot paths. Full merged suite: `python -m pytest tests -q` passed 71 tests, 42 dependency deprecation warnings, in 111.79 seconds. `git diff --check` and a no-conflict-marker check passed. XeLaTeX/Tectonic remains unavailable locally, so no compiled PDF or visual review is claimed. Teammates can continue editing the merged report and Karl's integrated service updates. Remaining: 27 detailed Joey Postman screenshots, schema evidence, report compilation/review, final Git evidence. Next unblocked: capture Joey's executed request/response views using the guide.

The upstream AUB cover-logo commit arrived before the merge could be pushed. Its image and title-page placement were incorporated, and the report README now notes that the portable ZIP must be rebuilt. No PDF or ZIP was regenerated.

## 2026-10-20 - Numeric-only evidence filenames

Joey requested simple screenshot names. Changed the 32 `report/joey-evidence.tex` image paths and `report/JOEY-SCREENSHOT-GUIDE.md` mapping to use only two-digit filenames within each existing section folder; for example, Register employee is `01-Users/11.png`. Renamed the five real database copies to `05-Database/51.png` through `55.png` without editing the images. Updated report and screenshot-folder READMEs. No API, Postman request, or database behavior changed. Manifest/path and image-hash checks are recorded in the current session; no PDF build or new screenshot is claimed. Teammates can compile the report with the revised filenames. Remaining: 27 Postman request images, schema evidence, PDF review and final team evidence. Next unblocked: Joey saves the Register employee request capture as `11.png` in `01-Users`.

## 2026-12-01 - Sprint II: Users requirements 1-2

Switched to `sprint2` and added `joey/services/`: shared `buildsupport.py` (staging, pytest in build, installed-wheel check), `joey_testkit.py` (disposable database, test secrets, one user per role), and for Users `build.py`, `Makefile`, `requirements*.txt`, `tests/conftest.py` and `tests/test_users.py`. Also added `joey/services/README.md` and `.gitignore` entries for `target/`. No service source, endpoint or response changed.

Checks actually run (repo `.venv`, Python 3.12.6, PyBuilder 0.13.25): `pytest tests -v` in `joey/services/users` -> 104 passed (transcript later replaced by the `make test` copy). After `pyb clean`, `pyb publish` -> BUILD SUCCESSFUL, with the suite running inside the build and the installed wheel listing 7 routes (transcript later replaced by the `make package` copy). Repository root `python -m pytest` -> 422 passed. The first suite run found one wrong expectation: emails with surrounding spaces are rejected (422), not trimmed. The test now records that behavior. The global Python install has a mismatched Starlette, so a local `.venv` with the pinned requirements is needed.

For teammates: the helper is named `joey_testkit`, not `testkit`. A same-named module made Karl's suites import Joey's copy in a combined run. They passed, but by coincidence. Users list route and response format unchanged, so Karl's Reports source is unaffected.

Remaining: install GNU Make, then capture `make help`, `make package`, `make test` and generated-file screenshots (sdist/wheel, setup.py, JUnit). Do Assets and Notifications requirements 1-2. Then Docker/Compose, profiling, and HTTP errors (the 422->400 change in shared `joey/common.py` must be coordinated with Karl and Christophe). Then the three enhancements. Next unblocked: Assets requirements 1-2.

### Same day: Make, screenshots and coordination

Installed GNU Make 4.4.1 (winget `ezwinports.make`). Under this Make, recipes run through Git's `sh`. The apostrophe in "service's" and the `;` in the `run` help line broke `make help`, so the help text was reworded. Karl's Makefiles contain the same characters; they work under cmd but would fail on a machine where Make picks up `sh`.

Ran in real console windows and captured: `make help`, `make clean` + `make package` (BUILD SUCCESSFUL, 104 tests in the build, wheel check 7 routes), the generated wheel/sdist/JUnit, generated `setup.py`, and `make test` (104 passed). Seven PNGs, three `.txt` transcripts and captions are in [evidence](../evidence/sprint2/joey/README.md).

**Proposal for requirement 5 (needs Karl and Christophe's agreement):** `api_error_handler()` in `joey/common.py` turns every `RequestValidationError` into HTTP 422. The brief requires 400 for invalid input, missing fields and malformed requests. Joey proposes changing that handler to 400, with the same body format (`{"status":"error","message":"Invalid request","errors":[...]}`), and changing the explicit `error(422, ...)` calls in Joey's services to 400. Karl's services call `api_error_handler()`, so their 422 validation responses and the tests that assert 422 would change to 400 too. Christophe's services should also be checked. Alternative: add an opt-in parameter, e.g. `api_error_handler(app, validation_status=400)`, so each owner switches on their own schedule. Please reply before Joey edits `joey/common.py`.

Next unblocked: Assets requirements 1-2, then Notifications.

## 2026-12-01 - Shared error handler (requirement 5, part 1)

Karl agreed to the opt-in design. `api_error_handler(app, record_denial=None, validation_status=422)` in `joey/common.py` now:

- returns `validation_status` for `RequestValidationError`;
- handles Starlette's base `HTTPException`, so unknown routes (404) and wrong methods (405, with its `Allow` header) use `{"status":"error","message":...}`;
- adds an `Exception` handler that returns `500 {"status":"error","message":"Internal server error"}`. Only the exception type and path are logged by `joey.errors`; uvicorn logs the traceback, and the client sees neither.

Users, Assets and Notifications pass `validation_status=400`, and their own `error(422, ...)` calls are now 400. Karl's and Christophe's services keep 422 until they pass the option.

The Postman validation tests now expect 400 (`postman/generate.py`, collection regenerated). `tests/test_joey.py`, the Users suite (four new handler tests) and the docs `joey-api.md`/`api-contracts.md` were updated.

`tests/postman_joey.py` now rewrites the collection's 8001-8003 URLs to the runner's disposable ports in a temporary copy. This fixes the port mismatch recorded on 2026-10-20; the exported collection is unchanged.

Checks: Joey suites 116 passed; full repository 510 passed; Newman 27 requests / 29 assertions / 0 failures, no server tracebacks ([transcript](../evidence/sprint2/joey/joey-postman-newman-2026-12-01.txt)).

For teammates:

- Karl can switch his three services with `validation_status=400`.
- Notification `event_id` deduplication is unchanged; Karl's `playbook-action-{id}-overdue-{user}` alerts rely on it.
- The Users and Assets list routes still return plain lists, which Karl's Reports needs.

Remaining for requirement 5: 503 scenarios for Joey's services, Postman GUI screenshots and explanations. Next: Assets and Notifications requirements 1-2.

## 2026-12-01 - Assets and Notifications requirements 1-2

Added `joey/services/assets/` and `joey/services/notifications/` with `build.py`, `Makefile` (ports 8102/8103), requirements and pytest suites. Assets has 93 tests: validation units, role matrices, search filters, history, and a 409 rollback for a referenced asset. Notifications has 71 tests: caller resolution, event_id deduplication including Karl's overdue-alert format, scoping, idempotent mark-as-read, and RESTRICT. No service code changed.

Actual checks:
- `make clean` + `make package` BUILD SUCCESSFUL for all three services, with 109/93/71 tests inside the builds;
- `make test` 109/93/71 passed;
- the defect-detection check failed a suite for all six injected faults ([output](../evidence/sprint2/joey/joey-2-defect-detection.txt)).

Screenshots, transcripts and captions are in [evidence](../evidence/sprint2/joey/README.md). The Users captures were retaken after the handler change. Git's `core.autocrlf=true` rewrites Makefiles with CRLF on checkout, and GNU Make 4.4.1 builds correctly with that.

Remaining:
- Dockerfiles and the nine-service Compose file (include `karl/services/compose.yaml`);
- 503 cases and Postman GUI screenshots for requirement 5;
- profiling (copy Karl's `docs/evidence/sprint2/karl/profiling/` layout);
- the three enhancements;
- the Word report sections.

Next unblocked: Docker requirement 3.

## 2026-12-01 - Requirement 3: Docker and nine-service Compose

Added a `Dockerfile` and `Dockerfile.dockerignore` allowlist for Users, Assets and Notifications (python:3.12-slim, non-root `app`, `/data` volume, health check, `0.0.0.0` on 8001-8003, no secret in the image) and the root `compose.yaml`. It includes `karl/services/compose.yaml` and `christophe/services/compose.yaml` (pulled the same day), so Karl's and Christophe's entries and variables (`AUDIT_CACHE_*`, `REPORT_BREAKER_*`, `PLAYBOOK_ALERT_*`, `THREAT_FEED_*`) are not copied. Joey's services are on `security-net` and `sprint2-data` with host ports 8101-8103. Users sends to `http://notifications:8003` and `http://audit-logs:8007`. `joey/services/deploy/` holds the evidence scripts. No service code changed.

Actual checks:
- `docker compose config` validated the combined file (9 services, one network, one volume);
- `docker compose build --no-cache` built the three images;
- `up -d --wait` brought all nine containers to healthy from an empty volume;
- signed-in flow through host ports: login, asset create (201), registration (201), the welcome notification delivered by the users container to notifications, audit events in Karl's audit log, and Reports reading all six sources with none unavailable;
- stop/start/restart, and persistence across `down`/`up`.

Screenshots and captions: [evidence](../evidence/sprint2/joey/README.md#requirement-3-docker-and-deployment).

Note for Christophe: his services have no `container_name`, so they appear as `security-platform-threats-1` etc. Service-name DNS (`threats:8004`) works either way; adding `container_name` would only make `docker ps` match the other six.

Next: requirement 5 (503 cases and Postman screenshots).

## 2026-12-01 - Requirement 5: status codes and Postman evidence

`api_error_handler` gained an opt-in `database_unavailable_status`. Joey's three services pass 503: SQLite "unable to open / locked / busy / disk I/O / readonly" errors become 503 with `Retry-After: 5`, and every other unexpected error stays a generic 500. Karl's and Christophe's calls are unchanged (Karl's chmod fault still gives his 500; Christophe has his own middleware).

Added:
- tests: opt-in default check, four unavailable messages, a real directory-as-database failure, a real lock held by another connection, and schema faults that stay 500 (Users 116, Assets 95, Notifications 73 tests);
- `postman/generate_joey_sprint2.py` and `postman/joey-sprint2.collection.json` (23 requests) with an environment template without tokens;
- `joey/services/deploy/postman_env.py` (demo accounts and a private token environment) and `faults.py` (controlled faults plus a Newman runner).

Actual checks:
- Newman with the faults: 23/23 requests passed every check ([output](../evidence/sprint2/joey/joey-5-newman-faults.txt));
- 23 screenshots in the Postman desktop app (Joey's workspace, after Joey re-signed in) with the same faults;
- database restored afterwards: permissions 644, no `_hidden` table, foreign-key and integrity checks clean.

Next: requirement 6 enhancements (Rate Limiting, Health/Readiness, mock notification provider).

## 2026-12-01 - Enhancement 1: Rate Limiting and Throttling (Users)

Added `joey/ratelimit.py` and the `rate_limits` table. Users now has a throttling middleware for every API route (120/60 per address), a login limit per address and account (5/300; the success path clears it), and a registration limit per address (3/60). Answers carry `X-RateLimit-*` headers, and refusals are 429 with `Retry-After`; the first refusal per window becomes a `rate_limited` audit event. The login default was first 5/60. It became 5/300 after the Postman run showed a one-minute window resetting during a slow manual sequence, and five minutes is also the more common lockout. Packaging: `build.py` MODULES, Dockerfile, allowlist and Compose variables.

Test configuration: `tests/conftest.py` (new) raises the limits for the repository-level integration suites, because `tests/test_joey.py` and Karl's `tests/test_karl.py` register more than three accounts from one test client. `joey_testkit.configure` pins the real defaults for the Users suite.

Actual checks:
- Users suite 138 passed;
- full suite 779 passed;
- Postman: five wrong passwords (Remaining 4 to 0), then 429 for the right password, and a registration flood of 201 ×3 then 429;
- console: the 120/60 throttle, audit events in Karl's audit log, and the lockout surviving `docker compose restart users`.

For Karl: `tests/conftest.py` sets `RATE_LIMIT_*` to 100000/60 for everything under `tests/`. Nothing in his files changed.

Next: Enhancement 2, Health/Readiness checks (Assets).

## 2026-12-01 - Enhancement 2: Health and Readiness Checks (Assets)

Added `joey/health.py`, plus `/health` and `/ready` on Assets (outside `/api/Joey-Saade`, no authentication). Readiness checks configuration, the database (with latency), the schema, disk space and the outbox backlog. A failure gives 503 with Retry-After; an outbox backlog only makes the service `degraded`, which is still ready. The probes never create or write the database. The Assets Docker HEALTHCHECK now uses `/ready`.

Actual checks:
- Assets suite 114 passed (95 existing + 19 new);
- Postman: liveness, readiness, database fault (503, while `/health` stays 200) and missing-table fault (503);
- console: Docker marks the container unhealthy after three failed probes and healthy again after the repair, with 0 restarts.

Next: Enhancement 3, mock notification provider (Notifications).

## 2026-12-01 - Requirement 4: profiling and optimisation

Added the `joey/services/profiling/` harness (same tools and pinned versions as Karl's). The baseline is commit `c4256d8`, profiled from a `git archive` export. The cProfile reports showed three causes: `jsonable_encoder` on list answers, a new SQLite connection per unit of work (three per Users request), and full scans for asset history, asset searches and per-user notifications.

Optimisations:
1. `common.db(reuse=True)` and `current_user_reused`: one connection per worker thread, opt-in for Joey's modules only. The shared default is unchanged for Karl and Christophe.
2. Five indexes in `schema.sql`.
3. `JSONResponse` for list answers; `list_users` selects only the public columns.

Results (median of 3 runs):
- Users 44.1 to 15.3 s (2.9x);
- Assets 48.4 to 11.0 s (4.4x);
- Notifications 38.3 to 13.7 s (2.8x);
- per-user notification lookups 59-87x faster in SQL.

Peak memory is higher after the change because reused connections stay open; growth per phase is about the same. This is documented as measured.

A test that shortened SQLite's lock wait now also patches the reused-connection path. Four new tests cover reuse, rollback, replacement after an error and a path change. One bug was found and fixed while writing them: a failed reconnect left a closed connection cached. The slow setup of `tests/test_christophe*.py` was measured on committed code too (7.3 s against 6.4 s for the same test), so it is not caused by this change.

For Karl and Christophe: nothing changes unless you call `db(reuse=True)`. The new indexes are on Joey's tables. Correction from Karl (2 December): Reports reads the full Users and Assets lists and filters by date itself, so the indexes do not help it; any gain for Reports comes from the connection reuse and the direct JSON lists.

## 2026-12-01 - Enhancement 3: Third-Party Notification Provider (mock)

Code in `c4256d8` (pushed). `joey/providers.py` adds `notification_deliveries`: an e-mail copy per notification, sent after the response through the provider at `NOTIFICATION_PROVIDER_URL`.
- Each attempt carries an `Idempotency-Key`; 5xx, 429 and timeouts are retried with doubling backoff, other 4xx fail at once, and a final failure becomes an audit event.
- Rows are claimed with a lease, and a background loop retries every 15 s.
- `joey/mock_provider.py` runs as the `mock-provider` container. `NOTIFICATION_PROVIDER_API_KEY` is in the local `.env`, and `.env.example` lists it.

Actual checks:
- Notifications suite 110 passed (73 existing + 37 new);
- full suite 835 passed before the commit;
- the Compose deployment ran with `mock-provider` healthy;
- console evidence through the host ports: delivery, an outage while the provider was stopped (pending, `provider unreachable`), and recovery (sent after 2 attempts, one message at the provider).

Correction (2 December): a Postman automation process that I believed was stopped kept running and overwrote two of these screenshots in commit `a90120a` (and the report) with Postman dialog captures. Those processes were stopped, all four screenshots were retaken in one run, and the report was rebuilt.

The Postman screenshots for this enhancement were not taken. Automating Postman's import dialog failed twice (30-minute limit), so console captures were used; the requests are in the collection for a manual run.

For Karl: playbook overdue alerts now also produce an e-mail delivery row when the provider is enabled. Event-id deduplication still applies, so a retried alert is e-mailed once.

## 2026-12-02 - Team decisions with Karl: 503 rule and the Reports throttle exemption

Decisions made by Joey Saade on 2 December:
- **503 for an unreachable database is the team rule.** Errors such as "unable to open", "locked", "busy", "disk I/O" and "read-only" give 503 with `Retry-After`. Faults that retrying cannot fix stay a generic 500. Christophe's services already do this in their own middleware (`christophe/common.py`). Karl switches his three services with `database_unavailable_status=503` and redoes his 500 evidence with a fault such as a renamed table.
- **Peer services skip the Users API throttle.** `ratelimit.is_peer_service` compares `X-Service-Key` with `SERVICE_AUTH_SECRET` in constant time. A request with a valid key is not counted against `RATE_LIMIT_API`. The bearer token is still required, and the login and registration limits still apply. Karl adds `X-Service-Key` to the Reports calls to the Users (and Assets) lists. Assets has no throttle, so the header is harmless there.

Actual checks:
- Users suite 146 passed (4 new tests: key exempt and not counted, forged key still throttled, key without a token is 401, login limit unchanged);
- live deployment: 125 `GET /users` with the key all 200 (2.0 s); without it, 119 × 200 then 6 × 429.
