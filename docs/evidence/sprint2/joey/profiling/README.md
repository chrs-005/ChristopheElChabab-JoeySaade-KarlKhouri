# Joey Saade: Sprint II requirement 4, profiling and optimisation

Measurements for Joey Saade's three services: Users and Identity Management, Asset Management, and Notification and Alert Management.

Each service was profiled with a fixed, repeatable workload. Three optimisations were chosen from those profiles and implemented, and then the identical workload and procedure were run again. Every number below comes from the files in this folder. Gains are stated as measured, including the small ones and one regression.

## Environment

| Item | Value |
|---|---|
| Machine | Windows 11 (10.0.26300), 8 logical CPUs as reported by Python, on mains power; harness process at high priority |
| Python | 3.12.6 (repository `.venv`) |
| Service stack | FastAPI 0.122.0, Pydantic 2.9.2, SQLite (Python's built-in `sqlite3`) |
| Profiling tools | line_profiler 5.1.0, memory-profiler 0.61.0 (psutil 7.2.2), coverage 7.18.0, pytest-cov 7.1.0, cProfile (standard library). The same pinned versions as Karl Khouri's harness |
| Before code | commit `c4256d8` (all three enhancements in place), exported read-only with `git archive` |
| After code | the same code plus the changes below |
| Recorded | 1 December 2026 |

## Procedure

The harness is in [`joey/services/profiling/`](../../../../../joey/services/profiling/). `workloads.py` defines one workload per service, and `run_profile.py` runs each tool on it. The layout follows Karl Khouri's `karl/services/profiling/`.

- **Workload.** Each run starts from a fresh SQLite file seeded with the fixed seed 2026, so every run processes the same rows. The real FastAPI app runs in-process through Starlette's `TestClient`, so every request goes through routing, validation, the token check, the Users rate limiter, SQLite and JSON encoding. Outbox delivery and the notification provider are switched off, as in the test suites.
- **One clean run per tool**, so one profiler's overhead never ends up in another's numbers:
  1. timing: 3 runs with no profiler attached, median per phase (min and max are in `summary.txt`);
  2. SQL: `EXPLAIN QUERY PLAN` and the best of 7 timings of each service's main statements (`query-plans.txt`);
  3. cProfile (`cprofile.prof`, `cprofile.txt`);
  4. line_profiler of the service functions (`line-profile.txt`);
  5. memory_profiler sampling the process RSS during each phase (`memory.txt`);
  6. coverage.py over the workload, plus pytest-cov over the service's suite (`coverage.txt`).
- **Same procedure before and after.** `--commit c4256d8` profiles the original code from a temporary `git archive` export. Before and after use the identical harness, workload and machine, and nothing in the repository was checked out or stashed.

```powershell
python -m pip install line_profiler==5.1.0 memory-profiler==0.61.0 psutil==7.2.2 coverage==7.18.0 pytest-cov==7.1.0
python joey\services\profiling\run_profile.py users --label before --commit c4256d8
python joey\services\profiling\run_profile.py users --label after
python joey\services\profiling\run_profile.py users --compare before after
```

The same commands work for `assets` and `notifications`.

## What the baseline showed

The same three costs appear in all three cProfile reports (`*/before/cprofile.txt`):

| Cost | Users | Assets | Notifications |
|---|---|---|---|
| `jsonable_encoder`, cumulative | 29.5 s (1.15 M calls) | 61.9 s (2.5 M calls) | 2.9 s |
| `sqlite3.connect` | 8.1 s for 1,480 connections | 4.0 s for 1,880 | 5.0 s for 2,000 |
| `execute` | 6.3 s | 5.7 s | 5.3 s |
| total profiled time | 77.9 s | 95.8 s | 44.7 s |

- **Encoding.** FastAPI runs every returned list through `jsonable_encoder`, which inspects each value of each row, even though the rows from SQLite are already plain strings, numbers and None. For the list endpoints this is the largest single cost.
- **Connections.** `db()` opened a new SQLite connection for every unit of work. A Users request opened three: rate limiter, token check and route. That is about 4-5 ms per connection on this machine.
- **Full table scans.** The asset history, the asset searches and the per-user notification lookups had no index (`SCAN asset_history`, `SCAN assets`, `SCAN notifications`): 3-26 ms per query on the seeded data.

The 10.3 s in `pbkdf2_hmac` (10 logins, about 1 s each under cProfile) is the deliberately slow password hashing, 260,000 rounds. It is a security property and was not reduced.

## Optimisations

1. **Reuse one SQLite connection per worker thread** (all three services). `joey.common.db(reuse=True)` keeps one open connection per thread, and a new `current_user_reused` does the same for the token check. Transaction boundaries are unchanged: commit on success, roll back on error. A connection that fails with a SQLite error is closed and replaced, and changing `DATABASE_PATH` switches to a new connection. The shared default `db()` is unchanged, because Karl Khouri's and Christophe El Chabab's services use it too and their own measurements were made against it. Tests check reuse, rollback, replacement after an error, the path switch, and that the default still opens a fresh connection each time.
2. **Indexes for the lookups that were full scans** (Assets, Notifications), in `joey/schema.sql`: `asset_history(original_asset_id, id)`, `assets(type, criticality)`, `assets(department)`, `assets(ip_address)` and `notifications(user_id, status, id)`. The tables are Joey's own. Karl Khouri's Reports does not benefit from them: it reads the full Users and Assets lists and filters by date itself, so only optimisations 1 and 3 can speed up its calls.
3. **Return list answers as JSON directly** (all three services). `list_users`, `list_assets`, `search_assets`, the asset history, the per-user notification list and notification search return a `JSONResponse` of the rows, so FastAPI skips `jsonable_encoder` for data that is already JSON. The output is byte-for-byte the same JSON, and the existing API tests check the bodies. `list_users` also selects only the public columns, so the password hash is no longer read and then dropped in Python.

## Results (median of 3 runs; `comparison-before-vs-after.txt` in each folder)

| Service | Phase | Before (s) | After (s) | Speed-up |
|---|---|---|---|---|
| Users | list all users ×30 | 10.144 | 1.836 | 5.5x |
| | get user by username ×300 | 14.759 | 5.135 | 2.9x |
| | update profile ×150 | 11.235 | 4.110 | 2.7x |
| | login by e-mail ×10 | 7.982 | 4.264 | 1.9x |
| | **total** | **44.120** | **15.347** | **2.9x** |
| Assets | list all assets ×10 | 9.670 | 1.224 | 7.9x |
| | search by filters ×180 | 14.874 | 2.756 | 5.4x |
| | asset history ×300 | 10.818 | 2.081 | 5.2x |
| | get asset ×300 | 5.610 | 2.007 | 2.8x |
| | create asset ×150 | 7.390 | 2.975 | 2.5x |
| | **total** | **48.361** | **11.043** | **4.4x** |
| Notifications | list for one user ×300 | 13.922 | 2.433 | 5.7x |
| | search by user and status ×200 | 9.018 | 1.454 | 6.2x |
| | service delivery with dedup ×400 | 6.926 | 4.571 | 1.5x |
| | mark as read ×300 | 8.461 | 5.243 | 1.6x |
| | **total** | **38.328** | **13.701** | **2.8x** |

SQL alone (best of 7):

| Statement | Before | After | Plan after |
|---|---|---|---|
| history of one asset | 3.313 ms | 0.190 ms (17.4x) | `SEARCH asset_history USING INDEX asset_history_asset` |
| assets by type and criticality | 4.019 ms | 1.441 ms (2.8x) | `SEARCH assets USING INDEX assets_type_criticality` |
| assets by department | 8.305 ms | 4.401 ms (1.9x) | `SEARCH assets USING INDEX assets_department` (one department is about 1/8 of the table, so a small gain) |
| assets by IP address | 1.680 ms | 0.189 ms (8.9x) | `SEARCH assets USING INDEX assets_ip_address` |
| notifications of one user | 23.155 ms | 0.389 ms (59.5x) | `SEARCH notifications USING INDEX notifications_user` + a small sort for `ORDER BY id DESC` |
| notifications by user and status | 25.930 ms | 0.297 ms (87.3x) | `SEARCH notifications USING INDEX notifications_user (user_id=? AND status=?)` |
| login lookup, token check, dedup by `event_id` | 0.26 / 0.24 / 0.18 ms | 0.18 / 0.15 / 0.17 ms | unchanged plans: these already used indexes, and the differences are noise |

**Where the time went.**
- Phases dominated by encoding or scans gained the most: listing 5.5-7.9x; history, search and per-user notifications 5-6x.
- Single-row reads and writes gained 1.5-2.9x, almost entirely from not opening two or three connections per request.
- Login improved only 1.9x, because its remaining time is the intentional password hashing.

**Memory: a regression in absolute terms.** The peak RSS per phase is higher after the change: Users 59-78 to 79-83 MiB, Assets 80-94 to 121-132 MiB, Notifications 67-68 to 73-79 MiB. The growth during each phase is about the same or lower (listing users grew 13.8 MiB before and 3.4 MiB after; listing assets 17.0 and 17.2 MiB); it is the starting level that is higher. The memory step runs after the timing, cProfile and line_profiler runs in the same process. With optimisation 1, worker threads from those earlier runs still hold their reused connections and SQLite page caches, which the original code closed after every query. In a running service this is a fixed cost of one connection per worker thread (bounded by the thread pool), and it is the trade made for removing three connection opens per request.

**Coverage.** The workload runs 28-29% of each service module, the endpoints being measured. The test suites cover `users.py` and `ratelimit.py` 100%, `assets.py` 100%, `health.py` 92%, `notifications.py` 96% and `providers.py` 94%; per-module figures are in `*/after/coverage.txt`.

## Screenshots

| File | Caption | What it shows |
|---|---|---|
| `users-4-before-cprofile.png` | Joey Saade \| Users and Identity Management \| Requirement 4: Profiling \| cProfile hotspots of the original code | `jsonable_encoder` 12.2 s own and 29.5 s cumulative over 1.15 M calls, 1,480 `sqlite3.connect` calls (8.1 s), commits 5.7 s; `pbkdf2_hmac` 10.3 s is the intentional password hashing |
| `users-4-compare.png` | Joey Saade \| Users and Identity Management \| Requirement 4: Profiling \| before vs after | 2.9x overall (44.1 to 15.3 s); listing 5.5x; unchanged query plans; memory peaks |
| `assets-4-before-cprofile.png` | Joey Saade \| Asset Management \| Requirement 4: Profiling \| cProfile hotspots of the original code | `jsonable_encoder` 25.8 s own and 61.9 s cumulative over 2.5 M calls; connections and queries |
| `assets-4-compare.png` | Joey Saade \| Asset Management \| Requirement 4: Profiling \| before vs after and query plans | 4.4x overall (48.4 to 11.0 s); history 17.4x and IP search 8.9x in SQL, `SCAN` replaced by `SEARCH ... USING INDEX` |
| `notifications-4-before-cprofile.png` | Joey Saade \| Notification and Alert Management \| Requirement 4: Profiling \| cProfile hotspots of the original code | 2,000 connections (5.0 s), `execute` 5.3 s (the per-user scans), commits 2.4 s |
| `notifications-4-compare.png` | Joey Saade \| Notification and Alert Management \| Requirement 4: Profiling \| before vs after and query plans | 2.8x overall (38.3 to 13.7 s); the per-user lookups 59.5x and 87.3x faster in SQL; deduplication unchanged (already indexed) |
