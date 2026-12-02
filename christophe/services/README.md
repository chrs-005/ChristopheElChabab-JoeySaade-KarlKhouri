# Christophe ElChabab - Sprint II

The existing `christophe/` source package implements Threat Intelligence, Vulnerability Management and Incident Management. Each service directory here contains its own PyBuilder configuration, Makefile, Dockerfile and tests. Work is on `sprint2`; `sprint1-final` preserves the original submission.

## Build and test

Use Python 3.12 and GNU Make. Activate the virtual environment, then run from each of `threats/`, `vulnerabilities/` and `incidents/`:

```text
make install
make test
make build
make package
```

`install` installs the service's runtime/build/test requirements. `test` executes its isolated Pytest suite. `build` runs PyBuilder's package task. `package` runs the test/build graph, produces a wheel and source distribution, installs the wheel into a clean runtime environment and checks its schema/module/routes. `clean` removes generated targets. `run` starts that service from the existing source package. `profile` and `compare` run the profiling commands described below.

PyBuilder metadata identifies Christophe ElChabab, version 2.0.0 and the service's dependencies. `build_support.py` reuses Karl's existing staging and pytest helpers; its wheel check is specific to Christophe's package. Staging is generated build output under ignored `target/`, not a second development copy.

Generated files include `target/dist/<package>-2.0.0/setup.py`, its `dist/` wheel/source archive, and `target/reports/pytest-junit.xml` and `pytest-output.txt`. Inspect these alongside successful commands when taking the required generated-file screenshots.

Current focused suites: Threats 32, Vulnerabilities 31, Incidents 21 tests; all 84 passed with no failures/skips. Fixtures use disposable databases, test-only credentials and controlled actors. They cover valid/invalid inputs, roles, missing resources, lifecycle rules, ownership, feed limits/failures and bookmark isolation. `pytest.raises` checks model/business exceptions. Real peer delivery is checked separately over HTTP and Docker.

## Containers and integration

Copy `compose.env.example` to a private `.env` in this folder and replace the three distinct secret placeholders. Use the same private values across the team. From this folder:

```text
docker compose --env-file .env build
docker compose --env-file .env up -d
docker compose --env-file .env ps
docker compose --env-file .env logs --tail 20
docker compose --env-file .env stop threats
docker compose --env-file .env start threats
docker compose --env-file .env restart incidents
```

The root `compose.yaml` now includes these three entries and Karl's fragment for the complete team deployment. Images are `christophe-elchabab/<service>:2.0.0`; host/container ports are 8104/8004, 8105/8005 and 8106/8006. Containers use `security-net`, the persistent `sprint2-data` volume and `/data/sprint2.db`. Runtime UID 10001 matches Karl's images. Secrets are supplied at runtime and excluded from build contexts.

The audit and notification URLs are `http://audit-logs:8007` and `http://notifications:8003`. Events retain the original field names; missing peers leave them queued. Reports continue receiving JSON lists, original fields and ISO timestamps. Administrator/auditor list access and analyst/employee incident scope are preserved.

The earlier container verification used the three built images and ran the existing peer implementations from read-only mounts. It did not supply replacement implementations for Joey or Karl. Its separate database was `/data/christophe-container-check.db`, preserving demonstration data. Actual network, persistence, port, status and log outputs are in [container evidence](../../docs/evidence/sprint2/christophe/containers/).

## HTTP error handling

All services return consistent JSON error bodies. Invalid/missing fields and invalid references return 400; missing/invalid credentials return 401; role/ownership denial returns 403; unknown resources return 404. Unexpected errors return a safe 500; unavailable database/dependency failures return 503. All nine services now opt in to the shared temporary-database rule: an unreachable, locked, busy, read-only or I/O-failed database returns `503`, `Retry-After: 5` and `Service temporarily unavailable, please retry later`. A missing table remains a safe `500`. Christophe's previous validation opt-in already returned `400`; it was retained. Existing duplicate and lifecycle conflicts retain 409. OpenAPI documents the implemented 400 validation response.

The normal Postman collection demonstrates 400/401/403/404 on all three services. For reproducible 500/503 cases, run from the repository root:

```text
python christophe/services/http_fault_demo.py threats --status 500
```

The command starts the actual service at `http://127.0.0.1:8200` with a disposable database and prints the path to a private Postman environment. Import that environment and `postman/christophe.faults.collection.json`, select the environment and send the matching HTTP 500 request. Stop the server, repeat with `--status 503`, then repeat for `vulnerabilities` and `incidents`.

The 500 case removes the service table in that disposable database; the 503 case selects an inaccessible database directory. Both use real authenticated HTTP requests. These are controlled failure demonstrations, not normal production conditions. There are no production debug endpoints. The real database, production secrets and submitted Sprint I report are untouched. All six cases passed their Postman checks; see [HTTP evidence](../../docs/evidence/sprint2/christophe/integration/).

## Professional enhancements

**External Threat-Intelligence Feed - Threat Intelligence.** Administrator calls `POST /api/Christophe-ElChabab/threats/feed/import`. The URL comes from server configuration, not caller input. The importer limits responses to 1 MB and 1,000 indicators, validates/normalizes all indicators before writing, retains source attribution, skips duplicate type/value pairs and handles timeout/unavailable/invalid feeds. Audit events use the original schema.

The PDF permits a mock feed. Start the included local provider from the repository root:

```text
python christophe/services/threats/mock_feed.py --port 8204 --mode valid
```

Set `THREAT_FEED_URL=http://127.0.0.1:8204/` for host processes, or `http://host.docker.internal:8204/` for Docker Desktop. Modes `invalid`, `timeout` and `unavailable` demonstrate failures. `THREAT_FEED_TIMEOUT` defaults to three seconds and must be greater than zero and at most 30. Feed format is `{source, indicators}`; each indicator contains `type`, `value`, `description` and `severity`. Repeated imports may legitimately report zero new indicators.

**Database Indexing - Vulnerability Management.** `vulnerabilities_cve` indexes `(cve_id,id)` for existing CVE searches. It preserves record order/results and supports duplicate CVE values on different findings. The captured query plan changes from a table scan to indexed search. Storage/write cost and the controlled workload limit are part of the analysis.

**Saved Investigations / Favorites - Incident Management.** Analysts use `POST /incidents/{id}/saved`, `GET /incidents/saved` and `DELETE /incidents/{id}/saved` under the existing owner prefix. Ownership derives from authentication. Saving requires assignment; duplicate saves return 409. Reassigned incidents disappear from the old analyst's list, who can still remove their own bookmark. Another analyst cannot read/remove it. Existing incident list permissions remain unchanged.

## Profiling and optimization

Install `profiling/requirements.txt`. The harness uses 30,000 deterministic records, 100 actual service-function calls and three unprofiled timing runs. CPU, line, RSS memory and test coverage run separately. HTTP/token/outbox overhead is excluded from the timed workload; this limits interpretation. RSS sampling can miss short peaks and memory differences include process noise.

| Service | Three opportunities assessed | Implemented optimization | Recorded median seconds |
|---|---|---|---|
| Threats | Severity/source scan; 7,400 row-to-dict calls; 100 connection opens/closes. | `(severity,source,id)` index. | 0.898567 to 0.108078 |
| Vulnerabilities | CVE scan; 10,000 row-to-dict calls; 100 connection opens/closes. | `(cve_id,id)` index. | 0.603218 to 0.113613 |
| Incidents | Assigned-analyst scan; 29,800 row-to-dict calls; 100 connection opens/closes. | `(assigned_to,id)` index. | 0.710645 to 0.273512 |

The call counts and connection costs appear in each before-run cProfile output. The remaining opportunities are candidates, not claimed improvements; any connection reuse would need to preserve thread ownership and transaction boundaries. The same row totals were returned before/after. These timings describe the selected query workloads, not general API latency.

The exact measured revisions are tagged `christophe-profile-before` and `christophe-profile-after`; they precede later shared-handler integration and expanded regression suites. Preserve the original measurements. For a fresh, clearly labelled execution screenshot, run from a service directory, substituting its name:

```text
python ../profiling/run_profile.py threats --commit christophe-profile-before --label screenshot-before
python ../profiling/run_profile.py threats --commit christophe-profile-after --label screenshot-after
python ../profiling/run_profile.py threats --compare
```

Replay uses a temporary Git export outside the repository. Complete labels cannot be overwritten; choose a new label for another run. The original before/after comparisons remain available under [profiling evidence](../../docs/evidence/sprint2/christophe/profiling/). Keep test-suite coverage distinct from the profiling workload's execution.

## Postman and remaining report evidence

Import `postman/christophe.collection.json` and its environment template. Fill administrator credentials and `newUserPassword` privately; select that environment. URLs default to ports 8101-8109. Run folders in order, with Cleanup last. Setup calls Joey's existing APIs to obtain real users, roles, tokens and an asset. The enhancements and error-distinction folders exercise Christophe's implementation; peer integration calls verify actual delivery/reports.

The earlier container-backed run completed 128 requests and 293 assertions with zero failures. After the latest teammate integration, the actual root Compose deployment passed 122 requests and 281 assertions with Cleanup deferred to retain users/assets for peer checks. The final complete collection, including Cleanup, then passed 128 requests and 293 assertions at production limits on the fresh `/data/christophe-team-finalcheck-20261202.db` database. Setup now spaces registrations by 21 seconds; the waiting time respects the three-per-minute rule. The complete current Pytest run passed 862 tests with no failures/skips. Current module coverage is Threats 97%, Vulnerabilities 97% and Incidents 100%. Six separate controlled database-fault runs also passed. Those are execution checks, not substitutes for the required screenshots. The current combined-deployment and peer-check outputs are in `docs/evidence/sprint2/christophe/integration/team-*.txt`. Peer checks use `/data/christophe-team-check-20261202.db`; the final complete run and current deployment use `/data/christophe-team-finalcheck-20261202.db`. Both are separate from earlier demonstration databases. Users limits were raised only during the high-volume automated collection run, then restored to their production defaults. An immediate provider status query observed `sending`; after its three-second timeout, the original pending/recovery assertions passed. Do not interpret an in-flight send as a completed failure.

For each service, capture build/test execution and generated-file contents; container build/status/logs/ports/stop-restart/persistence; CPU/line/memory/coverage and before/after analysis; the six HTTP status cases; and its assigned enhancement's success/failure behaviour. Captions identify `Christophe ElChabab | service | requirement | operation`. Put screenshots beside their explanations in the Word report, including both sprints' Git-history images. No fixed screenshot count is prescribed.

For the first capture, open PowerShell and run:

```powershell
Set-Location 'C:\1Christophe\AUB\FALL 2026-2027\EECE 435L\Final Project\ChristopheElChabab-JoeySaade-KarlKhouri\christophe\services\threats'
$env:PATH = "$env:LOCALAPPDATA\Sprint2-Tools\make;$PWD\..\.venv\Scripts;$env:PATH"
make help
```

Capture the command and the Threat Intelligence targets. Then run `make package` and capture its start and successful end: 32 tests passed, wheel/source distributions, installed-wheel check and `BUILD SUCCESSFUL`. Run `make test` for the detailed test names and result. For generated-file evidence, inspect:

```powershell
Get-Content .\target\dist\christophe-elchabab-threats-2.0.0\setup.py
Get-ChildItem .\target\dist\christophe-elchabab-threats-2.0.0\dist
```

Save genuine captures under `docs/evidence/sprint2/christophe/screenshots/`. Repeat the build/test/generated-file sequence from `../vulnerabilities` (31 tests) and `../incidents` (21 tests), substituting each package name. Later capture Docker, profiling, Postman and the three enhancements, then both sprints' Git history. Finish the report only after placing those captures beside the matching explanations. Source-code images alone are not execution evidence.

Use `Christophe ElChabab-Joey Saade-Karl Khouri-Sprint2.docx` for the combined report. Screenshots/report integration remain pending. Check all files before the single permitted Moodle submission.

Tool documentation: [PyBuilder](https://pybuilder.io/documentation/), [Pytest](https://docs.pytest.org/), [Docker Compose](https://docs.docker.com/compose/), [coverage.py](https://coverage.readthedocs.io/), [line_profiler](https://github.com/pyutils/line_profiler), [memory_profiler](https://github.com/pythonprofilers/memory_profiler), [GNU Make](https://www.gnu.org/software/make/) and the [Windows Make port used locally](https://github.com/mbuilov/gnumake-windows).

## Recorded terminal evidence, 2 December 2026

The local recording produced 40 reviewed terminal frames under `docs/evidence/sprint2/christophe/screenshots/terminal/`. These images remain local for embedding in the Word report. They cover each service's build, generated files, current tests and coverage, CPU/line profiling before and after optimization, memory/query-plan comparisons, and the combined Docker build/status/configuration/log/persistence checks.

The corresponding fresh profiler outputs are retained in `docs/evidence/sprint2/christophe/profiling/recorded-20261202/<service>/before`, `after` and `comparison.txt`. Use this recorded run's values beside its screenshots in the report; the earlier measured runs remain unchanged.

| Recorded workload | Median before (s) | Median after (s) | Before/after ratio | Returned rows in both runs |
|---|---:|---:|---:|---:|
| Threats | 0.504101 | 0.079524 | 6.339 | 7400 |
| Vulnerabilities | 0.504506 | 0.128510 | 3.926 | 10000 |
| Incidents | 1.003314 | 0.333383 | 3.009 | 29800 |

The replay uses the same preserved source tags and deterministic workload as the original measurements. These are direct service-function query timings. The three current service test suites separately passed 32, 31 and 21 tests, with 97%, 97% and 100% module coverage. RSS sampling and process variation limit memory conclusions. Postman evidence and both sprints' Git-history images still need to be placed in the report.
