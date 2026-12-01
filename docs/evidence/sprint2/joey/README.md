# Joey Saade: Sprint II evidence

Screenshots and recorded terminal output for Joey Saade's three services. Every caption uses the report format `<student full name> | <service> | <requirement> | <operation demonstrated>` and can be pasted under the matching image in the Word report.

## How the evidence was recorded

Recorded on 1 December 2026 on Joey's laptop (Users recaptured after the requirement 5 handler change): Windows 11, Python 3.12.6 (repository `.venv` with the pinned requirements), PyBuilder 0.13.25, GNU Make 4.4.1, `sprint2` branch.

- **Screenshots:** each command ran in a new console window with the service folder as working directory. The window was captured after the command finished. The yellow `PS ...>` line is echoed by the capture script before it runs that exact command.
- **Two-part screenshots:** long outputs are captured twice: scrolled to the top (`-start`) and at the end (`-end`).
- **Clean build:** `make clean` deleted `target/` before `make package`, so the build created its virtual environments from scratch.
- **Text copies:** the `.txt` files hold the full output of the same `make` targets from a separate run a few minutes later.
- **Shell:** on this machine GNU Make runs its recipes through Git's `sh`, so the Makefile help text avoids apostrophes and semicolons.

## Requirement 1: PyBuilder and Makefile

### Users and Identity Management

| File | Caption | What it shows |
|---|---|---|
| `users-1-make-help.png` | Joey Saade \| Users and Identity Management \| Requirement 1: PyBuilder and Makefile \| make help | The six Makefile targets and their purpose |
| `users-1-make-package-start.png` | Joey Saade \| Users and Identity Management \| Requirement 1: PyBuilder and Makefile \| make clean and make package (build start) | `pyb clean` removing `target/`, then `pyb publish` creating the build and test venvs, staging only the six `joey/` files Users imports, and running the suite inside the build |
| `users-1-make-package-end.png` | Joey Saade \| Users and Identity Management \| Requirement 1: PyBuilder and Makefile \| make package (build result) | 109 tests passed in the build, then the JUnit report, distribution folder, generated `setup.py`, wheel and Twine check. The wheel is installed in the clean test venv: schema created and 7 API routes listed. BUILD SUCCESSFUL |
| `users-1-generated-packages.png` | Joey Saade \| Users and Identity Management \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | The generated `.whl` and `.tar.gz`, the files packed in the wheel, and the JUnit summary (109 tests, 0 failures, 0 errors, 0 skipped) |
| `users-1-generated-setup-py.png` | Joey Saade \| Users and Identity Management \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The `setup()` call PyBuilder generated from `build.py` and `requirements.txt` (blank lines omitted) |

Text: `users-1-make-help.txt`, `users-1-make-package.txt`.

### Asset Management

| File | Caption | What it shows |
|---|---|---|
| `assets-1-make-help.png` | Joey Saade \| Asset Management \| Requirement 1: PyBuilder and Makefile \| make help | The six Makefile targets and their purpose |
| `assets-1-make-package-start.png` | Joey Saade \| Asset Management \| Requirement 1: PyBuilder and Makefile \| make clean and make package (build start) | `pyb clean`, then `pyb publish` creating the venvs and staging only `joey/__init__.py`, `common.py`, `assets.py`, `schema.sql` |
| `assets-1-make-package-end.png` | Joey Saade \| Asset Management \| Requirement 1: PyBuilder and Makefile \| make package (build result) | 93 tests passed in the build. Distribution, wheel and Twine check; wheel installed in the clean venv with 7 API routes. BUILD SUCCESSFUL |
| `assets-1-generated-packages.png` | Joey Saade \| Asset Management \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | Generated `.whl`/`.tar.gz`, wheel contents, JUnit summary (93 tests, 0 failures) |
| `assets-1-generated-setup-py.png` | Joey Saade \| Asset Management \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The generated `setup()` call |

Text: `assets-1-make-help.txt`, `assets-1-make-package.txt`.

### Notification and Alert Management

| File | Caption | What it shows |
|---|---|---|
| `notifications-1-make-help.png` | Joey Saade \| Notification and Alert Management \| Requirement 1: PyBuilder and Makefile \| make help | The six Makefile targets and their purpose |
| `notifications-1-make-package-start.png` | Joey Saade \| Notification and Alert Management \| Requirement 1: PyBuilder and Makefile \| make clean and make package (build start) | `pyb clean`, then `pyb publish` creating the venvs and staging only `joey/__init__.py`, `common.py`, `notifications.py`, `schema.sql` |
| `notifications-1-make-package-end.png` | Joey Saade \| Notification and Alert Management \| Requirement 1: PyBuilder and Makefile \| make package (build result) | 71 tests passed in the build. Distribution, wheel and Twine check; wheel installed in the clean venv with 6 API routes. BUILD SUCCESSFUL |
| `notifications-1-generated-packages.png` | Joey Saade \| Notification and Alert Management \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | Generated `.whl`/`.tar.gz`, wheel contents, JUnit summary (71 tests, 0 failures) |
| `notifications-1-generated-setup-py.png` | Joey Saade \| Notification and Alert Management \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The generated `setup()` call |

Text: `notifications-1-make-help.txt`, `notifications-1-make-package.txt`.

## Requirement 2: Pytest

### Users and Identity Management

| File | Caption | What it shows |
|---|---|---|
| `users-2-make-test-start.png` | Joey Saade \| Users and Identity Management \| Requirement 2: Pytest \| make test (first tests) | `python -m pytest tests -v`: unit tests for password/email rules, hashing, tokens, secrets and request models, then registration tests |
| `users-2-make-test-end.png` | Joey Saade \| Users and Identity Management \| Requirement 2: Pytest \| make test (result) | Role matrices, profile, role/status and deletion tests; shared error-handler tests; result 109 passed, 0 failed, 0 skipped |

Text: `users-2-make-test.txt`.

### Asset Management

| File | Caption | What it shows |
|---|---|---|
| `assets-2-make-test-start.png` | Joey Saade \| Asset Management \| Requirement 2: Pytest \| make test (first tests) | Unit tests for IP/type/criticality/status/owner validation and model limits, then creation tests |
| `assets-2-make-test-end.png` | Joey Saade \| Asset Management \| Requirement 2: Pytest \| make test (result) | Search filters, update history, delete history and the 409 rollback tests; result 93 passed, 0 failed, 0 skipped |

Text: `assets-2-make-test.txt`.

### Notification and Alert Management

| File | Caption | What it shows |
|---|---|---|
| `notifications-2-make-test-start.png` | Joey Saade \| Notification and Alert Management \| Requirement 2: Pytest \| make test (first tests) | Unit tests for caller resolution and ownership, then service delivery and event_id deduplication |
| `notifications-2-make-test-end.png` | Joey Saade \| Notification and Alert Management \| Requirement 2: Pytest \| make test (result) | Listing, search scoping, detail, mark-as-read and deletion tests; result 71 passed, 0 failed, 0 skipped |

Text: `notifications-2-make-test.txt`.

### Defect-detection check (all three services)

`joey-2-defect-detection.txt`: six rules were broken one at a time in the service code, and each time that service's suite failed. The code was restored after each run.

## Requirement 3: Docker and deployment

Recorded on 1 December 2026 with Docker Desktop (Engine 28.4.0) from the repository root. The root `compose.yaml` includes Karl Khouri's `karl/services/compose.yaml` and Christophe El Chabab's `christophe/services/compose.yaml`, so all nine services run together. The build and image screenshots cover Joey's three images; Karl and Christophe record their own. Secrets came from the git-ignored `.env` and never appear in these screenshots. Commands pass them by name, and `api`/`flow` (from `joey/services/deploy/`) sign in without printing the password or token.

| File | Caption | What it shows |
|---|---|---|
| `joey-3-compose-build-start.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| docker compose build --no-cache (start) | One build per Dockerfile. Each context is 6.6–11.6 kB because of the per-Dockerfile allowlist. Dependencies install before the code is copied. |
| `joey-3-compose-build-end.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| docker compose build --no-cache (result) | Non-root user `app` created and the three images exported as `joey-saade/<service>:2.0.0`. Full output: `joey-3-compose-build.txt`. |
| `joey-3-images.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| image list and configuration | Sizes, user `app`, exposed ports 8001/8002/8003, the `/data` volume and the start command. The image environment has no secret; the running `users` container has the secret names, injected by Compose (values not shown). |
| `joey-3-compose-up-ps.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| fresh compose up, administrator bootstrap and status | `down --volumes` for a fresh database, then `up -d --wait` starts all nine containers (Karl's and Christophe's come from `include:`) and waits until each is healthy. The administrator is created once, with values passed by name. Status, image and port mapping of each container; the volume and network. |
| `joey-3-port-mappings.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| port mappings and host requests | Host ports 8101/8102/8103 map to container ports 8001/8002/8003. A request to each without a token reaches the container and gets its JSON 401. All nine host ports 8101–8109 answer 200. |
| `joey-3-integration.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| signed-in flow across containers | The administrator signs in on Users and Assets accepts that token (201). A new employee registers; the users container delivers the welcome notification to `notifications:8003` and the audit event to `audit-logs:8007`. Reports reads all six sources by service name (users, assets, threats, vulnerabilities, incidents and the audit log), with no unavailable source. |
| `joey-3-network-and-volume.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| service-name DNS and the shared volume | The nine containers on `security-net`; the `users` container resolves `notifications`, `assets`, `audit-logs`, `reports`, `threats` and `incidents` by name. Outbox rows show 6 audit events and 1 notification delivered on the first attempt. `/data/sprint2.db` is owned by `app`, the services run as uid 10001, and nine running containers mount `sprint2-data`. |
| `joey-3-logs.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| docker compose logs | Startup of each service, health checks (`/openapi.json` 200), the 401 replies, the 201 registration and asset, Reports reading the Users and Assets lists from its container address, and the welcome `POST /notifications` 201 coming from the users container's address. |
| `joey-3-stop-start-restart.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| stop, start and restart | Notifications stopped (Exited; port 8103 gives HTTP 000), then started; Assets restarted; all nine healthy again and Joey's three host ports answer 200. |
| `joey-3-persistence.png` | Joey Saade \| Users and Identity Management, Asset Management, Notification and Alert Management \| Requirement 3: Docker and deployment \| data kept across down and up | An asset and a delivered notification are read; `docker compose down` removes all containers (0 left) and the network but keeps `sprint2-data`; after `up` the same rows (same ids and timestamps) are returned. |

## Requirement 5: Error handling and status codes (Postman)

Recorded on 1 December 2026 in the Postman desktop app (v11.88.3, Joey's workspace) against the nine-service Compose deployment from requirement 3 (host ports 8101/8102/8103). The requests are the collection `postman/joey-sprint2.collection.json`, generated by `postman/generate_joey_sprint2.py`. Every request checks its status code and that the error body has `status` and `message`; the 500 and 503 requests also check that the body is exactly the generic message. Each screenshot shows the request (body, Authorization variable or Docs tab), the status, the JSON body and the passed test count.

- **Accounts and tokens:** `joey/services/deploy/postman_env.py` created one demo account per role and filled a private copy of the environment with one-hour tokens for the local deployment. The Authorization tab shows only the variable name (`{{adminToken}}`, `{{employeeToken}}`, ...), never a token, and the private environment file is not committed.
- **Validation (400):** the three services pass `validation_status=400` to the shared handler, so both Pydantic errors (missing or wrongly typed fields) and the services' own rule checks return 400.
- **500 vs 503:** the services also pass `database_unavailable_status=503`. When SQLite cannot reach the database (`unable to open`, `locked`, `busy`, `disk I/O`, `readonly`) the request can succeed later, so the answer is 503 with `Retry-After: 5`. Any other failure, such as a missing table, cannot be fixed by retrying, so it is a generic 500. Neither body contains the exception, the SQL or a path; the detail goes only to the container log.
- **Controlled faults:** applied from outside the containers by `joey/services/deploy/faults.py`, never through an endpoint. 503: the database file is made unreadable (`docker exec -u root users chmod 000 /data/sprint2.db`), then restored with `chmod 644`. 500: one table is renamed (`ALTER TABLE ... RENAME TO ..._hidden`) and renamed back. After the run the file was `-rw-r--r-- app app`, no `_hidden` table remained, `PRAGMA foreign_key_check` was empty and `PRAGMA integrity_check` was `ok`.
- **Newman cross-check:** `joey-5-newman-faults.txt` runs the same 23 requests one at a time with the same faults: 23/23 passed every check.

### Users and Identity Management

| File | Caption | What it shows |
|---|---|---|
| `users-5-400-invalid-email-password.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 400 invalid email and password | Registration with `not-an-email` and a 5-character password; 400 with the password rule |
| `users-5-400-missing-field.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 400 missing required field | Registration without `email`; 400 naming `body.email` as required |
| `users-5-401-missing-token.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 401 missing token | No Auth on `GET /users`; 401 `Missing bearer token` |
| `users-5-401-wrong-password.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 401 wrong password | Login for the demo employee with a wrong password; 401 `Invalid credentials` (the attempt is audited as a Warning) |
| `users-5-403-employee-list.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 403 role not allowed | The employee's token on `GET /users` (administrators and auditors only); 403 |
| `users-5-403-privileged-registration.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 403 privileged role on public registration | Registration asking for `Security Administrator`; 403 `Public registration cannot assign privileged roles` |
| `users-5-404-user.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 404 user does not exist | `GET /users/no.such.user` as the administrator; 404 `User not found` |
| `users-5-500-schema-fault.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 500 unexpected server error | Registration while the `user_id_allocations` table is renamed (controlled fault, explained in the Docs tab); generic 500 body with no internal detail, 3/3 checks |
| `users-5-503-database-unavailable.png` | Joey Saade \| Users and Identity Management \| Requirement 5: Error handling \| 503 database temporarily unavailable | `GET /users` while the database file is unreadable (controlled fault); 503 with `Retry-After: 5` and a generic body, 3/3 checks |

### Asset Management

| File | Caption | What it shows |
|---|---|---|
| `assets-5-400-invalid-ip.png` | Joey Saade \| Asset Management \| Requirement 5: Error handling \| 400 invalid IP address | An asset with `999.1.1.1`; 400 `Invalid IP address` |
| `assets-5-400-unknown-owner.png` | Joey Saade \| Asset Management \| Requirement 5: Error handling \| 400 owner does not exist | An asset owned by user 999999; 400 `Owner does not exist` |
| `assets-5-401-missing-token.png` | Joey Saade \| Asset Management \| Requirement 5: Error handling \| 401 missing token | No Auth on `GET /assets`; 401 |
| `assets-5-403-analyst-create.png` | Joey Saade \| Asset Management \| Requirement 5: Error handling \| 403 role not allowed | The analyst's token on `POST /assets` (administrators only); 403 |
| `assets-5-404-asset.png` | Joey Saade \| Asset Management \| Requirement 5: Error handling \| 404 asset does not exist | `GET /assets/999999`; 404 `Asset not found` |
| `assets-5-500-schema-fault.png` | Joey Saade \| Asset Management \| Requirement 5: Error handling \| 500 unexpected server error | `GET /assets/{id}/history` while `asset_history` is renamed (controlled fault); generic 500 body, 3/3 checks |
| `assets-5-503-database-unavailable.png` | Joey Saade \| Asset Management \| Requirement 5: Error handling \| 503 database temporarily unavailable | `GET /assets` while the database file is unreadable (controlled fault); 503 with `Retry-After`, 3/3 checks |

### Notification and Alert Management

| File | Caption | What it shows |
|---|---|---|
| `notifications-5-400-invalid-type.png` | Joey Saade \| Notification and Alert Management \| Requirement 5: Error handling \| 400 invalid notification type | A notification of type `Spam`; 400 `Invalid notification type or severity` |
| `notifications-5-400-unknown-recipient.png` | Joey Saade \| Notification and Alert Management \| Requirement 5: Error handling \| 400 recipient does not exist | A notification for user 999999; 400 `Recipient does not exist` |
| `notifications-5-401-missing-token.png` | Joey Saade \| Notification and Alert Management \| Requirement 5: Error handling \| 401 missing token | No Auth on `GET /notifications/search`; 401 |
| `notifications-5-403-employee-search.png` | Joey Saade \| Notification and Alert Management \| Requirement 5: Error handling \| 403 role not allowed | The employee's token on `GET /notifications/search`; 403 |
| `notifications-5-404-notification.png` | Joey Saade \| Notification and Alert Management \| Requirement 5: Error handling \| 404 notification does not exist | `GET /notifications/999999`; 404 `Notification not found` |
| `notifications-5-500-schema-fault.png` | Joey Saade \| Notification and Alert Management \| Requirement 5: Error handling \| 500 unexpected server error | `GET /notifications/search` while the `notifications` table is renamed (controlled fault); generic 500 body, 3/3 checks |
| `notifications-5-503-database-unavailable.png` | Joey Saade \| Notification and Alert Management \| Requirement 5: Error handling \| 503 database temporarily unavailable | `GET /notifications/search` while the database file is unreadable (controlled fault); 503 with `Retry-After`, 3/3 checks |


The earlier Newman run of the Sprint I collection after the shared-handler change is kept in `joey-postman-newman-2026-12-01.txt` (27 requests, 29 assertions, 0 failures).

## Requirement 6: Enhancements

### Rate Limiting and Throttling (Users and Identity Management)

Recorded on 1 December 2026 against the nine-service Compose deployment: the Postman desktop app (collection `postman/joey-sprint2.collection.json`, folder `Enhancement - Rate limiting (Users)`) and console windows running `joey/services/deploy/` scripts.

**Design.** `joey/ratelimit.py` keeps fixed-window counters in the shared SQLite table `rate_limits`. A single UPSERT counts the request and starts a new window when the old one has ended, so concurrent requests cannot both read a stale count, and the counters survive a restart and are shared by every worker. Three limits, each set as `<requests>/<seconds>` in the environment; a malformed value stops the service at startup:

| Variable | Default | Key | Purpose |
|---|---|---|---|
| `RATE_LIMIT_LOGIN` | 5/300 | client address + username (case and spaces ignored) | password guessing; one attacker cannot lock other accounts out |
| `RATE_LIMIT_REGISTER` | 3/60 | client address | account flooding |
| `RATE_LIMIT_API` | 120/60 | client address | general throttling of every API route; `/openapi.json` (the health check) and the docs are not counted |

Every counted answer carries `X-RateLimit-Limit`, `X-RateLimit-Remaining` and `X-RateLimit-Reset`; login answers carry the login limit's values. A refused request gets `429 {"status": "error", "message": "Too many requests, retry in N seconds"}` with `Retry-After`. A successful login clears that account's login counter. The first refusal in a window is queued as a `rate_limited` Warning audit event. The client address is the TCP peer; `X-Forwarded-For` is ignored because a client could set it to anything. Peer services that send the shared `X-Service-Key` skip the general API limit only. Karl Khouri's Reports, for example, reads the user list for every report from one container address. The bearer token is still required, and the login and registration limits still apply. This was added on 2 December at Karl's request, after the screenshots below were taken.

**Tests.** 26 tests in `joey/services/users/tests/test_users.py` (22 at first, plus 4 for the peer-service exemption): policy parsing and malformed values, the sixth login refused even with the right password, per-account keys, case-insensitive keys, reset on success, window expiry, one audit event per window, the registration limit, the general throttle, unthrottled health check, persistence across a restart, `X-Forwarded-For` ignored, and 12 concurrent attempts giving exactly 5 × 401 and 7 × 429.

**Limitations.** Behind one shared address (as with Docker's gateway, 172.18.0.1, for every host client) all clients share the address limits; per-account login limits still separate users. A fixed window allows up to twice the limit across a window boundary. Expired counter rows stay until that bucket is used again. Audit events wait in the outbox until the Users service's next delivery run (after a registration), as for all Users audit events.

| File | Caption | What it shows |
|---|---|---|
| `users-6-ratelimit-1-first-attempt.png` | Joey Saade \| Users and Identity Management \| Requirement 6: Rate Limiting and Throttling \| first failed login | Postman: a wrong password for `demo.employee`; 401 with `X-RateLimit-Limit: 5`, `X-RateLimit-Remaining: 4` and `X-RateLimit-Reset: 300` |
| `users-6-ratelimit-2-fifth-attempt.png` | Joey Saade \| Users and Identity Management \| Requirement 6: Rate Limiting and Throttling \| fifth failed login | The same request sent five times within five minutes; still 401, Remaining 0 |
| `users-6-ratelimit-3-blocked-right-password.png` | Joey Saade \| Users and Identity Management \| Requirement 6: Rate Limiting and Throttling \| account locked for this address | The correct password right after: `429 Too Many Requests` with `Retry-After`, Limit 5, Remaining 0; 3/3 checks |
| `users-6-ratelimit-4-registration-flood.png` | Joey Saade \| Users and Identity Management \| Requirement 6: Rate Limiting and Throttling \| registration flood | Four registrations from one address within a minute: 201, 201, 201, then 429 with `X-RateLimit-Limit: 3` and `Retry-After` |
| `users-6-ratelimit-5-throttle-audit.png` | Joey Saade \| Users and Identity Management \| Requirement 6: Rate Limiting and Throttling \| general throttle and audit events | 125 `GET /users` from one address: 8 requests were already counted in the window, so 112 succeed and 13 are refused (8 + 112 = 120). The audit log (Karl Khouri's service, 8107) holds the `rate_limited` Warning events; the outbox shows one event per window, not one per refused request |
| `users-6-ratelimit-6-restart-persistence.png` | Joey Saade \| Users and Identity Management \| Requirement 6: Rate Limiting and Throttling \| limit survives a restart | Five wrong passwords for `demo.analyst` (Remaining 1, 0), `docker compose restart users`, then the correct password is still 429 from the login limit (Limit 5, `Retry-After: 294`); the counter row is still in `rate_limits` |

### Health and Readiness Checks (Asset Management)

Recorded on 1 December 2026 against the Compose deployment, in Postman (folder `Enhancement - Health and readiness (Assets)`) and a console window. The faults were applied and reverted with `joey/services/deploy/faults.py`; afterwards `/ready` answered 200.

**Design.** `joey/health.py` provides two unauthenticated routes outside the API prefix:

- **`GET /health`** (liveness) answers 200 while the process runs and never opens the database. A database outage therefore cannot make an orchestrator restart a process that would recover by itself.
- **`GET /ready`** (readiness) runs five checks:
  - configuration: both secrets present and at least 32 characters;
  - database: opens and answers `SELECT 1`, with the latency;
  - schema: the four tables Assets uses exist;
  - disk: at least `READY_MIN_FREE_MB` (default 50) free;
  - outbox: undelivered events at most `READY_MAX_OUTBOX` (default 1000).

  Any failed check gives 503 with `Retry-After: 5` and names every failed check. An outbox over the limit only gives `degraded`, which still answers 200, because requests are served and only audit delivery is delayed.

**Safety.**
- The probes open the database read-write but never create it, so a missing file stays missing.
- The probes never write.
- Answers carry `Cache-Control: no-store`.
- A body never contains a path, SQL, a secret or exception text; tests check this.
- The Assets Docker `HEALTHCHECK` now uses `/ready` instead of `/openapi.json`, so `docker compose up --wait` and the `depends_on: service_healthy` conditions wait for a really ready service.

**Tests.** 19 tests in `joey/services/assets/tests/test_health.py`:
- liveness without database access;
- every check passing;
- real failures: the database path pointing at a directory, a missing database file that must not be created, renamed tables with recovery, and short secrets whose values must not be shown;
- simulated low disk and a configurable threshold;
- two failures named together;
- a degraded outbox that stays ready, while delivered events do not count;
- a bad threshold setting, no writes, and API routes unaffected.

| File | Caption | What it shows |
|---|---|---|
| `assets-6-health-1-liveness.png` | Joey Saade \| Asset Management \| Requirement 6: Health and Readiness Checks \| liveness | Postman `GET /health` without authentication: 200 `{status: ok, service: assets, uptime_seconds}` |
| `assets-6-health-2-ready.png` | Joey Saade \| Asset Management \| Requirement 6: Health and Readiness Checks \| readiness, all checks pass | `GET /ready`: 200, `ready: true` and the five checks (configuration, database with latency, schema, outbox backlog, disk space) |
| `assets-6-health-3-not-ready-database.png` | Joey Saade \| Asset Management \| Requirement 6: Health and Readiness Checks \| readiness while the database is unreachable | Controlled fault (database file unreadable): 503 `Service not ready: database check failed` with Retry-After; the schema and outbox checks are skipped rather than reported twice; 4/4 checks |
| `assets-6-health-4-live-during-outage.png` | Joey Saade \| Asset Management \| Requirement 6: Health and Readiness Checks \| liveness during the same outage | `/health` still 200 while `/ready` is 503, so an orchestrator would stop routing traffic without killing the process |
| `assets-6-health-5-not-ready-schema.png` | Joey Saade \| Asset Management \| Requirement 6: Health and Readiness Checks \| readiness while a table is missing | Controlled fault (`asset_history` renamed): 503 `schema check failed`, `missing table(s): asset_history`; the database check itself passes |
| `assets-6-health-6-docker-healthcheck.png` | Joey Saade \| Asset Management \| Requirement 6: Health and Readiness Checks \| Docker health check follows readiness | The image's `HEALTHCHECK` calls `/ready`. With the database broken the container becomes `unhealthy` after three failed probes (`/health` 200, `/ready` 503); after the repair it is `healthy` again with 0 restarts |

### Third-Party Notification Provider (mock) (Notification and Alert Management)

Recorded on 1 December 2026 against the Compose deployment, which now also runs `mock-provider` (host 8110, container 8010) on `security-net`. Evidence comes from console windows running `joey/services/deploy/provider_demo.py`, which makes real HTTP calls through the host ports and stops and starts the `mock-provider` container. The same steps are in the Postman collection, folder `Enhancement - Third-party notification provider (Notifications)`.

**Design.** Every new notification can also be sent as an e-mail through an external provider:

- `joey/providers.py` records a delivery row in `notification_deliveries`, in the same transaction as the notification, and sends it after the response. A slow or failing provider therefore never delays or fails notification creation.
- Each attempt sends an `Idempotency-Key` of `notification-<id>-email`, so a retry after a lost answer cannot produce a second e-mail.
- Timeouts, refused connections, 408, 429 and 5xx answers are retried. The backoff doubles each time: 10 s, then 20 s. After `NOTIFICATION_PROVIDER_MAX_ATTEMPTS` (3) the delivery is marked `failed` and a Warning audit event is queued.
- Any other 4xx (a rejected recipient, a wrong API key) fails at once.
- A background loop retries due deliveries every 15 s.
- Workers claim rows with a lease, so two workers never send the same row, and a lease left by a crashed worker expires.

New endpoints:

| Endpoint | Who | Purpose |
|---|---|---|
| `GET /notifications/deliveries[?status=]` | administrators, auditors | every delivery |
| `GET /notifications/{id}/deliveries` | the recipient, administrators, auditors | the deliveries of one notification |
| `POST /notifications/deliveries/retry[?include_failed=true]` | administrators | send due deliveries now; optionally requeue failed ones after an outage |

The provider is chosen by `NOTIFICATION_PROVIDER` (`mock`, or the default `none`). The URL and API key come from the environment, with the key in the git-ignored `.env`, and bad settings stop the service at startup.

**The mock provider.** `joey/mock_provider.py` runs as its own container, so Notifications reaches it over the network as it would a real provider. It provides:

- an `X-Api-Key` check;
- `POST /v1/messages` with idempotency keys;
- `GET /v1/messages`;
- `POST /v1/simulate` with the modes `ok`, `down` (503), `slow` and `reject` (422).

**Tests.** 37 tests in `joey/services/notifications/tests/test_provider.py` call the real mock application through an in-process transport. They cover:

- disabled by default;
- successful delivery and the message format;
- deduplicated events e-mailed once;
- an outage with backoff and the attempt limit;
- the audit event on failure;
- a permanent rejection;
- timeouts and refused connections;
- a wrong key;
- a lost answer not producing a second e-mail;
- recovery through the retry endpoint;
- four concurrent workers sending once;
- lease expiry and an active lease;
- endpoint permissions and filters;
- cascade on delete;
- startup validation;
- the mock's own key check.

**Limitation.** The provider is a mock. Plugging in a real one means implementing the same call (`POST` with an API key and an idempotency key) against that provider's API; the retry, lease and audit logic stays.

| File | Caption | What it shows |
|---|---|---|
| `notifications-6-provider-1-sent.png` | Joey Saade \| Notification and Alert Management \| Requirement 6: Third-Party Notification Provider (mock) \| notification e-mailed through the provider | Both containers running; a new notification (201), then its delivery: `sent`, 1 attempt, the provider's `msg_...` id and the recipient's address |
| `notifications-6-provider-2-outage-pending.png` | Joey Saade \| Notification and Alert Management \| Requirement 6: Third-Party Notification Provider (mock) \| provider outage | `docker compose stop mock-provider`; creating a notification still answers 201, and its delivery is `pending`, 1 attempt, `last_error: provider unreachable` |
| `notifications-6-provider-3-recovered.png` | Joey Saade \| Notification and Alert Management \| Requirement 6: Third-Party Notification Provider (mock) \| recovery after the outage | `docker compose up --wait mock-provider`; the administrator retry sends the waiting e-mail (`sent: 1`), and the same delivery is now `sent` after 2 attempts. If the 15 s background loop runs first, the retry reports `sent: 0` instead |
| `notifications-6-provider-4-console.png` | Joey Saade \| Notification and Alert Management \| Requirement 6: Third-Party Notification Provider (mock) \| provider side and idempotency | Inside the network, the mock provider's own list: after its restart it holds exactly one message for that notification, with Idempotency-Key `notification-13-email`. Notifications' delivery list shows every delivery `sent`, with attempt counts |

