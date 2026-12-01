"""Karl Khouri | Security Audit Logging | Sprint II enhancement: read-cache measurements.

Uses the requirement 4 audit-log workload data (20,000 seeded entries, fixed random seed) and the real FastAPI app
through Starlette's TestClient. For every cached read it times:

  disabled  the cache switched off (AUDIT_CACHE_MAX_ENTRIES=0): the uncached code path
  miss      the cache on but empty: the query plus storing the encoded response
  hit       the same request again: served from the cache

It then replays a mixed read/write sequence with the cache on and off, and times inserts with and without the
version triggers to show what the invalidation costs writes.

Run from this folder:  python cache_benchmark.py
Writes docs/evidence/sprint2/karl/caching/benchmark.txt and results.json.
"""
import json
import os
import platform
import random
import statistics
import sys
import time
from importlib.metadata import version
from pathlib import Path

import workloads  # noqa: E402  (sets the secrets, steady CPU mode and sys.path)
from workloads import AuditLogging, db, expect, fresh_database

OUT = workloads.REPO / "docs" / "evidence" / "sprint2" / "karl" / "caching"
COLD_REPEATS = 7    # each one starts from an empty cache
HIT_REPEATS = 50
MIXED_REQUESTS = 400
MIXED_WRITE_SHARE = 0.05
INSERTS = 300


def median_ms(samples):
    return round(statistics.median(samples) * 1000, 3)


def timed(call):
    start = time.perf_counter()
    response = call()
    return time.perf_counter() - start, response


class Bench:
    def __init__(self):
        self.work = AuditLogging()
        self.work.setup()
        self.audit = self.work.app
        self.client = self.work.client
        self.admin = self.work.admin["headers"]
        self.reads = {"full listing": "/logs"}
        self.reads.update({f"search {query}": f"/logs/search{query}" for query in AuditLogging.SEARCHES})
        self.reads["user history (actor 7)"] = "/logs/user/7"

    def get(self, path):
        return expect(self.client.get(f"{self.audit.PREFIX}{path}", headers=self.admin), 200)

    def cache(self, entries):
        os.environ["AUDIT_CACHE_MAX_ENTRIES"] = str(entries)
        self.audit.reset_cache()

    def per_read(self):
        rows = []
        for label, path in self.reads.items():
            self.cache(0)
            disabled = [timed(lambda: self.get(path))[0] for _ in range(COLD_REPEATS)]
            self.cache(256)
            misses = []
            for _ in range(COLD_REPEATS):
                self.audit.reset_cache()
                seconds, response = timed(lambda: self.get(path))
                assert response.headers["X-Cache"] == "MISS"
                misses.append(seconds)
            body = response.content
            hits = []
            for _ in range(HIT_REPEATS):
                seconds, response = timed(lambda: self.get(path))
                assert response.headers["X-Cache"] == "HIT" and response.content == body
                hits.append(seconds)
            rows.append({"read": label, "rows": len(json.loads(body)), "bytes": len(body), "disabled_ms": median_ms(disabled),
                         "miss_ms": median_ms(misses), "hit_ms": median_ms(hits),
                         "speedup": round(statistics.median(disabled) / statistics.median(hits), 1)})
        return rows

    def invalidation(self):
        """A read, a hit, then an insert: the next read must miss and include the new entry, then hit again."""
        self.cache(256)
        steps = []
        def read(note):
            seconds, response = timed(lambda: self.get("/logs/search?action=login_failed"))
            steps.append({"step": note, "x_cache": response.headers["X-Cache"], "rows": len(response.json()), "ms": round(seconds * 1000, 3)})
        read("first read")
        read("same read again")
        body = {"event_id": "bench-invalidate", "action": "login_failed", "related_service": "users", "severity": "Warning", "actor_label": "bench"}
        expect(self.client.post(f"{self.audit.PREFIX}/logs", json=body, headers=self.work.service), 201)
        read("after one new login_failed event")
        read("same read again")
        return steps, self.audit.read_cache().stats()

    def mixed(self, entries, seed):
        """The same random sequence of reads (8 kinds) and service inserts, with the cache on or off."""
        self.cache(entries)
        rng = random.Random(seed)
        paths = list(self.reads.values())
        start = time.perf_counter()
        for i in range(MIXED_REQUESTS):
            if rng.random() < MIXED_WRITE_SHARE:
                body = {"event_id": f"mixed-{entries}-{i}", "action": rng.choice(workloads.AUDIT_ACTIONS), "related_service": "users", "actor_label": "bench"}
                expect(self.client.post(f"{self.audit.PREFIX}/logs", json=body, headers=self.work.service), 201)
            else:
                self.get(rng.choice(paths))
        return round(time.perf_counter() - start, 3), self.audit.read_cache().stats()

    def insert_cost(self):
        """Service-key inserts with the version triggers, then with them dropped (on a copy of the same data)."""
        results = {}
        for run, label in enumerate(("with version triggers", "without version triggers")):
            if label.startswith("without"):
                with db() as conn:
                    for kind in ("insert", "delete", "update"):
                        conn.execute(f"DROP TRIGGER audit_logs_version_{kind}")
            samples = []
            for i in range(INSERTS):
                body = {"event_id": f"cost-{run}-{i}", "action": "login_failed", "related_service": "users", "actor_label": "bench"}
                seconds, _ = timed(lambda: expect(self.client.post(f"{self.audit.PREFIX}/logs", json=body, headers=self.work.service), 201))
                samples.append(seconds)
            results[label] = median_ms(samples)
        return results


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with fresh_database():
        bench = Bench()
        try:
            reads = bench.per_read()
            steps, after_invalidation = bench.invalidation()
            mixed_off, _ = bench.mixed(0, workloads.SEED)
            mixed_on, mixed_stats = bench.mixed(256, workloads.SEED)
            inserts = bench.insert_cost()
        finally:
            bench.work.teardown()

    env = [f"Machine:  {platform.platform()}, {platform.processor() or platform.machine()}, {os.cpu_count()} logical CPUs",
           f"Python:   {sys.version.split()[0]}; FastAPI {version('fastapi')}, Starlette {version('starlette')}, SQLite {__import__('sqlite3').sqlite_version}",
           f"CPU mode: {workloads.CPU_MODE}",
           f"Data:     {AuditLogging.seeded_rows:,} seeded entries (requirement 4 workload, seed {workloads.SEED}), fresh SQLite file",
           "Client:   FastAPI app in-process through Starlette's TestClient (routing, token check, SQLite and JSON included)"]
    lines = ["Karl Khouri | Security Audit Logging | Sprint II enhancement: read cache", "", *env, "",
             f"1. Per read (median ms; disabled and miss: {COLD_REPEATS} runs from an empty cache; hit: {HIT_REPEATS} runs)", ""]
    width = max(len(r["read"]) for r in reads)
    lines.append(f"{'Read':<{width}}  {'Rows':>6}  {'Bytes':>9}  {'Disabled':>9}  {'Miss':>9}  {'Hit':>7}  {'Disabled/Hit':>12}")
    for r in reads:
        lines.append(f"{r['read']:<{width}}  {r['rows']:>6,}  {r['bytes']:>9,}  {r['disabled_ms']:>9.3f}  {r['miss_ms']:>9.3f}  {r['hit_ms']:>7.3f}  {r['speedup']:>11.1f}x")
    lines += ["", "2. Invalidation after an insert", ""]
    lines += [f"{s['step']:<34} X-Cache: {s['x_cache']:<4}  rows: {s['rows']:>5,}  {s['ms']:>8.3f} ms" for s in steps]
    lines.append(f"Counters: hits {after_invalidation['hits']}, misses {after_invalidation['misses']}, invalidations {after_invalidation['invalidations']}")
    lines += ["", f"3. Mixed sequence: {MIXED_REQUESTS} requests, about {MIXED_WRITE_SHARE:.0%} service inserts, reads spread over the 8 reads above (same seed both runs)", "",
              f"Cache off: {mixed_off:.3f} s",
              f"Cache on:  {mixed_on:.3f} s  ({mixed_off / mixed_on:.1f}x faster), hits {mixed_stats['hits']}, misses {mixed_stats['misses']}, "
              f"hit ratio {mixed_stats['hit_ratio']}, invalidations {mixed_stats['invalidations']}",
              "", f"4. Insert cost of the version triggers (median of {INSERTS} service-key POSTs)", ""]
    lines += [f"{label:<26} {ms:.3f} ms" for label, ms in inserts.items()]
    (OUT / "benchmark.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "results.json").write_text(json.dumps({"environment": env, "reads": reads, "invalidation": steps, "mixed": {
        "requests": MIXED_REQUESTS, "write_share": MIXED_WRITE_SHARE, "cache_off_s": mixed_off, "cache_on_s": mixed_on, "stats": mixed_stats},
        "insert_ms": inserts}, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
