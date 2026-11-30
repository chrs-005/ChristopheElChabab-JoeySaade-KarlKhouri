# Sprint II work plan

Security Incident Detection and Response Management System Backend

Team: Christophe ElChabab, Joey Saade, Karl Khouri.

Deadline supplied by Christophe: Friday, 4 December 2026. Check Moodle for the exact cutoff time. All service/subservice pushes and Moodle uploads must finish before that cutoff.

The authorities for this plan are `Final_Project_2026-2027-Sprint II.pdf` and the professor's subsequent clarification supplied on 30 November 2026. That clarification specifies the Git workflow, permits changes to existing service files, requires Git-history images inside the Sprint II report, specifies its filename, and permits only one Moodle submission. Enhancement selections, tooling-directory names and effort estimates below are team planning choices.

## Repository and Sprint I preservation

Continue in the existing repository:

https://github.com/chrs-005/ChristopheElChabab-JoeySaade-KarlKhouri

Sprint I baseline: `7779ab2c8f2d5c4d464d95c0293f179d0a0f16fb`, identified by the Git tag `sprint1-final`.

Use the branch `sprint2`, created directly from `sprint1-final`. Continue modifying the existing `joey/`, `karl/`, `christophe/`, tests, requirements and configuration files on that branch as needed for Sprint II. Add the required build/deployment/profiling files alongside the existing project. Do not create a separate runtime containing copies of the services.

The tag keeps the submitted Sprint I code and report identifiable and recoverable. Do not change the submitted Sprint I report content; put the new Sprint II report in a separate file. Service-source changes on `sprint2` are explicitly permitted by the clarification and are necessary for error handling, optimization and other enhancements.

Every student commits and pushes their own implementation and evidence on `sprint2` under their own Git identity. Use separate, meaningful commits for real Sprint II changes. Pull this branch before starting and before pushing; coordinate changes to another owner's helper. Do not rewrite the Sprint I tag/history or work on `main` for this sprint.

## Equal allocation

The numbers below are relative effort estimates for planning, not course marks or promised hours. Each student has the same mandatory workload across three services, three distinct enhancements totalling nine estimated units, and one shared integration responsibility. These nine menu selections are different across the team.

| Owner | Original services, retained in Sprint II | Enhancement effort | Shared responsibility |
|---|---|---|---|
| Joey Saade | Users and Identity Management; Asset Management; Notification and Alert Management | 3 + 2 + 4 = 9 | Integrate the common Compose deployment and service environment/network contract. Each owner still implements and runs their own three Dockerfiles. |
| Karl Khouri | Security Audit Logging; Security Playbook and Response Automation; Security Reports | 3 + 3 + 3 = 9 | Coordinate the profiling/evidence format and run the final cross-service resilience check. Each owner still profiles and explains their own services. |
| Christophe ElChabab | Threat Intelligence; Vulnerability Management; Incident Management | 3 + 2 + 4 = 9 | Maintain the Sprint I tag/Sprint II branch setup and combine the three owners' finished Word report sections and submission files. Each owner writes and supplies their own evidence. |

### Joey Saade: three selected enhancements

| PDF menu item | Target service | Effort | Required demonstration |
|---|---|---|---|
| Rate Limiting and Throttling | Users and Identity Management | 3 | Configurable limits on selected sensitive endpoints; permitted requests, rejected requests and recovery when the limit window resets. |
| Health and Readiness Checks | Asset Management | 2 | New health/readiness endpoints; healthy and unhealthy dependency states; explain how an operator uses the results. |
| Third-Party Notification Provider | Notification and Alert Management | 4 | Deliver a critical security alert to a provider or a local/mock equivalent, which the PDF permits. Show delivery status, failure handling and secure credential configuration. |

### Karl Khouri: three selected enhancements

| PDF menu item | Target service | Effort | Required demonstration |
|---|---|---|---|
| Caching Mechanism | Security Audit Logging | 3 | Cache frequently read log/search data using a suitable local cache or another permitted cache. Show hits, misses, invalidation after inserts/deletions and measured response-time improvement. Preserve caller access restrictions. |
| Circuit Breaker Pattern | Security Reports | 3 | Apply a circuit breaker to upstream API calls. Show closed, open and half-open states, timeout/fallback behaviour and recovery. Existing Sprint I timeout/503 handling alone is not this enhancement. |
| Incomplete Workflow Alerts | Security Playbook and Response Automation | 3 | Detect response actions pending beyond a configurable threshold, notify the responsible user through Notifications and demonstrate duplicate-alert prevention. |

### Christophe ElChabab: three selected enhancements

| PDF menu item | Target service | Effort | Required demonstration |
|---|---|---|---|
| External Threat-Intelligence Feed | Threat Intelligence | 3 | Retrieve from a public or mock feed/API, both permitted by the PDF. Demonstrate normalization, source attribution, timeout/failure handling and validation of external data. |
| Database Indexing | Vulnerability Management | 2 | Select new indexes for real high-use vulnerability searches, based on query plans/workload measurements. Compare before/after plans or query performance; pre-existing primary-key/unique indexes do not constitute new work. |
| Saved Investigations / Favorites | Incident Management | 4 | Allow analysts to add, view and remove saved incidents, enforcing bookmark ownership and the existing incident access restrictions. Demonstrate denied cross-user access. |

Every enhancement must be new relative to Sprint I. Existing environment-based secrets, reports, outbox retries and ordinary security checks are baseline functionality, not newly completed enhancements.

## Mandatory work for every one of the nine services

Requirements 1-5 below apply separately to all three services of each student. Requirement 6 is that student's three distinct selected enhancements, mapped to the target services above; it is not three enhancements for the entire team.

### 1. PyBuilder and Makefile

- Provide a service-specific PyBuilder configuration with metadata, dependencies and appropriate build tasks.
- Provide a service-specific Makefile with clear, repeatable targets, including install/build/test/clean/package as applicable.
- Run the build commands from that service's directory, not just one root build for all services.
- Include configuration files, genuine terminal output, screenshots and an explanation of the PyBuilder setup and each target.

### 2. Pytest

- Add a meaningful suite for each service: logic, validation, business rules, successful and unsuccessful cases, missing resources, boundaries and important edge cases.
- Use reusable fixtures where appropriate and `pytest.raises` or equivalent assertions for error conditions.
- Use controlled test configuration and disposable test databases. Keep Sprint I and demonstration data intact.
- Report passed, failed and skipped counts, the command, actual output and representative test explanations for each service. Sprint I Postman demonstrations do not replace these tests.

### 3. Docker and deployment

- Each service needs its own Dockerfile, image build and successful container run with its runtime dependencies/configuration.
- Use distinct port mappings, injected environment variables, a suitable network and persistent storage for data.
- Provide Compose configuration for the nine-service deployment and required dependencies.
- Demonstrate status, logs, port mappings, stopping and restarting containers, with explanations and genuine outputs.
- Keep secrets out of images and tracked configuration; provide example variable names/placeholders only.

### 4. CPU, line, memory and coverage profiling

- Profile actual service code with a repeatable workload using cProfile, line_profiler, memory_profiler and coverage.py or pytest-cov.
- Record the workload/data size, environment, tool versions, commands and limitations for each service.
- Apply the PDF's instruction to identify three justified optimization opportunities when analysing each service; implement an improvement and repeat the same workload/profiling procedure. The PDF explicitly requires a before/after comparison in each assigned service.
- Keep the before measurements before editing the relevant implementation. Compare CPU time, expensive lines, memory and coverage with actual generated outputs.
- Report the observed result, including unchanged or worse measurements. Do not claim an improvement that the measurements do not support.
- An enhancement may also affect measured performance, but explain and demonstrate both requirements rather than using one screenshot as the entire explanation for both.

### 5. HTTP status codes and error handling

| Code | Required meaning |
|---|---|
| 400 | Invalid input, missing required fields or malformed requests. |
| 401 | Missing or invalid authentication credentials. |
| 403 | Authenticated user lacks permission for the operation. |
| 404 | Requested resource does not exist. |
| 500 | Unexpected server error, with a safe response that exposes no sensitive information. |
| 503 | Required service temporarily unavailable or unable to process requests. |

Use meaningful, consistent response messages. Demonstrate the distinctions in Postman for each service, with each applicable code showing the actual request, response body and status. Use controlled test faults for server/dependency failures and explain the observed behaviour. Do not add public debug endpoints solely to manufacture an error screenshot.

The Sprint I implementation returns 422 for a number of validation failures. Address the Sprint II 400 requirement in the existing services and tests on the `sprint2` branch. Preserve existing ownership/role rules and successful API contracts. The old implementation/tests remain recoverable through `sprint1-final`.

### 6. Professional enhancements

Each owner implements the three assigned menu items above and supplies their own design, implementation, execution evidence, relevant failure cases, results, limitations and assumptions. Each feature must identify its owner and target service(s).

## Workspace and integration contract

Use the existing source packages. The proposed service-specific tooling directories below hold each service's PyBuilder configuration, Makefile, Dockerfile and related files; they do not contain copies of the service implementation. Owners add these files next; the plan does not claim they are already complete.

| Service tooling directory | Owner | Existing runtime app | Host / container port |
|---|---|---|---|
| `joey/services/users/` | Joey Saade | `joey.users:app` | 8101 / 8001 |
| `joey/services/assets/` | Joey Saade | `joey.assets:app` | 8102 / 8002 |
| `joey/services/notifications/` | Joey Saade | `joey.notifications:app` | 8103 / 8003 |
| `christophe/services/threats/` | Christophe ElChabab | `christophe.threats:app` | 8104 / 8004 |
| `christophe/services/vulnerabilities/` | Christophe ElChabab | `christophe.vulnerabilities:app` | 8105 / 8005 |
| `christophe/services/incidents/` | Christophe ElChabab | `christophe.incidents:app` | 8106 / 8006 |
| `karl/services/audit-logs/` | Karl Khouri | `karl.audit_logs:app` | 8107 / 8007 |
| `karl/services/playbooks/` | Karl Khouri | `karl.playbooks:app` | 8108 / 8008 |
| `karl/services/reports/` | Karl Khouri | `karl.reports:app` | 8109 / 8009 |

- Preserve `/api/Joey-Saade`, `/api/Christophe-ElChabab` and `/api/Karl-Khouri` and the original service ownership. Document any new enhancement endpoints under the corresponding owner.
- Run local apps from the existing repository root on `sprint2`. Service-directory build/test configurations must refer to those same existing packages. Do not duplicate packages to make the builds work.
- Use Python 3.12, matching the existing project setup. Extend `requirements.txt` or appropriate service dependency configurations on this branch as required, coordinating shared changes.
- Keep the existing shared SQLite design. Use a fresh `sprint2.db` for local demonstrations, separate test databases, and `/data/sprint2.db` on a persistent shared Compose volume. Never mount the Sprint I database for new work.
- Compose service names are `users`, `assets`, `notifications`, `threats`, `vulnerabilities`, `incidents`, `audit-logs`, `playbooks` and `reports`, on a common network. Container-to-container URLs use those DNS names and container ports, not `127.0.0.1` or host ports. Configure local dependency URLs for ports 8101-8109 when running the development commands below.
- Preserve the existing bearer-token and service-key contracts. Configure private secrets consistently across services. Joey owns shared `joey/common.py`/authentication contracts; Karl owns his common helpers; Christophe owns his common helpers. Coordinate interface changes before dependent edits.
- Every owner supplies and runs their three service entries for the common Compose file. Joey coordinates the final integration; this does not transfer ownership of the other six services.
- Put Sprint II evidence under `docs/evidence/sprint2/<owner>/` and new report material under `report/sprint2/`. Keep the original submitted Sprint I report content unchanged.

### Start locally, without waiting for another student

From the repository root, fetch the new branch and tag. For a checkout without a local `sprint2` branch yet:

```powershell
git fetch origin --tags
git switch --track origin/sprint2
```

If the local branch already exists, use `git switch sprint2` and `git pull --ff-only origin sprint2` instead. Subsequent pushes use `git push origin sprint2`.

Activate a Python 3.12 virtual environment and install the project's requirements. Use private configuration for the three secrets and five bootstrap-administrator fields; do not commit it. Before any bootstrap or service startup, select a new Sprint II database, for example in PowerShell:

```powershell
$env:DATABASE_PATH = Join-Path (Get-Location) 'sprint2.db'
```

Set the same database in each development terminal, configure local dependency URLs for ports 8101-8109, and run `python -m joey.bootstrap_admin` once against that new database. Keep the existing demonstration database intact. Shared environment/Compose configuration is Joey's integration responsibility.

Start any needed baseline service from this directory, for example:

```text
python -m uvicorn joey.users:app --port 8101
python -m uvicorn joey.assets:app --port 8102
python -m uvicorn joey.notifications:app --port 8103
python -m uvicorn christophe.threats:app --port 8104
python -m uvicorn christophe.vulnerabilities:app --port 8105
python -m uvicorn christophe.incidents:app --port 8106
python -m uvicorn karl.audit_logs:app --port 8107
python -m uvicorn karl.playbooks:app --port 8108
python -m uvicorn karl.reports:app --port 8109
```

These are separate terminal commands for development, not completed Docker/build evidence. All nine original services are already available on the branch, so no teammate has to implement a dependency before another can start.

## Evidence and Word report

For every requirement 1-6 and every selected enhancement, each student supplies a concise subsection containing execution screenshots, explanatory captions, actual inputs/outputs/logs/measurements, relevant edge/failure cases, results, limitations, assumptions and generated configuration/files. Capture contents of generated files where applicable, in addition to running commands. Source-code screenshots alone do not prove execution.

Caption format: `<student full name> | <service> | <requirement> | <operation demonstrated>`.

Place evidence beside its corresponding explanation in the Word report. A separate screenshots folder alone is explicitly insufficient. There is no fixed screenshot count in the PDF; coverage of the required operations and explanations determines completeness.

Place both Sprint I and Sprint II Git-history images inside the Sprint II report itself, with captions and explanations. A folder or separate image upload alone does not meet the professor's clarification.

Required final report filename, using the team's full names:

`Christophe ElChabab-Joey Saade-Karl Khouri-Sprint2.docx`

Follow all thirteen report-structure items in the PDF:

1. Title page: project title, Sprint II, course/term and all three names.
2. Automatically generated table of contents covering requirements 1-6; use Word heading styles.
3. Sprint II overview from each owner, without repeating Sprint I's introduction/baseline architecture.
4. PyBuilder/Makefile evidence for each owned service.
5. Pytest strategy, representative cases and execution evidence for each owned service.
6. Docker/networking/Compose/deployment evidence for each owned service.
7. CPU/line/memory/coverage results and before/after optimization analysis for each owned service.
8. HTTP error handling/status evidence for each owned service.
9. Professional Enhancement 1: a named subsection for each student's first selection.
10. Professional Enhancement 2: a named subsection for each student's second selection.
11. Professional Enhancement 3: a named subsection for each student's third selection.
12. Limitations and lessons learned.
13. References to tools, libraries, documentation and other resources used.

Items 9-11 must cover all nine selected enhancements, not just three team-wide features. Each owner supplies their own text/evidence; Christophe combines the Word report and checks its generated contents table.

The existing submitted Sprint I report is a PDF generated from LaTeX; no Word version is currently tracked. Sprint II explicitly requests a separate Word report for Sprint I. Preserve the submitted report unchanged and prepare a content-preserving Word-format copy for the requested upload; do not rewrite or correct its content. This format task remains pending.

## Schedule and completion checks

| Date | All three owners, in parallel |
|---|---|
| Monday, 30 November | Fetch the tag/branch, switch to `sprint2`, and establish per-service build/test configurations and controlled fixtures in the existing project. Confirm shared ports, environment and interfaces. |
| Tuesday, 1 December | Finish baseline build/test execution, service images/Compose integration and HTTP error cases; capture the required execution evidence as it is produced. |
| Wednesday, 2 December | Record profiling baselines, implement measured optimizations and complete the three selected enhancements. Capture normal and failure paths. |
| Thursday, 3 December | Complete all nine-service integration checks, evidence/captions and each owner's Word report sections; assemble both required reports and Git-history captures. |
| Friday, 4 December | Final review, missing evidence fixes and Moodle submission before the actual cutoff. Leave time for uploads. |

No engineering requirement, enhancement, test result, screenshot or report is marked complete by this preparation commit. Each owner must run and demonstrate their own work.

Final checks:

- All nine services meet the per-service requirements; all nine selected enhancements have a named owner and execution evidence.
- New work is committed/pushed by its actual owner on `sprint2`; `sprint1-final` still identifies the unchanged submitted Sprint I version. Existing service files may change on the new branch.
- The repository is shared with the course TAs; verify their existing access rather than assuming it.
- The Word report contains all required explanations and adjacent screenshots, including actual generated-file contents where applicable, with the four required caption fields.
- The separate Sprint I Word-format copy preserves the original report content. Keep the existing submitted PDF unchanged.
- Capture GitHub history for Sprint I and separately for Sprint II after the relevant work is pushed, and embed both images inside the Sprint II Word report.
- Verify the exact report filename shown above.
- One team member uploads the complete, checked submission to Moodle only once. Moodle does not allow overwriting it. Finish all pushes/uploads before the deadline.

## Moodle deliverables

Upload the complete set once, not a ZIP:

1. A text file containing all three students' full names and the GitHub repository link.
2. `Christophe ElChabab-Joey Saade-Karl Khouri-Sprint2.docx`, including the Git-history images for both sprints inside the report.
3. The separate Sprint I Word report with its submitted content unchanged.

Both required Git-history images belong inside the Sprint II report, as clarified by the professor; separate image files cannot substitute for that placement.

The backend code, service build/test/deployment configurations, generated outputs and relevant evidence belong in GitHub. The report must also embed the required evidence beside the explanations; linking to a repository folder is not a substitute.
