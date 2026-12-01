# Joey Saade: Sprint II service tooling

Build, test and deployment files for Joey Saade's three services. The service code stays in the existing `joey/` package; nothing here is a copy of it.

| Folder | Service | App | Host / container port | Status |
|---|---|---|---|---|
| `users/` | Users and Identity Management | `joey.users:app` | 8101 / 8001 | Requirements 1–3 in place |
| `assets/` | Asset Management | `joey.assets:app` | 8102 / 8002 | Requirements 1–3 in place |
| `notifications/` | Notification and Alert Management | `joey.notifications:app` | 8103 / 8003 | Requirements 1–3 in place |

Each service folder holds `build.py` (PyBuilder configuration), `Makefile`, `requirements.txt` (runtime and wheel `install_requires`), `requirements-dev.txt` (test/packaging tools), `tests/`, and a `Dockerfile` with its `Dockerfile.dockerignore` build-context allowlist.

`deploy/` holds the scripts used to record the requirement 3 evidence against the running deployment: `demo.ps1` (loads `.env` without printing values and echoes each command), `flow.py` (the signed-in flow across containers) and `api.py` (one request as the bootstrap administrator).

Shared helpers:

- `buildsupport.py`: staging, pytest-in-build and installed-wheel check functions called by every `build.py`.
- `joey_testkit.py`: test support, including a disposable database, test-only secrets and one user per role. It is deliberately not named `testkit` so it cannot shadow Karl Khouri's `karl/services/testkit.py` when the suites run in one pytest process.

## Setup

Python 3.12. From the repository root (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
cd joey\services\users
make install
```

## Requirement 1: PyBuilder and Makefile

`pyb publish` (`make package`) runs:

1. **prepare**: creates `target/venv/build` (runtime + test requirements) and `target/venv/test` (runtime only).
2. **stage**: copies only the modules the service imports into `target/staging`. All three get `joey/__init__.py`, `common.py` and `schema.sql`. Users adds `users.py`, `outbox.py` and `bootstrap_admin.py`; Assets adds `assets.py`; Notifications adds `notifications.py`.
3. **run_unit_tests**: runs the service's pytest suite in the build venv. A failure stops the build. It writes `target/reports/pytest-junit.xml` and `pytest-output.txt`.
4. **package**: writes `target/dist/<name>-2.0.0/` with a generated `setup.py` and `MANIFEST.in`.
5. **publish**: builds the sdist and wheel and runs `twine check`. Nothing is uploaded.
6. **wheel check**: installs the wheel into the clean `test` venv, imports the service from the installed copy, creates the schema in a scratch database and lists the API routes.

| Target | Command | Purpose |
|---|---|---|
| `make help` | — | List the targets |
| `make install` | `pip install -r requirements.txt -r requirements-dev.txt pybuilder==0.13.25` | Prepare the active environment |
| `make build` | `pyb package` | Steps 1–4 |
| `make test` | `pytest tests -v` | Run the suite directly |
| `make package` | `pyb publish` | Steps 1–6 |
| `make run` | `uvicorn <app> --app-dir ../../.. --port <port>` | Serve the service locally (needs `DATABASE_PATH`, `AUTH_SECRET`, `SERVICE_AUTH_SECRET`) |
| `make clean` | `pyb clean` + remove caches | Delete `target/` and caches |

## Requirement 2: Pytest

Each test uses its own SQLite file under pytest's `tmp_path` and test-only secrets. Outbox delivery is disabled. The Sprint I database, the Sprint II demonstration database and `.env` values are never touched.

**Users (`users/tests/test_users.py`)** has 109 tests.

Unit tests:
- password-policy boundaries (11/12 and 128/129 characters, letters-only, digits-only);
- email format;
- salted PBKDF2 hashing and malformed stored hashes;
- the 32-character secret rules, checked with `pytest.raises(RuntimeError)`;
- token round trip, tampered, expired and foreign-secret tokens, checked with `pytest.raises(HTTPException)` 401;
- `require_role` 403;
- Pydantic model boundaries and forbidden extra fields (`pytest.raises(ValidationError)`);
- a startup that refuses a short `AUTH_SECRET`.

API tests:
- registration: success, no hash exposed, welcome/audit outbox rows, email normalization, case-insensitive duplicates (409), privileged-role rejection (403), invalid or missing fields and malformed JSON (422), user IDs never reused after deletion;
- login: by username, email or different case; wrong password and unknown user (401, audited as Warning); Inactive or Suspended accounts (403);
- bearer checks: missing, malformed, expired or deactivated tokens (401);
- list/get role matrices (200/403/404) and the audit row for forbidden access;
- profile updates: own, administrator, cross-user 403, empty/null/privileged fields 422, duplicate email 409, missing user 404;
- administrator role/status changes, including suspension revoking access;
- deletion: administrator only, own account 409, missing user 404, asset owner 409.

- the shared error handler: opt-in 400 vs default 422, a generic 500 with no exception text (including a simulated database failure), and JSON 404/405.

Invalid input now returns **400** (requirement 5).

**Assets (`assets/tests/test_assets.py`)** has 93 tests.

Unit tests:
- IPv4/IPv6 acceptance and invalid addresses;
- type, criticality and status lists, including case-sensitivity;
- a missing owner (`pytest.raises(HTTPException)` 400);
- model length limits and forbidden extra fields.

API tests:
- creation with history and audit rows;
- the role matrices for create, list, get, search, update, delete and history;
- invalid values and missing fields (400), missing token (401), missing asset (404), non-numeric id (400);
- nine search filter combinations, including partial case-insensitive names, AND-combined filters, and SQL text treated as data;
- update before/after history and clearing the optional OS;
- delete history kept after deletion (FK set to NULL);
- a referenced asset returning 409 with the delete-history row rolled back;
- the database CHECK constraint.

**Notifications (`notifications/tests/test_notifications.py`)** has 71 tests.

Unit tests:
- service-key versus bearer caller resolution;
- the ownership rule for every role;
- model length boundaries.

API tests:
- service delivery creates an Unread notification;
- `event_id` deduplication on retry, including the `playbook-action-{id}-overdue-{user}` format from Karl's Playbooks;
- the event_id requirement for services, and administrator creation;
- 401 for missing or forged credentials;
- invalid type/severity and an unknown recipient (400);
- per-user listing (newest first, empty list, cross-user 403, unknown user 404);
- the search filters and analyst self-scoping;
- the detail role matrix;
- idempotent mark-as-read with auditor/cross-user 403;
- administrator-only deletion;
- ON DELETE RESTRICT on recipients.

**Defect-detection check.** Six rules were broken one at a time, and each service's suite failed every time:
- a password minimum of 11;
- an administrator deleting their own account;
- analysts listing all assets;
- deletions missing from history;
- deduplication removed;
- auditors marking notifications read.

The source was restored after each one. See `docs/evidence/sprint2/joey/joey-2-defect-detection.txt`.

## Requirement 3: Docker and nine-service Compose

Each image is built from the repository root on `python:3.12-slim`:

- runtime requirements are installed before the code is copied, so a code change does not reinstall them;
- only the `joey/` modules the service imports are copied; `Dockerfile.dockerignore` is an allowlist, so the build context is 7–12 kB;
- the service runs as the unprivileged user `app` (uid 10001) on `0.0.0.0` and its container port (8001/8002/8003);
- `/data` is a volume holding the shared `sprint2.db`;
- a `HEALTHCHECK` requests `/openapi.json` every 15 s;
- no secret is in the image. `AUTH_SECRET`, `SERVICE_AUTH_SECRET` and `AUDIT_SERVICE_AUTH_SECRET` are injected by Compose from the git-ignored `.env`.

The root `compose.yaml` is the nine-service team deployment. It pulls in Karl Khouri's `karl/services/compose.yaml` and Christophe El Chabab's `christophe/services/compose.yaml` with `include:`, so their services and variables are not copied, and adds `users`, `assets` and `notifications`:

| Service | Image | Host → container | Talks to |
|---|---|---|---|
| `users` | `joey-saade/users:2.0.0` | 8101 → 8001 | `http://notifications:8003` (welcome notifications), `http://audit-logs:8007` (audit events) |
| `assets` | `joey-saade/assets:2.0.0` | 8102 → 8002 | audit events go through the shared outbox |
| `notifications` | `joey-saade/notifications:2.0.0` | 8103 → 8003 | receives service-key deliveries from Users and Karl's Playbooks |

All containers share the `security-net` network and the `sprint2-data` volume (`DATABASE_PATH=/data/sprint2.db`). Users waits for Notifications and Audit Logging to be healthy; Assets and Notifications wait for Audit Logging. Christophe's `threats`, `vulnerabilities` and `incidents` (host 8104–8106) and Karl's `audit-logs`, `playbooks` and `reports` (host 8107–8109) use the same network and volume.

From the repository root:

```powershell
copy .env.example .env        # set the three secrets and the BOOTSTRAP_ADMIN_* values
docker compose up -d --build --wait
docker compose run --rm -e BOOTSTRAP_ADMIN_NAME -e BOOTSTRAP_ADMIN_USERNAME -e BOOTSTRAP_ADMIN_EMAIL -e BOOTSTRAP_ADMIN_PASSWORD -e BOOTSTRAP_ADMIN_DEPARTMENT users python -m joey.bootstrap_admin
docker compose ps
docker compose down           # keeps the sprint2-data volume; add --volumes for a fresh database
```

The `-e NAME` form passes each value from the shell environment by name, so it never appears on the command line.

## Requirement 6: Rate Limiting and Throttling (Users)

`joey/ratelimit.py` (packaged and copied into the Users image) limits logins per address and username (`RATE_LIMIT_LOGIN`, default 5/300), registrations per address (`RATE_LIMIT_REGISTER`, 3/60) and every other API request per address (`RATE_LIMIT_API`, 120/60). The counters are in the shared database table `rate_limits`. Refusals are `429` with `Retry-After`, and answers carry `X-RateLimit-*` headers. The Compose file sets the three variables explicitly. The repository-level integration suites in `tests/` raise the limits through `tests/conftest.py` because they register many accounts from one test client; the Users suite tests the real defaults. Details and evidence: [evidence README](../../docs/evidence/sprint2/joey/README.md#rate-limiting-and-throttling-users-and-identity-management).

## Requirement 6: Health and Readiness Checks (Assets)

`joey/health.py` (packaged and copied into the Assets image) adds `GET /health` (liveness, no database) and `GET /ready` (configuration, database, schema, disk and outbox checks; 503 with Retry-After when one fails). The Assets image's `HEALTHCHECK` now calls `/ready`. Thresholds: `READY_MIN_FREE_MB` (default 50) and `READY_MAX_OUTBOX` (default 1000). Details and evidence: [evidence README](../../docs/evidence/sprint2/joey/README.md#health-and-readiness-checks-asset-management).

## Requirement 4: Profiling

`profiling/` holds the harness: `workloads.py` (one seeded, repeatable workload per service) and `run_profile.py` (timing, SQL plans, cProfile, line_profiler, memory_profiler and coverage, each in its own run; `--commit` profiles an older commit from a `git archive` export; `--compare` writes the before/after table). Results and the three optimisations are in [docs/evidence/sprint2/joey/profiling/](../../docs/evidence/sprint2/joey/profiling/README.md).

## Requirement 6: Third-Party Notification Provider (Notifications)

`joey/providers.py` (packaged and copied into the Notifications image) e-mails each notification through an external provider, with retries, idempotency keys and an audit event when a delivery finally fails. `joey/mock_provider.py` is the provider used here; `mock-provider/` holds its Dockerfile, and Compose runs it as `mock-provider` (8110:8010). Notifications reads `NOTIFICATION_PROVIDER`, `NOTIFICATION_PROVIDER_URL`, `NOTIFICATION_PROVIDER_API_KEY` (from `.env`), `NOTIFICATION_PROVIDER_TIMEOUT`, `..._MAX_ATTEMPTS`, `..._BACKOFF_SECONDS` and `..._INTERVAL_SECONDS`. Details and evidence: [evidence README](../../docs/evidence/sprint2/joey/README.md#third-party-notification-provider-mock-notification-and-alert-management).
