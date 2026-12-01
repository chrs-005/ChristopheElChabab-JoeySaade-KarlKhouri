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

## Requirement 5: HTTP status codes (in progress)

`joey-postman-newman-2026-12-01.txt` is the Newman run of Joey's collection against nine real services after the shared-handler change: 27 requests, 29 assertions, 0 failures, no server tracebacks. Postman GUI screenshots for each status code are still to be captured.
