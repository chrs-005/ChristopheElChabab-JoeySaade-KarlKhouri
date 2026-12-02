# Karl Khouri: Sprint II evidence

Screenshots and recorded terminal output for Karl Khouri's three services (requirements 1–5 and the three enhancements). Each caption follows the report format `<student full name> | <service> | <requirement> | <operation demonstrated>` and can be pasted under the matching image in the Word report.

## How the evidence was recorded

Requirements 1 and 2 were recorded again on 3 December 2026 with the final code (only the generated `setup.py` screenshots are from 30 November; `build.py` and `requirements.txt` have not changed since). Windows 11, Python 3.12.10, PyBuilder 0.13.25 and GNU Make 4.4.1, from the `sprint2` branch.

- **Terminal:** each command ran in a new Windows Terminal window. The service folder was the working directory and the Python 3.12 virtual environment was active.
- **Clean start:** before each `make package`, `make clean` deleted `target/`. Each build therefore created its virtual environments from scratch, which explains the longer `prepare` times.
- **Two-part screenshots:** long outputs are captured twice, once scrolled to the top (`-start`) and once at the end (`-end`).
- **Text copies:** the `.txt` files hold the full text output of the same commands, from a second clean run on 3 December.

## Requirement 1: PyBuilder and Makefile

### Security Audit Logging

| File | Caption | What it shows |
|---|---|---|
| `audit-logs-1-make-help.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| make help | The Makefile targets and what each one does |
| `audit-logs-1-make-package-start.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| make package (build start) | `pyb publish` creating the build and test venvs, staging only the modules this service imports, then running the suite inside the build (120 passed) |
| `audit-logs-1-make-package-end.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| make package (build result) | Distribution, wheel and Twine check, then the wheel installed in the clean test venv and started from there: the tables it creates and the 7 API routes, BUILD SUCCESSFUL |
| `audit-logs-1-generated-packages.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | The generated `.tar.gz` and `.whl`, the files packed in the wheel, and the JUnit summary (120 tests, 0 failures) |
| `audit-logs-1-generated-setup-py.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The `setup()` call PyBuilder generated from `build.py` and `requirements.txt` (blank lines omitted) |

### Security Playbook and Response Automation

| File | Caption | What it shows |
|---|---|---|
| `playbooks-1-make-help.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| make help | The Makefile targets and what each one does |
| `playbooks-1-make-package-start.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| make package (build start) | Venv creation, module staging (including the shared outbox helper) and the suite run inside the build (105 passed) |
| `playbooks-1-make-package-end.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| make package (build result) | Distribution, wheel, Twine check and the installed-wheel check (9 API routes), BUILD SUCCESSFUL |
| `playbooks-1-generated-packages.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | Generated archives, wheel contents and JUnit summary (105 tests, 0 failures) |
| `playbooks-1-generated-setup-py.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The generated `setup()` call, including `httpx` as a runtime dependency |

### Security Reports

| File | Caption | What it shows |
|---|---|---|
| `reports-1-make-help.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| make help | The Makefile targets and what each one does |
| `reports-1-make-package-start.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| make package (build start) | Venv creation, module staging and the suite run inside the build (112 passed) |
| `reports-1-make-package-end.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| make package (build result) | Distribution, wheel, Twine check and the installed-wheel check (7 report routes), BUILD SUCCESSFUL |
| `reports-1-generated-packages.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | Generated archives, wheel contents and JUnit summary (112 tests, 0 failures) |
| `reports-1-generated-setup-py.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The generated `setup()` call, including `httpx` as a runtime dependency |

## Requirement 2: Pytest

| File | Caption | What it shows |
|---|---|---|
| `audit-logs-2-make-test-start.png` | Karl Khouri \| Security Audit Logging \| Requirement 2: Pytest \| make test (collection and unit tests) | 120 tests collected; time parsing, secret validation, request-model boundaries and the credential checks |
| `audit-logs-2-make-test-end.png` | Karl Khouri \| Security Audit Logging \| Requirement 2: Pytest \| make test (API tests and result) | Role matrix, search filters and date boundaries, deletion records, immutability and outbox retry; 120 passed |
| `playbooks-2-make-test-start.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 2: Pytest \| make test (collection and unit tests) | 105 tests collected; request models, forward-only status changes, assignee rules and the create/read permission matrices |
| `playbooks-2-make-test-end.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 2: Pytest \| make test (API tests and result) | Next-step-number rule, ordered execution, completion dates, reassignment history, delete rules and the old-schema upgrade; 105 passed |
| `reports-2-make-test-start.png` | Karl Khouri \| Security Reports \| Requirement 2: Pytest \| make test (collection and unit tests) | 112 tests collected; grouping, period filters, CVSS average and the nine upstream-failure mappings (503/502/401/403) |
| `reports-2-make-test-end.png` | Karl Khouri \| Security Reports \| Requirement 2: Pytest \| make test (API tests and result) | Role matrix, invalid periods, 404, audit events, failed sources marked unavailable and reconciliation with the real services; 112 passed |

The single warning in every run is a deprecation notice from `starlette`'s test client, not from the service code.

## Requirement 3: Docker and deployment

Run from `karl/services/` with Docker Desktop 29.9.2 (Compose v5.6.1). The three images come from the service Dockerfiles, and `compose.yaml` runs the three containers on the `security-net` network with the shared `sprint2-data` volume. Secrets came from a local `.env` that is git-ignored and never appears in these screenshots. Each command line reads `$key` from it without printing the value.

These screenshots cover all three services at once, so each caption names all three.

| File | Caption | What it shows |
|---|---|---|
| `karl-3-compose-build-start.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| docker compose build --no-cache (start) | One build per Dockerfile. Each context is 8–15 kB because the per-Dockerfile allowlist sends only the files the image copies. Dependencies install before the code is copied. |
| `karl-3-compose-build-end.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| docker compose build --no-cache (result) | Non-root user created, images exported as `karl-khouri/<service>:2.0.0`; all three built. Playbooks reuses layers identical to Reports within the same build, hence its `CACHED` steps. |
| `karl-3-images.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| image list and configuration | Image sizes, user `app`, exposed container ports 8007/8008/8009, the `/data` volume, the start command, and the full image environment, which holds no secret |
| `karl-3-compose-up-ps.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| fresh compose up and status | `down --volumes` for a fresh `sprint2.db`, then `up -d --wait`; Playbooks and Reports wait until Audit Logging is healthy. Status, image and port mapping of each container; the volume and network. |
| `karl-3-port-mappings.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| port mappings and host requests | Host ports 8107/8108/8109 map to container ports 8007/8008/8009. A request to each host port without a token gets the service's 401 reply. |
| `karl-3-network-and-volume.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| service key, container DNS and shared volume | The host sends a security event to Audit Logging with the service key (201). Playbooks calls `http://audit-logs:8007` by service name. Reports reads the same row from the shared `/data/sprint2.db`. The network lists the three container addresses. |
| `karl-3-logs.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| docker compose logs | Startup of each container, health-check requests (`/openapi.json`, 200) and the requests from the previous screenshots: 401 replies, the 201 event, and Playbooks' call from 172.18.0.4 |
| `karl-3-stop-start-restart.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| stop, start and restart | Reports stopped (Exited, port 8109 does not answer, HTTP 000), then started; Playbooks restarted; all three healthy again and Reports answers again |
| `karl-3-persistence.png` | Karl Khouri \| Security Audit Logging, Security Playbook and Response Automation, Security Reports \| Requirement 3: Docker and deployment \| data kept across down and up | The stored event is read, then `docker compose down` removes the containers and network but keeps the `sprint2-data` volume. After `up`, the same row (same id and timestamp) is still there. |

**Limitation.** Requests with a user token need a user account, and accounts are created by Joey Saade's Users service (login and the bootstrap administrator). That container is not part of these three entries. So these screenshots show token-free behaviour (401), service-key writes (201), networking and persistence. Signed-in flows can be shown once the Users container joins `security-net` in the nine-service deployment. Until the other owners' containers join, Reports also answers 503 for their sources by design.

## Requirement 4: Profiling and optimisation

The full write-up, with the workload, environment, tool versions, commands, the three optimisations per service, results and limitations, is in [`profiling/README.md`](profiling/README.md). The raw outputs are in `profiling/<service>/before/` and `after/`.

The screenshots display those recorded files in a terminal; `make compare` regenerates the comparison from them. To fit the window:
- the summaries leave out the first title line and blank lines;
- line-profile excerpts cut long source lines at the window edge (the files hold the full lines).

"Before" is the code of commit `868d9a6`; "after" is the optimised code. Both were measured with the same harness on the same machine, back to back.

### Security Audit Logging

| File | Caption | What it shows |
|---|---|---|
| `audit-logs-4-before-summary.png` | Karl Khouri \| Security Audit Logging \| Requirement 4: Profiling \| baseline measurements | Command, environment, tool versions, workload, the median of 3 runs per phase, SQL time of each search, memory per phase and coverage, for the original code |
| `audit-logs-4-before-cprofile.png` | Karl Khouri \| Security Audit Logging \| Requirement 4: Profiling \| cProfile hotspots | `jsonable_encoder` takes 14.2 of 20.9 s (5.2 million calls), and `search_logs` is the slowest service function |
| `audit-logs-4-before-line-profile.png` | Karl Khouri \| Security Audit Logging \| Requirement 4: Profiling \| line_profiler of search and user history | The query-and-row line is 98.6% of `search_logs`; in the user history, the query and `row_dict` lines dominate |
| `audit-logs-4-query-plans.png` | Karl Khouri \| Security Audit Logging \| Requirement 4: Profiling \| SQLite query plans before and after | Three searches go from `SCAN` (whole table) to `SEARCH … USING INDEX` on the new indexes; the other three plans are unchanged |
| `audit-logs-4-after-summary.png` | Karl Khouri \| Security Audit Logging \| Requirement 4: Profiling \| measurements after optimisation | The same workload and procedure on the optimised code |
| `audit-logs-4-compare.png` | Karl Khouri \| Security Audit Logging \| Requirement 4: Profiling \| before vs after | List 3.5x, search 3.8x and user history 3.0x faster, total 1.9x. Indexed searches are 6–330x faster in SQL; unchanged plans stay flat. Create is +2% (index upkeep); listing memory falls from 35.0 to 22.5 MiB |
| `audit-logs-4-memory.png` | Karl Khouri \| Security Audit Logging \| Requirement 4: Profiling \| memory_profiler before vs after | Peak and growth of process memory per phase, then line-by-line memory of one full listing. Before: one `row_dict` call per row (20,501). After: `fetch_rows` adds 14.1 MiB and `json_response` 7.7 MiB. Listing growth falls from 35.0 to 22.5 MiB and the peak from 110.8 to 99.7 MiB |
| `audit-logs-4-coverage-final.png` | Karl Khouri \| Security Audit Logging \| Requirement 4: Profiling \| pytest-cov coverage of the final code | Recorded 3 December on the final code (with the cache): 120 tests, 186 statements, 1 missed, 99%. Line 205 re-raises a database integrity error that is not a duplicate event, which no test provokes |

### Security Playbook and Response Automation

| File | Caption | What it shows |
|---|---|---|
| `playbooks-4-before-summary.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 4: Profiling \| baseline measurements | Environment, workload, the median of 3 runs per phase, history-query time, memory and coverage, for the original code |
| `playbooks-4-before-cprofile.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 4: Profiling \| cProfile hotspots | `playbook_detail` runs 2,929 times for 15 listings (the N+1), and `jsonable_encoder` takes 1.58 of 4.53 s |
| `playbooks-4-before-line-profile.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 4: Profiling \| line_profiler of list, detail and history | 98% of the listing is the per-playbook detail call (two queries each); the history query line is 65.9% of `get_history` |
| `playbooks-4-after-summary.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 4: Profiling \| measurements after optimisation | The same workload and procedure on the optimised code |
| `playbooks-4-compare.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 4: Profiling \| before vs after and history query plan | List 6.2x, filtered list 3.3x and history 1.3x faster, total 1.3x; the history query is 3.3x faster in SQL. The plan goes from `SCAN action_history` to `SEARCH … USING INDEX action_history_playbook` |
| `playbooks-4-memory.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 4: Profiling \| memory_profiler before vs after | Line-by-line memory of one full listing (440 playbooks). Before: 441 `playbook_detail` calls on one line, memory flat at 72.2 MiB. After: two queries in one read transaction; encoding the response adds 2.5 MiB. Per-phase memory (in the summaries) stays within 0.5 MiB |
| `playbooks-4-coverage-final.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 4: Profiling \| pytest-cov coverage of the final code | Recorded 3 December on the final code (with overdue alerts): 105 tests, 283 statements, 1 missed, 99%. Line 103 logs an unexpected failure inside the background alert loop |

### Security Reports

| File | Caption | What it shows |
|---|---|---|
| `reports-4-before-summary.png` | Karl Khouri \| Security Reports \| Requirement 4: Profiling \| baseline measurements | Environment, workload (six simulated upstreams with 20 ms latency), the median of 3 runs per phase, function timings, memory and coverage, for the original code |
| `reports-4-before-cprofile.png` | Karl Khouri \| Security Reports \| Requirement 4: Profiling \| cProfile hotspots | `fetch` makes up 2.13 of the 3.72 s, mostly waiting (`time.sleep`, 1.64 s), and `parse_time` runs 370,050 times |
| `reports-4-before-line-profile-fetch.png` | Karl Khouri \| Security Reports \| Requirement 4: Profiling \| line_profiler of fetch | 77.8% of `fetch` is waiting for the upstream reply, and 17.5% is JSON parsing |
| `reports-4-before-line-profile-within-build.png` | Karl Khouri \| Security Reports \| Requirement 4: Profiling \| line_profiler of the period filter and figures | The `parse_time` line is 70.3% of `within`; the activity report sorts all timestamps and all events (lines 103–104) |
| `reports-4-after-summary.png` | Karl Khouri \| Security Reports \| Requirement 4: Profiling \| measurements after optimisation | The same workload and procedure on the optimised code |
| `reports-4-compare.png` | Karl Khouri \| Security Reports \| Requirement 4: Profiling \| before vs after | Summaries 2.6x faster (parallel fetches), total 1.8x. The period filter is 1.4x and activity figures 1.6x faster in isolation; single reports gain only 4% because the upstream wait dominates; the unchanged figures stay flat |
| `reports-4-memory.png` | Karl Khouri \| Security Reports \| Requirement 4: Profiling \| memory_profiler before vs after | Line-by-line memory of one summary request. Before: the six sources fetched one after another. After: the parallel fetch adds about 1 MiB while the six results are held at once. Per-phase growth (in the summaries) is unchanged: 6.4 → 6.2 MiB for summaries |
| `reports-4-coverage-final.png` | Karl Khouri \| Security Reports \| Requirement 4: Profiling \| pytest-cov coverage of the final code | Recorded 3 December on the final code (with the circuit breaker): 112 tests, 212 statements, 8 missed, 96%. Lines 54–58 create the real HTTP client, which the tests replace; lines 176–178 are the breaker's branch for an unexpected exception type |

## Requirement 5: Error handling and status codes (Postman)

Recorded on 1 December 2026 in the Postman desktop app against the three containers from requirement 3 (host ports 8107/8108/8109). The requests are the collection `postman/karl-sprint2.collection.json`, generated by `postman/generate_karl_sprint2.py`; each request checks its status code and that the error body has `status` and `message`.

- **Demo data:** the shared volume held four demo accounts (administrator, analyst, auditor, regular employee) and 20,000 generated audit entries. The tokens are local test tokens kept in a Postman environment that is not committed. The Authorization tab only ever shows the variable name (`{{adminToken}}`, `{{analystToken}}`, …), never a token.
- **Team rule (2 December 2026):** all nine services answer 503 with `Retry-After` when the database cannot be reached, because the same request can succeed once it is back; a fault that retrying cannot fix stays a generic 500. The 500 and 503 screenshots were retaken on 2 December after Karl's three services switched to this rule.
- **503 (controlled fault):** before each 503 request the shared database file was made unreadable (`docker exec -u root audit-logs sh -c 'chmod 000 /data/sprint2.db'`) and restored with `chmod 644` straight after. The response is `{"status":"error","message":"Service temporarily unavailable, please retry later"}` with `Retry-After: 5`, shown in two screenshots per service (body, then headers).
- **500 (controlled fault):** before each 500 request a table the request needs was renamed (`ALTER TABLE <table> RENAME TO <table>_hidden`, run with `docker exec`) and renamed back straight after. The response is the generic `{"status":"error","message":"Internal server error"}`; the detail (`no such table`) appears only in the container log. The Docs tab of these requests gives the exact command.
- **Reports also has an upstream 503:** it answers 503 when a service it reads from is down.

### Security Audit Logging

| File | Caption | What it shows |
|---|---|---|
| `audit-logs-5-400-body.png` | Karl Khouri \| Security Audit Logging \| Requirement 5: Error handling \| 400 invalid request body | A manual entry with the action `Bad Action`; 400 with the field (`body.action`) and the rule it broke |
| `audit-logs-5-400-filter.png` | Karl Khouri \| Security Audit Logging \| Requirement 5: Error handling \| 400 invalid search filter | `GET /logs/search?severity=Loud`; 400 `Invalid severity` |
| `audit-logs-5-401.png` | Karl Khouri \| Security Audit Logging \| Requirement 5: Error handling \| 401 missing token | No Auth on `GET /logs`; 401 `Missing bearer token` |
| `audit-logs-5-403.png` | Karl Khouri \| Security Audit Logging \| Requirement 5: Error handling \| 403 role not allowed | The analyst's token on `GET /logs` (administrators and auditors only); 403 |
| `audit-logs-5-404.png` | Karl Khouri \| Security Audit Logging \| Requirement 5: Error handling \| 404 entry does not exist | `GET /logs/999999`; 404 `Log entry not found` |
| `audit-logs-5-500.png` | Karl Khouri \| Security Audit Logging \| Requirement 5: Error handling \| 500 unexpected server error | `GET /logs/1` while the `audit_logs` table is renamed; generic 500 body with no internal detail, 3/3 checks passed |
| `audit-logs-5-503.png` | Karl Khouri \| Security Audit Logging \| Requirement 5: Error handling \| 503 database unavailable | `GET /logs` while the database file is unreadable; 503 `Service temporarily unavailable, please retry later`, 3/3 checks passed |
| `audit-logs-5-503-headers.png` | Karl Khouri \| Security Audit Logging \| Requirement 5: Error handling \| 503 Retry-After header | The same response's headers: `Retry-After: 5` |

### Security Playbook and Response Automation

| File | Caption | What it shows |
|---|---|---|
| `playbooks-5-400-category.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 5: Error handling \| 400 invalid category | A playbook with the category `Weather`; 400 `Invalid category` |
| `playbooks-5-400-missing-field.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 5: Error handling \| 400 missing required field | A playbook without `description`; 400 naming `body.description` as required |
| `playbooks-5-401.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 5: Error handling \| 401 missing token | No Auth on `GET /playbooks`; 401 |
| `playbooks-5-403.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 5: Error handling \| 403 role not allowed | The analyst's token on `POST /playbooks` (administrators only); 403 |
| `playbooks-5-404.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 5: Error handling \| 404 playbook does not exist | `GET /playbooks/999999`; 404 `Playbook not found` |
| `playbooks-5-500.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 5: Error handling \| 500 unexpected server error | `GET /playbooks` while the `playbooks` table is renamed; generic 500 body, 3/3 checks passed |
| `playbooks-5-503.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 5: Error handling \| 503 database unavailable | `GET /playbooks` while the database file is unreadable; 503 with the retry message, 3/3 checks passed |
| `playbooks-5-503-headers.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 5: Error handling \| 503 Retry-After header | The same response's headers: `Retry-After: 5` |

### Security Reports

| File | Caption | What it shows |
|---|---|---|
| `reports-5-400.png` | Karl Khouri \| Security Reports \| Requirement 5: Error handling \| 400 invalid date filter | `start_date=yesterday`; 400 `start_date must be an ISO-8601 date or datetime` |
| `reports-5-401.png` | Karl Khouri \| Security Reports \| Requirement 5: Error handling \| 401 missing token | No Auth on `GET /reports/summary`; 401 |
| `reports-5-403.png` | Karl Khouri \| Security Reports \| Requirement 5: Error handling \| 403 role not allowed | The analyst's token on `GET /reports/summary` (administrators and auditors only); 403 |
| `reports-5-404.png` | Karl Khouri \| Security Reports \| Requirement 5: Error handling \| 404 unknown report | `GET /reports/weather`; 404 in the same JSON error format |
| `reports-5-500.png` | Karl Khouri \| Security Reports \| Requirement 5: Error handling \| 500 unexpected server error | `GET /reports/activity` while the `outbox` table is renamed, so the report's audit event cannot be recorded; generic 500 body, 3/3 checks passed |
| `reports-5-503-database.png` | Karl Khouri \| Security Reports \| Requirement 5: Error handling \| 503 database unavailable | `GET /reports/summary` while the database file is unreadable; 503 with the retry message, 3/3 checks passed |
| `reports-5-503-database-headers.png` | Karl Khouri \| Security Reports \| Requirement 5: Error handling \| 503 Retry-After header | The same response's headers: `Retry-After: 5` |
| `reports-5-503-upstream.png` | Karl Khouri \| Security Reports \| Requirement 5: Error handling \| 503 dependent service unavailable | `GET /reports/threats` while Christophe El Chabab's Threats container is not part of this deployment; 503 `threats service is unavailable (ConnectError)` |

## Enhancement: Circuit breaker on Security Reports

The audit-logs container was stopped with `docker compose stop audit-logs` and started again later with `docker compose start audit-logs`. Settings: 3 failures open the circuit, and it stays open for 30 seconds.

| File | Caption | What it shows |
|---|---|---|
| `reports-6-breaker-1-upstream-down.png` | Karl Khouri \| Security Reports \| Enhancement: Circuit breaker \| upstream down | The third activity report while Audit Logging is stopped: 503 after about 4 s spent trying to connect |
| `reports-6-breaker-2-circuit-open.png` | Karl Khouri \| Security Reports \| Enhancement: Circuit breaker \| circuit open, fast refusal | The next request is refused at once (7 ms) with `circuit open, retry in 14.2 s`, without calling the stopped service |
| `reports-6-breaker-3-states-open.png` | Karl Khouri \| Security Reports \| Enhancement: Circuit breaker \| circuit states while open | `GET /reports/circuits` as the auditor: `activity` is `open` with 4 consecutive failures and a retry time (a failed trial request reopened it). `threats` is also open, from the 503 checks above |
| `reports-6-breaker-4-recovered.png` | Karl Khouri \| Security Reports \| Enhancement: Circuit breaker \| recovery | Audit Logging is running again and the reset time has passed: the trial request succeeds and the activity report returns 200 with 20,006 events |
| `reports-6-breaker-5-states-closed.png` | Karl Khouri \| Security Reports \| Enhancement: Circuit breaker \| circuit closed again | `activity` is back to `closed` with 0 failures and no last error |
| `reports-6-breaker-6-log.png` | Karl Khouri \| Security Reports \| Enhancement: Circuit breaker \| state changes in the container log | closed → open after 3 failures, open → half_open → open when the trial failed, then open → half_open → closed when it succeeded |
| `reports-6-breaker-7-summary-fallback.png` | Karl Khouri \| Security Reports \| Enhancement: Circuit breaker \| summary fallback while five sources are down | Recorded 3 December with only Karl's three containers running. Four `GET /reports/summary` calls as the auditor all return 200: the first three take about 4 s (4094, 3905, 3916 ms) while each failing source is tried, the fourth takes 230 ms because the five circuits are open. `complete` is False, the activity section is filled from Audit Logging, and users, assets, threats, vulnerabilities and incidents are listed as unavailable with 503 `circuit open, retry in 30.0 s`. `GET /reports/circuits` shows those five open with 3 failures and activity closed |

## Enhancement: Caching on Security Audit Logging

The cache was empty at the start because the audit-logs container had just restarted. The `X-Cache` response header shows whether an answer came from the cache.

| File | Caption | What it shows |
|---|---|---|
| `audit-logs-6-cache-1-miss.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| first search, cache miss | `GET /logs/search?action=login_failed` as the administrator: `X-Cache: MISS`, 33 ms |
| `audit-logs-6-cache-2-hit.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| same search, cache hit | The same request again: `X-Cache: HIT`, 12 ms, same Content-Length |
| `audit-logs-6-cache-3-auditor-hit.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| another allowed role, cache hit | The auditor's token on the same search: `HIT`. The cache stores the result of the query; access is still checked on every request |
| `audit-logs-6-cache-4-listing-miss.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| full listing, cache miss | `GET /logs` (6.93 MB, about 20,000 entries): `MISS`, 183 ms |
| `audit-logs-6-cache-5-listing-hit.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| full listing, cache hit | The same listing: `HIT`, 22 ms |
| `audit-logs-6-cache-6-new-entry.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| new entry | A manual `login_failed` entry is added (201) |
| `audit-logs-6-cache-7-invalidated.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| invalidation after a change | The first search again: `MISS`, and Content-Length grows from 722,239 to 722,629 bytes because the new entry is included. No stale answer is served |
| `audit-logs-6-cache-8-analyst-403.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| access rules unchanged | The analyst still gets 403 on `GET /logs` although the listing is cached |
| `audit-logs-6-cache-9-counters.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| cache counters | `GET /logs/cache` as the auditor: hits, misses, hit ratio, invalidations, entries, bytes and the limits (256 entries, 64 MB) |
| `audit-logs-6-cache-benchmark.png` | Karl Khouri \| Security Audit Logging \| Enhancement: Caching \| benchmark with and without the cache | `karl/services/profiling/cache_benchmark.py`: full listing 131 ms → 6.0 ms (21.8x); mixed read/write sequence 10.9 s → 3.8 s (2.9x) |

## Enhancement: Incomplete workflow alerts on Security Playbooks

Two steps here are not ordinary API calls, and are stated plainly:
- **Simulated wait:** an action has to be `Pending` for more than 1440 minutes (one day) before it is overdue. Instead of waiting a day, the new action's `created_at` was set 25 hours earlier in the demo database (a short script run inside the playbooks container).
- **Notifications service:** to show the delivered notification, Joey Saade's Notifications service ran for this demo as a temporary container (`joey.notifications`, his code unchanged and mounted read-only, on `security-net`, host port 8103). It was stopped afterwards; it is not part of Karl's deployment.

| File | Caption | What it shows |
|---|---|---|
| `playbooks-6-alerts-1-created.png` | Karl Khouri \| Security Playbook and Response Automation \| Enhancement: Incomplete workflow alerts \| playbook with a step for the analyst | `POST /playbooks`; 201 with action 1, assigned to the analyst (user 2), status `Pending` |
| `playbooks-6-alerts-2-scan-alerted.png` | Karl Khouri \| Security Playbook and Response Automation \| Enhancement: Incomplete workflow alerts \| overdue check sends an alert | `POST /actions/alerts/scan` (administrator): 1 pending, 1 overdue, 1 alerted; the recipient is the assignee, pending for `1d 1h 0m`, event id `playbook-action-1-overdue-2` |
| `playbooks-6-alerts-3-scan-no-duplicate.png` | Karl Khouri \| Security Playbook and Response Automation \| Enhancement: Incomplete workflow alerts \| repeated check, no duplicate | The same check again: `alerted` is empty and `already_alerted` is 1 |
| `playbooks-6-alerts-4-list.png` | Karl Khouri \| Security Playbook and Response Automation \| Enhancement: Incomplete workflow alerts \| alerts sent | `GET /actions/alerts` as the auditor: one alert row with the recipient, pending-since time, threshold, event id and the action's current status |
| `playbooks-6-alerts-5-notification.png` | Karl Khouri \| Security Playbook and Response Automation \| Enhancement: Incomplete workflow alerts \| notification received | The analyst's notifications: a Critical `Security Alert`, "Response action overdue", delivered through the outbox with the same event id |

## Text output

| File | Content |
|---|---|
| `<service>-1-make-help.txt` | `make help` |
| `<service>-1-make-package.txt` | Full `make package` output from a clean start |
| `<service>-2-make-test.txt` | Full `make test` output, one line per test |
