# Joey Saade: Sprint II service tooling

Build, test and deployment files for Joey Saade's three services. The service code stays in the existing `joey/` package; nothing here is a copy of it.

| Folder | Service | App | Local port | Status |
|---|---|---|---|---|
| `users/` | Users and Identity Management | `joey.users:app` | 8101 | Requirements 1–2 in place |
| `assets/` | Asset Management | `joey.assets:app` | 8102 | Requirements 1–2 in place |
| `notifications/` | Notification and Alert Management | `joey.notifications:app` | 8103 | Requirements 1–2 in place |

Each service folder holds `build.py` (PyBuilder configuration), `Makefile`, `requirements.txt` (runtime and wheel `install_requires`), `requirements-dev.txt` (test/packaging tools) and `tests/`.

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
