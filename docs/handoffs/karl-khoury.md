# Karl Khoury handoff

Assigned services: Threat Intelligence, Vulnerability Management, Incident Management. Joey confirmed the full name on 2026-10-17. No Karl implementation, tests or evidence found. Next unblocked: propose S-04 database topology and relationships, organize S-05 Postman structure, and draft threat schema/validation. Integrate incident and vulnerability work after Joey's auth/asset contracts are usable. Update this handoff after Karl's own sessions.

## 2026-10-18 — Karl Khouri: audit logging, playbooks and reports

Changed: following the team's proposed ownership plan, Karl implemented the three services that plan lists for Joey (Security Audit Logging, Security Playbook and Response Automation, Security Reports) under `/api/Karl-Khouri`. Files: `karl/audit_logs.py`, `karl/playbooks.py`, `karl/reports.py`, `karl/common.py`, `karl/schema.sql`, `tests/test_karl.py`, `tests/live_smoke_karl.py`, `postman/generate_karl.py` and generated collection/environment, [API reference](../karl-api.md). Shared code touched: `joey/outbox.py` now delivers audit events to `/api/Karl-Khouri/logs`; `joey/common.py` `api_error_handler` accepts an optional direct denial writer so the audit service never audits itself over HTTP.

Endpoints: all 18 brief routes (`/logs`, `/playbooks`, `/actions/{id}/status`, `/reports/*`) plus `GET /playbooks/{id}/history`. Tables: `audit_logs` (immutable via trigger, durable actor attribution), `playbooks`, `response_actions`, `action_history`.

Checks: `python -m pytest tests -q` → 12 passed (7 Karl, 5 existing). `python tests/live_smoke_karl.py` passed with six real processes: outbox audit delivery, failed-login attribution, playbook ordering/transitions, asset and activity report reconciliation, and explicit 503 for incident data. [pytest output](../evidence/karl-pytest-2026-10-18.txt), [live output](../evidence/karl-live-http-2026-10-18.txt). Existing `tests/live_smoke.py` still passes. Postman collection generated but not yet run in Postman; no screenshots captured.

Fixed during the live check: concurrent outbox retries of the same event raced on the unique `event_id` and returned 500; `POST /logs` now returns the first stored copy.

Remaining: Postman run and screenshots (L/P/R-EVID-01); incident, threat and vulnerability report reconciliation once those services exist. Blockers: team confirmation of the new ownership split, and which name spelling to use (`Khouri` in routes per Karl; earlier docs say `Khoury`). Teammates can integrate now: send audit events with `X-Service-Key: AUDIT_SERVICE_AUTH_SECRET` to `POST /api/Karl-Khouri/logs`, or queue them in `outbox`; expose list APIs with `created_at`, `status`, `severity` (and `type`, `assigned_to`, `cvss_score` where relevant) for reports.

## 2026-10-18 — Karl Khouri: Postman collection fixes after team readiness check

Changed: confirmed and fixed the three findings in Christophe's readiness check ([details](../testing.md#karl-khouri-collection-follow-up-2026-10-18)). Files: `postman/generate_karl.py`, `postman/karl.collection.json`, `postman/karl.environment.template.json`; new runner `tests/postman_karl.py`; `tests/live_smoke_karl.py` now uses Christophe's `/api/Christophe-ElChabab` prefix. No service code changed.

Checks: Newman against nine real services → 37 requests, 51 assertions, 0 failures ([output](../evidence/karl-postman-newman-2026-10-18.txt)); `python -m pytest tests -q` → 60 passed; `python tests/live_smoke_karl.py` and `python tests/live_smoke_christophe.py` passed.

Remaining: L/P/R-EVID-01 screenshots and database records. Joey's collection findings are his to fix and were not changed here.

## 2026-10-20 — Karl Khouri: report sections, screenshots and ID-reuse fix

Changed: added Karl's LaTeX sections (`report/karl-implementation.tex`, `karl-api.tex`, `karl-database.tex`, `karl-evidence.tex`) and wired them into `report/main.tex`. The Postman collection gained an auditor in Setup and nine screenshot-oriented requests: repeated event, auditor/analyst log access, unknown log ID, deletion record and its permanence, and analyst report access. Captured 43 screenshots on a nine-service demo database: 37 Postman requests and 6 database views. They are stored outside Git in `Karl-Khouri-Screenshots/`, next to the repository, as Christophe does.

Bug found while capturing: deleting a playbook let SQLite reuse its step IDs. The next playbook's step notification event ID (`playbook-action-{id}-assigned`) collided with the retained outbox row, and creation returned 500. Execution history and audit deletion records would also have pointed at reused IDs. Fix: `AUTOINCREMENT` on `audit_logs`, `playbooks` and `response_actions`, and a startup migration in `karl/common.py` that rebuilds older tables without losing rows and seeds `sqlite_sequence` past every referenced ID. Two regression tests cover it; both fail on the old code.

Checks: `python -m pytest tests -q` → 71 passed; Newman against nine services → 46 requests, 62 assertions, 0 failures ([output](../evidence/karl-postman-newman-2026-10-20.txt)); `live_smoke_karl.py` and `live_smoke_christophe.py` passed; the report compiles with all 43 images.

Remaining: a final team review of the compiled PDF.

## 2026-10-20 — Karl Khouri: permissions aligned with the handout

Changed: analysts may now retrieve and search audit logs (`GET /logs`, `GET /logs/{id}`, `GET /logs/search`, `GET /logs/user/{user_id}`), as the handout allows; deletion and manual entries stay administrator-only. `POST /playbooks` is now administrator-only, as the handout lists creation for administrators only; analysts still add response actions and move their assigned steps. Files: `karl/audit_logs.py`, `karl/playbooks.py`, tests, live smoke, Postman generator/collection, `docs/karl-api.md`, `docs/permissions.md`, report sections.

Checks: `python -m pytest tests -q` → 71 passed (analyst read/search 200, analyst delete 403, analyst/auditor playbook creation 403); Newman against nine services → 48 requests, 65 assertions, 0 failures ([output](../evidence/karl-postman-newman-2026-10-20.txt)); `live_smoke_karl.py` and `live_smoke_christophe.py` passed. Screenshots: replaced the now-incorrect "Reject Analyst Log List 403" with "Search Logs as Analyst 200", and added "Reject Analyst Log Deletion 403" and "Reject Analyst Playbook Creation 403" (45 total).

## 2026-10-20 — Karl Khouri: log read permissions narrowed per route

The earlier fix added analysts to the shared reader list, which also opened `GET /logs` (full listing) and other users' `GET /logs/user/{user_id}` histories. Now analysts get only `GET /logs/{id}` and `GET /logs/search`; `GET /logs` and other users' histories stay Administrator/Auditor-only. Administrator-only playbook creation is unchanged. The pre-existing rule that any user can read their own history was not changed.

Checks: `python -m pytest tests -q` → 71 passed (analyst detail/search 200; analyst full list and another user's history 403; own history 200); Newman → 50 requests, 67 assertions, 0 failures ([output](../evidence/karl-postman-newman-2026-10-20.txt)); both live checks passed. No screenshot changed: "Search Logs as Analyst 200" and "Reject Analyst Log Deletion 403" remain accurate.

## 2026-10-20 — Karl Khouri: services checked against the handout (Services 5, 6, 9)

Read the supplied handout (`Final Project Fall 2026-2027-Sprint 1.docx`) and aligned Karl's three services with it:

- Audit logs: removed the own-history exception in `logs_for_user()`; `GET /logs/user/{user_id}` is Administrator/Auditor-only, matching the handout. Analysts keep `GET /logs/{id}` and `GET /logs/search`; employees have no audit-log access. A user with no logs now returns `[]` (handout: "demonstrate the response when the user has no available logs").
- Playbooks: `POST /playbooks/{id}/actions` requires only description and step number (title and assignee optional; schema migrated to a nullable `assigned_to`). `PUT /actions/{id}/status` accepts the handout's possible updates (status, assigned user, completion date) from any Security Analyst or Administrator; an unassigned step cannot change status. Creation and deletion stay administrator-only.
- Reports: the summary includes the Users and Identity service (total users by role, status, department), a handout data source; the activity report lists recent security activities.

Checks (actual): `python -m pytest tests -q` → 71 passed; `python tests/live_smoke_karl.py` passed; `python tests/live_smoke_christophe.py` passed; `python tests/postman_karl.py` → 57 requests, 77 assertions, 0 failures ([output](../evidence/karl-postman-newman-2026-10-20.txt)). `tests/live_smoke_christophe.py` received one added line setting `USER_REPORT_SOURCE` so its complete-summary check reaches the users service; no Christophe service code changed.

Screenshots: added analyst-own-history 403 and employee-own-history 403 (with the resolved own IDs), logs for a user with no activity (200, `[]`), assign response action (200), analyst playbook deletion 403; retook add action, complete with completion date, execution history, summary and activity reports, and three database views (two stored playbooks). Total: 50.

## 2026-12-02 — Karl Khouri: Sprint II (requirements 1–5, enhancements, report)

Changed, on `sprint2`, for Security Audit Logging, Security Playbook and Response Automation and Security Reports:

- Requirements 1–2 (`b0af909`, `f2e1eb3`): a PyBuilder `build.py`, `Makefile` and pytest suite per service under `karl/services/<service>/`, with the shared `buildsupport.py` and `testkit.py`. `make package` stages only the imported modules, runs the suite inside the build, builds the sdist and wheel and checks the installed wheel.
- Requirement 3 (`868d9a6`): a Dockerfile per service (allowlist `.dockerignore`, non-root `app` user, `/data` volume, health check) and `karl/services/compose.yaml`: host ports 8107/8108/8109 → container ports 8007/8008/8009, on `security-net` with the `sprint2-data` volume. Joey Saade's root `compose.yaml` includes it unchanged.
- Requirement 4 (`8fe77af`): profiling harness in `karl/services/profiling/`, three optimisations per service (direct JSON, indexes, row reading; the playbook listing N+1; parallel report fetches). Totals 1.9x, 1.3x and 1.8x faster. Write-up: [profiling README](../evidence/sprint2/karl/profiling/README.md).
- Requirement 5 (`0e36e7d`, `1064185`, `f63d396`): `validation_status=400` and `database_unavailable_status=503` on all three services, following the team rule agreed on 2 December: an unreachable database gives 503 with `Retry-After: 5`; any other unexpected fault gives a generic 500. Reports sends `X-Service-Key` with its calls to the Users and Assets lists only, so Joey Saade's per-address API throttle does not count them; the user's token is still sent.
- Enhancements: circuit breaker on Reports (`434ca0b`), read cache on Audit Logging (`9b21381`), overdue workflow alerts on Playbooks (`ad451fa`).
- Evidence (`bb673ae`, `f63d396`): 92 captioned screenshots in [`docs/evidence/sprint2/karl/`](../evidence/sprint2/karl/README.md); Postman collection `postman/karl-sprint2.collection.json`, generated by `postman/generate_karl_sprint2.py` (33 requests). `origin/sprint2` was merged in (`280c6f4`), not rebased.
- Report: `report/sprint2/karl-khouri-sprint2.docx` (57 pages, 92 figures), built on the template of Joey Saade's Sprint II report.

No other owner's service code was changed.

Checks (2 December): Karl's suites 120 + 105 + 112 = 337 passed; the repository suite 847 passed. The 500 and 503 Postman requests were rerun against the running containers. Afterwards the database file was back to mode 644 and every renamed table was restored. The report was opened in Word: the table of contents was built, the PDF export was checked page by page and every screenshot is placed once.

Remaining: the final nine-service check (root `compose.yaml` and all Postman collections) once the team agrees on a time. The requirement 3 screenshots show Karl's three containers alone; signed-in requests appear in the Postman screenshots.

## 2026-12-03 — Karl Khouri: Sprint II report check against the handout

Checked Karl's services, evidence and report against the Sprint II handout and fixed the gaps:

- Report `report/sprint2/karl-khouri-sprint2.docx` rebuilt in the handout's order: title page (project, Sprint II, course/term, all three names), automatic contents, Sprint II overview, requirements 1–5, Professional Enhancements 1–3 (owner, target service, design, implementation, demonstration, results), Limitations and Lessons Learned, References. 71 pages, 99 figures, 4 configuration listings (`build.py`, Dockerfile, `.dockerignore`, `compose.yaml`).
- Requirements 1–2 evidence retaken with the final code (120, 105 and 112 tests); `make help` retaken, since the 30 November screenshots did not show the `profile` and `compare` targets; full text outputs regenerated.
- Requirement 4: line-by-line memory (before vs after) and pytest-cov of the final code added per service (99%, 99%, 96%; `profiling/coverage-final-20261203.txt`), with a per-tool table (CPU, line, memory, coverage) for each service.
- Circuit breaker: new `reports-6-breaker-7-summary-fallback.png` showing the summary's fallback while five upstreams are down (200, `complete=False`, 4.1 s → 230 ms once the circuits open).

Still for the team (see `docs/submission-checklist.md`): assemble the combined report, the GitHub-history screenshots for Sprint I and Sprint II, the Word copy of the Sprint I report and TA access.
