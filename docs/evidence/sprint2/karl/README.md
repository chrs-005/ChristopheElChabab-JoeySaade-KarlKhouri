# Karl Khouri: Sprint II evidence

Screenshots and recorded terminal output for Karl Khouri's three services. Each caption follows the report format `<student full name> | <service> | <requirement> | <operation demonstrated>` and can be pasted under the matching image in the Word report.

## How the evidence was recorded

Recorded on 30 November 2026 on Windows 11 with Python 3.12.10, PyBuilder 0.13.25 and GNU Make 4.4.1, from the `sprint2` branch.

- **Terminal:** each command ran in a new Windows Terminal window. The service folder was the working directory and the Python 3.12 virtual environment was active.
- **Clean start:** before each `make package`, `make clean` deleted `target/`. Each build therefore created its virtual environments from scratch, which explains the longer `prepare` times.
- **Two-part screenshots:** long outputs are captured twice, once scrolled to the top (`-start`) and once at the end (`-end`).
- **Text copies:** the `.txt` files hold the full text output of the same commands from an earlier run.

## Requirement 1: PyBuilder and Makefile

### Security Audit Logging

| File | Caption | What it shows |
|---|---|---|
| `audit-logs-1-make-help.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| make help | The Makefile targets and what each one does |
| `audit-logs-1-make-package-start.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| make package (build start) | `pyb publish` creating the build and test venvs, staging only the modules this service imports, then running the suite inside the build (95 passed) |
| `audit-logs-1-make-package-end.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| make package (build result) | Distribution, wheel and Twine check, then the wheel installed in the clean test venv and started from there: schema created, 6 API routes, BUILD SUCCESSFUL |
| `audit-logs-1-generated-packages.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | The generated `.tar.gz` and `.whl`, the files packed in the wheel, and the JUnit summary (95 tests, 0 failures) |
| `audit-logs-1-generated-setup-py.png` | Karl Khouri \| Security Audit Logging \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The `setup()` call PyBuilder generated from `build.py` and `requirements.txt` (blank lines omitted) |

### Security Playbook and Response Automation

| File | Caption | What it shows |
|---|---|---|
| `playbooks-1-make-help.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| make help | The Makefile targets and what each one does |
| `playbooks-1-make-package-start.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| make package (build start) | Venv creation, module staging (including the shared outbox helper) and the suite run inside the build (79 passed) |
| `playbooks-1-make-package-end.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| make package (build result) | Distribution, wheel, Twine check and the installed-wheel check (7 API routes), BUILD SUCCESSFUL |
| `playbooks-1-generated-packages.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | Generated archives, wheel contents and JUnit summary (79 tests, 0 failures) |
| `playbooks-1-generated-setup-py.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The generated `setup()` call, including `httpx` as a runtime dependency |

### Security Reports

| File | Caption | What it shows |
|---|---|---|
| `reports-1-make-help.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| make help | The Makefile targets and what each one does |
| `reports-1-make-package-start.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| make package (build start) | Venv creation, module staging and the suite run inside the build (73 passed) |
| `reports-1-make-package-end.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| make package (build result) | Distribution, wheel, Twine check and the installed-wheel check (6 report routes), BUILD SUCCESSFUL |
| `reports-1-generated-packages.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| generated sdist, wheel and JUnit report | Generated archives, wheel contents and JUnit summary (73 tests, 0 failures) |
| `reports-1-generated-setup-py.png` | Karl Khouri \| Security Reports \| Requirement 1: PyBuilder and Makefile \| generated setup.py | The generated `setup()` call, including `httpx` as a runtime dependency |

## Requirement 2: Pytest

| File | Caption | What it shows |
|---|---|---|
| `audit-logs-2-make-test-start.png` | Karl Khouri \| Security Audit Logging \| Requirement 2: Pytest \| make test (collection and unit tests) | 95 tests collected; time parsing, secret validation, request-model boundaries and the credential checks |
| `audit-logs-2-make-test-end.png` | Karl Khouri \| Security Audit Logging \| Requirement 2: Pytest \| make test (API tests and result) | Role matrix, search filters and date boundaries, deletion records, immutability and outbox retry; 95 passed |
| `playbooks-2-make-test-start.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 2: Pytest \| make test (collection and unit tests) | 79 tests collected; request models, forward-only status changes, assignee rules and the create/read permission matrices |
| `playbooks-2-make-test-end.png` | Karl Khouri \| Security Playbook and Response Automation \| Requirement 2: Pytest \| make test (API tests and result) | Next-step-number rule, ordered execution, completion dates, reassignment history, delete rules and the old-schema upgrade; 79 passed |
| `reports-2-make-test-start.png` | Karl Khouri \| Security Reports \| Requirement 2: Pytest \| make test (collection and unit tests) | 73 tests collected; grouping, period filters, CVSS average and the nine upstream-failure mappings (503/502/401/403) |
| `reports-2-make-test-end.png` | Karl Khouri \| Security Reports \| Requirement 2: Pytest \| make test (API tests and result) | Role matrix, invalid periods, 404, audit events, failed sources marked unavailable and reconciliation with the real services; 73 passed |

The single warning in every run is a deprecation notice from `starlette`'s test client, not from the service code.

## Text output

| File | Content |
|---|---|
| `<service>-1-make-help.txt` | `make help` |
| `<service>-1-make-package.txt` | Full `make package` output from a clean start |
| `<service>-2-make-test.txt` | Full `make test` output, one line per test |
