# Karl Khouri: Sprint II requirement 4, profiling and optimisation

Measurements for Karl Khouri's three services:
- Security Audit Logging;
- Security Playbook and Response Automation;
- Security Reports.

Each service was profiled with a fixed, repeatable workload. Three optimisations per service were chosen from those profiles and implemented. Then the same workload and procedure were run again.

Every number below comes from the files in this folder. All gains are stated as measured, including the ones that turned out small.

## Environment

| Item | Value |
|---|---|
| Machine | Windows 11 (10.0.26200), Intel Core i7-13650HX (6 performance + 8 efficiency cores, 20 threads), 15.7 GiB RAM, on mains power |
| Python | 3.12.10 |
| Service stack | FastAPI 0.122.0, Starlette 0.50.0, Pydantic 2.9.2, httpx 0.28.1, SQLite (Python's built-in `sqlite3`) |
| Profiling tools | line_profiler 5.1.0, memory-profiler 0.61.0 (psutil 7.2.2 backend), coverage 7.18.0, pytest 8.3.4, pytest-cov 7.1.0, cProfile (standard library) |
| Before code | commit `868d9a6` (the requirement 3 commit), exported read-only with `git archive` |
| After code | the same commit plus the changes described below |
| Recorded | 1 December 2026 |

## Procedure

The harness is in [`karl/services/profiling/`](../../../../../karl/services/profiling/). `workloads.py` defines one workload per service, and `run_profile.py` runs it under each tool.

**Workload.**
- Each run starts from a fresh SQLite file, seeded from the fixed seed 2026, so every run processes the same rows.
- The real FastAPI app runs in-process through Starlette's `TestClient`, so each request goes through routing, validation, the token check, SQLite and JSON serialisation.
- Outbox delivery to other services is switched off, as in the pytest suites.

**Separate runs per tool.** Each tool gets its own clean run, so one profiler's overhead never ends up in another's numbers:

1. **Timing:** 3 runs with no profiler attached; the median per phase is reported (min and max are in `summary.txt`).
2. **Isolated timings:** single-threaded, best of 7, no HTTP. They show the effect of each change on its own (SQL queries or single functions).
3. **cProfile:** call counts and times per function, in all threads (`cprofile.prof`, `cprofile.txt`).
4. **line_profiler:** line-by-line times of the service functions (`line-profile.txt`).
5. **memory_profiler:** process RSS during each phase, plus a line-by-line memory report of the heaviest request (`memory.txt`).
6. **Coverage:** coverage.py over the workload, showing which service lines the profile exercised, and pytest-cov over the service's test suite (`coverage.txt`).

**Same procedure before and after.** `--commit 868d9a6` profiles the original code from a temporary `git archive` export. Before and after therefore use the identical harness, workload, machine and session. Each pair ran back to back, and nothing in the repository was checked out or stashed.

**Steady CPU.** In trial runs, identical code ran 3–6x slower from one run to the next. The cause: Windows 11 moves background processes onto the efficiency cores (EcoQoS power throttling). The harness opts its own process out of power throttling and raises its priority. With that, repeated runs of the same code agree within a few percent.

```powershell
python -m pip install -r karl\services\profiling\requirements-profiling.txt
python karl\services\profiling\run_profile.py audit-logs --label before --commit 868d9a6
python karl\services\profiling\run_profile.py audit-logs --label after
python karl\services\profiling\run_profile.py audit-logs --compare before after
```

The same commands work for `playbooks` and `reports`. Inside a service folder they are `make profile LABEL=after` and `make compare`.

## Security Audit Logging

**Workload.** 20,000 stored log entries:
- 12 actions, 9 services, 4 severities, 20 actors, spread over 90 days;
- inserted before timing starts.

Then the timed requests:
- 500 event POSTs with the service key, plus 100 duplicate retries;
- 3 full listings;
- 60 searches over 6 filter mixes;
- 60 user histories;
- 300 single-entry reads.

### What the profile showed

1. **JSON conversion.** `jsonable_encoder` took 14.2 s of the 20.9 s profiled (68%), in 5.2 million calls.
   - That is FastAPI's generic conversion of every returned value, applied before the JSON is written.
   - The rows are already plain strings, integers and nulls, so this work isn't needed.
2. **Unindexed searches.**
   - In line_profiler, the line that runs the search query and builds its rows took 1,522 ms, 98.4% of `search_logs`.
   - The query plans (`before/query-plans.txt`) show that 3 of the 6 searches scan the whole table: by action, by service and action, and by subject.
3. **Row conversion.**
   - `row_dict` ran 193,253 times (once per returned row).
   - The full listing grew the process by 35.0 MiB while it ran.

### Optimisations

| # | Change | Where |
|---|---|---|
| 1 | List, search and user-history responses are serialised directly with `json.dumps`, using the same settings as FastAPI's `JSONResponse` | `karl/common.py` (`json_response`), `karl/audit_logs.py` |
| 2 | Three indexes, one for each search filter that used to scan the table. Each ends in `occurred_at`, so results come back already in the listing's order | `karl/schema.sql` (`audit_logs_action`, `audit_logs_service`, `audit_logs_subject`) |
| 3 | Rows are read as plain tuples and paired with the column names, instead of `sqlite3.Row` plus a `row_dict` call per row | `karl/common.py` (`fetch_rows`) |

### Results

| Phase (median of 3) | Before | After | Change |
|---|---|---|---|
| List (3 GET, 20,500 rows each) | 1.384 s | 0.396 s | 3.5x faster |
| Search (60 GET) | 2.854 s | 0.755 s | 3.8x faster |
| User history (60 GET) | 1.501 s | 0.501 s | 3.0x faster |
| Create (600 POST) | 2.346 s | 2.398 s | +2% |
| Detail (300 GET), code unchanged | 0.525 s | 0.547 s | +4% (noise level) |
| **Total** | **8.660 s** | **4.588 s** | **1.9x faster** |

Isolated SQL time of each search query (`query-plans.txt` shows the plan behind each):

| Search | Before | After | Change |
|---|---|---|---|
| `action=login_failed` (1,649 rows) | 34.7 ms | 5.7 ms | 6.1x faster (new index instead of a full scan) |
| `related_service=users&action=user_updated` (164 rows) | 32.4 ms | 4.2 ms | 7.8x faster (new index) |
| `subject_id=123` (36 rows) | 32.0 ms | 0.1 ms | about 330x faster (new index) |
| `severity=Critical` + September date range | 10.9 ms | 12.1 ms | no change: same plan |
| `start_date=2026-10-15` | 11.1 ms | 11.7 ms | no change: same plan |
| `actor_user_id=7` | 3.3 ms | 3.4 ms | no change: same index (control) |

**Other effects.**
- `jsonable_encoder` fell from 14.2 s to 0.1 s.
- Total function calls fell from 73.7 million to 3.8 million.
- The listing's memory growth fell from 35.0 to 22.5 MiB.

**Cost.** Every insert now maintains three more indexes. The create phase measured +2% in this run, and +7% and +12% in two earlier runs of the same code. So expect up to about 10% slower writes, for 3–4x faster reads.

**Rejected change.** A combined (actor, time) index for the user history was also tried. It made no measurable difference: the history query took 278 ms before and 298 ms after in line_profiler. It was removed, and the original actor index kept. The history phase's 3.0x gain comes from optimisations 1 and 3.

## Security Playbook and Response Automation

**Workload.** 400 stored playbooks inserted before timing starts:
- 6 steps each, 2,400 actions in mixed states;
- 4,841 history rows.

Then the timed requests:
- 40 playbook creations with 5 assigned steps each;
- 5 full listings and 10 listings filtered by category;
- 200 detail reads and 200 history reads;
- 100 status and assignment updates;
- 40 added steps.

### What the profile showed

1. **N+1 queries in the listing.**
   - `list_playbooks` spent 98.3% of its time in one line that calls `playbook_detail` once per playbook.
   - The 15 listings made 2,929 such calls, which ran two queries each: 5,858 queries.
2. **JSON conversion.** `jsonable_encoder` took 1.58 s of the 4.53 s profiled (35%), in 530,726 calls on the nested playbook and step dicts.
3. **Unindexed history.**
   - The history query was 66.5% of `get_history`.
   - Its plan was `SCAN action_history`: every read went through all 4,841 rows.

### Optimisations

| # | Change | Where |
|---|---|---|
| 1 | The listing reads all matching playbooks and all their steps in two queries, inside one read transaction, and groups the steps in Python. `playbook_detail` and the listing share `with_execution` for the execution state | `karl/playbooks.py` |
| 2 | List, detail and history responses are serialised directly | `karl/playbooks.py`, `karl/common.py` |
| 3 | An index on `action_history(original_playbook_id)` | `karl/schema.sql` (`action_history_playbook`) |

### Results

| Phase (median of 3) | Before | After | Change |
|---|---|---|---|
| List (5 GET, 440 playbooks) | 0.427 s | 0.069 s | 6.2x faster |
| Filtered list (10 GET) | 0.128 s | 0.039 s | 3.3x faster |
| History (200 GET) | 0.451 s | 0.357 s | 1.3x faster |
| Detail (200 GET) | 0.401 s | 0.364 s | 1.1x faster |
| Create, status/assign, add step (writes, code unchanged) | 0.220 / 0.564 / 0.251 s | 0.236 / 0.540 / 0.215 s | within ±15%, noise on phases this short |
| **Total** | **2.484 s** | **1.844 s** | **1.3x faster** |

**Supporting measurements.**
- The isolated history query, 100 times, went from 16.2 to 4.9 ms (3.3x). The plan changed from `SCAN action_history` to `SEARCH action_history USING INDEX action_history_playbook`.
- In the listings, `playbook_detail` calls dropped to zero. The 240 calls left come from the detail and create requests.
- `jsonable_encoder` fell from 1.58 s to 0.03 s.
- Total function calls fell from 9.4 million to 2.3 million.

**Cost.** The new index adds one index update per history row written (on step creation, status changes and reassignment). No write phase changed beyond the run-to-run noise.

## Security Reports

**Workload.** The six upstream list APIs are replaced by a stub. It waits 20 ms, standing in for network latency, and returns real JSON bytes, which the service parses as it would an httpx response:
- 2,000 users;
- 5,000 each of assets, threats, vulnerabilities and incidents;
- 20,000 audit events.

Then the timed requests:
- 5 summaries without a period;
- 5 summaries for 1–30 September 2026;
- 4 period-filtered reports for each of the 5 single report types.

### What the profile showed

1. **Waiting on upstreams.**
   - In `fetch`, the line that waits for the upstream reply took 77.8% of the function's time.
   - The summary fetched its six sources one after another, waiting 6 × 20 ms per summary.
   - The simulated latency (`time.sleep`) made up 1.64 s of the 3.72 s profiled.
2. **Timestamp parsing.**
   - In `within` (the period filter), the `parse_time` line was 70.6% of the function: 370,050 calls.
   - `parse_time` is written for request parameters. It builds an `HTTPException` for bad input and converts every value to UTC.
3. **Sorting in the activity report.**
   - The activity report sorted all 20,000 timestamps just to read the first and last one: line 103, 61 ms.
   - It also sorted all events to keep only the 5 most recent: line 104, 104 ms.

### Optimisations

| # | Change | Where |
|---|---|---|
| 1 | The summary fetches its six sources in parallel threads and reads the results in the original order. The shared httpx client is thread-safe, and a lock stops two threads from creating it at once | `karl/reports.py` (`summary`, `http_get`) |
| 2 | `record_time` parses record timestamps with the same rules as `parse_time`. Unreadable values return `None` instead of raising an exception, and the UTC conversion is skipped, since timezone-aware datetimes compare correctly anyway | `karl/reports.py` (`record_time`, `within`) |
| 3 | `min`/`max` for the first and last event, and `heapq.nlargest(5, …)` for the most recent. Same results, no full sorts | `karl/reports.py` (`build`) |

### Results

| Phase (median of 3) | Before | After | Change |
|---|---|---|---|
| Summary (5 GET, 6 sources) | 0.947 s | 0.364 s | 2.6x faster |
| Summary with period (5 GET) | 0.943 s | 0.359 s | 2.6x faster |
| Single reports with period (20 GET) | 0.763 s | 0.734 s | 4% faster |
| **Total** | **2.654 s** | **1.454 s** | **1.8x faster** |

| Isolated function timing (best of 7) | Before | After | Change |
|---|---|---|---|
| `within()`: period filter over all 42,000 records | 13.9 ms | 9.7 ms | 1.4x faster |
| `build()`: activity figures, 20,000 events | 16.6 ms | 10.6 ms | 1.6x faster |
| `build()`: other 5 sources, code unchanged (control) | 5.9 ms | 5.7 ms | no change |

**Notes on these results.**
- Optimisations 2 and 3 are real but small: together about 10 ms over all six sources, less for one source. Each single report still waits 20 ms for its upstream and spends about 4.6 ms parsing its JSON. So single reports improved by only 4% end to end. The large gain is the summary's, from optimisation 1.
- Under line_profiler, the `nlargest` line costs about the same as the sort it replaced. The activity gain comes from dropping the sort of all timestamps.
- With threads running at the same time, cProfile charges time spent waiting on other threads to whichever function was running. That is why `build` and `group` look slower in `after/cprofile.txt`, while the isolated timings above, taken in one thread, show they are not.

**Cost.**
- A summary now opens up to six upstream connections at once.
- The gain depends on real network latency. On a single Docker host, latency is lower than the 20 ms simulated here, so the improvement there will be smaller.
- Failed sources are still reported separately as unavailable, exactly as before.

## Correctness checks

- **Test suites** pass before and after. Before: 95 (Audit Logging), 79 (Playbooks), 73 (Reports), and 318 from the repository root.
- **New tests.** Reports gained 12 tests that check the new `record_time` against `parse_time` on every kind of timestamp: bare dates, no offset, `Z`, other offsets, non-string values and unreadable values. Reports now has 85 tests, and 330 pass from the repository root.
- **Identical responses.**
  - The before code (commit `868d9a6`) and the after code each served 48 GET requests over the same seeded data, 25.7 MB in total. These covered every listing, search, history, detail and report variant, plus 404s.
  - Status codes, content types and JSON bodies were identical in every case. Audit Logging and Playbooks responses were byte-for-byte identical.
  - Reports were compared without the `generated_at` time stamp, which differs on every request.

## Limitations

- **One machine, one session.** Absolute times will differ elsewhere; the before/after ratios are what this compares.
- **Noise.** Phases shorter than about 0.3 s vary by up to ±15% between runs. Changes of that size on unchanged code are noise.
- **In-process client.** The workload uses the in-process `TestClient`, not a network socket. Uvicorn and real network costs are not included. For Reports, upstream latency is simulated as a fixed 20 ms.
- **SQLite durability settings.** Write phases are dominated by SQLite opening a connection and committing for each request. That connection handling is in the shared `joey.common.db()`, owned by Joey Saade, so it was measured but not changed.
- **Coverage.** The workloads cover the hot paths: 47–56% of each service module, including setup lines. Error branches are covered by the test suites instead: 99%, 100% and 96% with the new code. The only Reports lines the suite misses are the client-creation lock in `http_get`, because the tests replace that function.
- **Memory figures.** These are process RSS samples, so memory freed in one phase can be reused in the next. Use them for comparison only.

## Files

Per service (`audit-logs/`, `playbooks/`, `reports/`), each in a `before/` and an `after/` folder:

| File | Content |
|---|---|
| `summary.txt` | Command, environment, workload, timing (median/min/max), isolated timings, memory per phase, coverage |
| `cprofile.prof`, `cprofile.txt` | Raw cProfile data, plus top functions by internal and cumulative time and the service functions alone |
| `line-profile.txt` | line_profiler report of the service functions |
| `memory.txt` | memory_profiler RSS per phase and line-by-line memory of the heaviest request |
| `coverage.txt` | coverage.py over the workload and pytest-cov over the suite |
| `query-plans.txt` | SQLite query plans (Audit Logging, Playbooks) |
| `results.json` | The numbers used by `--compare` |

`comparison-before-vs-after.txt` in each service folder holds the before/after tables.
