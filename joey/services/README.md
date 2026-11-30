# Joey Saade: Sprint II service tooling

Build, test and deployment files for Joey Saade's three services. The service code stays in the existing `joey/` package; nothing here is a copy of it.

| Folder | Service | App | Local port | Status |
|---|---|---|---|---|
| `users/` | Users and Identity Management | `joey.users:app` | 8101 | Requirements 1–2 in place |
| `assets/` | Asset Management | `joey.assets:app` | 8102 | Not started |
| `notifications/` | Notification and Alert Management | `joey.notifications:app` | 8103 | Not started |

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
2. **stage**: copies only the modules the service imports into `target/staging`. For Users these are `joey/__init__.py`, `common.py`, `outbox.py`, `users.py`, `bootstrap_admin.py` and `schema.sql`.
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

**Users (`users/tests/test_users.py`)** has 104 tests.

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

Validation failures currently return **422**. Requirement 5 changes these to **400**, and the affected assertions will be updated in that change.
