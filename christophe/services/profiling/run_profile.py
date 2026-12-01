import argparse
import cProfile
from contextlib import closing
import importlib
from importlib.metadata import version
import io
import json
import os
from pathlib import Path
import platform
import pstats
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import tarfile
import time

ROOT = Path(__file__).resolve().parents[3]
CODE = ROOT
MEASURED_COMMIT = None
sys.path.insert(0, str(ROOT))
OUTPUT = ROOT / 'docs/evidence/sprint2/christophe/profiling'
ROWS = 30000
REQUESTS = 100


def seed(service):
    from christophe.common import init_db
    from joey.common import db
    init_db()
    stamp = '2026-11-01T12:00:00+00:00'
    with db() as conn:
        for id, role in [(1, 'Security Administrator'), (2, 'Security Analyst'), (4, 'Regular Employee'), (5, 'Security Analyst')]:
            conn.execute('INSERT INTO users(id,full_name,username,email,password_hash,department,role,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                         (id, 'Christophe ElChabab benchmark', f'user{id}', f'user{id}@example.test', 'unused', 'SOC', role, 'Active', stamp))
        conn.execute("INSERT INTO assets(id,name,type,ip_address,department,owner_id,location,criticality,status,created_at,updated_at) VALUES(1,'Gateway','Server','192.0.2.1','SOC',1,'Lab','High','Active',?,?)", (stamp, stamp))
        if service == 'threats':
            conn.executemany('INSERT INTO threats(type,value,description,severity,source,created_at,updated_at) VALUES(?,?,?,?,?,?,?)',
                (('Domain', f'indicator-{i}.example.test', 'Benchmark indicator', 'High' if i % 4 == 0 else 'Low', f'Feed {i % 101}', stamp, stamp) for i in range(ROWS)))
        elif service == 'vulnerabilities':
            conn.executemany('INSERT INTO vulnerabilities(title,description,cve_id,cvss_score,severity,asset_id,source,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
                (('Finding', 'Benchmark finding', f'CVE-2026-{i % 300:04d}', 8.1, 'High', 1, 'Scanner', stamp, stamp) for i in range(ROWS)))
        else:
            conn.executemany('INSERT INTO incidents(title,description,category,severity,reporter_id,asset_id,assigned_to,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
                (('Incident', 'Benchmark incident', 'Phishing', 'High', 4, 1, 2 if i % 101 == 0 else 5, stamp, stamp) for i in range(ROWS)))


def profile(service, label):
    out = OUTPUT / service / label
    if (out / 'results.json').exists():
        raise SystemExit(f'{out} already exists; preserve the recorded measurements.')
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='christophe-profile-') as temp:
        os.environ.update(DATABASE_PATH=str(Path(temp) / 'profile.db'),
            AUTH_SECRET='test-auth-secret-with-at-least-32-characters',
            SERVICE_AUTH_SECRET='test-service-secret-with-at-least-32-characters')
        module = importlib.import_module('christophe.' + service)
        common = importlib.import_module('christophe.common')
        seed(service)
        admin = {'id': 1, 'role': common.ADMIN, 'username': 'benchmark'}
        if service == 'threats':
            query = lambda: module.search_threats(type=None, value=None, severity='High', source='Feed 3', actor=admin)
            sql, args = "SELECT * FROM threats WHERE severity=? AND source=? ORDER BY id", ('High', 'Feed 3')
        elif service == 'vulnerabilities':
            query = lambda: module.search_vulnerabilities(cve_id='CVE-2026-0102', severity=None, asset_id=None, status=None, actor=admin)
            sql, args = 'SELECT * FROM vulnerabilities WHERE cve_id=? ORDER BY id', ('CVE-2026-0102',)
        else:
            query = lambda: module.list_incidents(actor={'id': 2, 'role': common.ANALYST})
            sql, args = 'SELECT * FROM incidents WHERE assigned_to=? ORDER BY id', (2,)

        def work():
            total = 0
            for _ in range(REQUESTS):
                total += len(query())
            return total

        timings = []
        for _ in range(3):
            start = time.perf_counter()
            count = work()
            timings.append(time.perf_counter() - start)
        profiler = cProfile.Profile()
        profiler.runcall(work)
        profiler.dump_stats(str(out / 'cprofile.prof'))
        text = io.StringIO()
        pstats.Stats(profiler, stream=text).sort_stats('cumulative').print_stats(35)
        (out / 'cprofile.txt').write_text(text.getvalue(), encoding='utf-8')
        from line_profiler import LineProfiler
        lines = LineProfiler(query, work, common.filter_records)
        target = module.list_incidents if service == 'incidents' else getattr(module, 'search_' + service)
        lines.add_function(target)
        lines.runcall(work)
        text = io.StringIO()
        lines.print_stats(stream=text)
        (out / 'line-profile.txt').write_text(text.getvalue(), encoding='utf-8')
        from memory_profiler import memory_usage
        baseline = memory_usage(-1, interval=0.01, timeout=0.05, max_usage=True)
        peak = memory_usage((work, (), {}), interval=0.01, max_usage=True, max_iterations=1)
        memory = f'Process RSS before workload: {baseline:.3f} MiB\nPeak workload RSS: {peak:.3f} MiB\nSampling interval: 0.01 seconds; child process memory excluded.\n'
        (out / 'memory.txt').write_text(memory, encoding='utf-8')
        with closing(sqlite3.connect(os.environ['DATABASE_PATH'])) as conn:
            plan = conn.execute('EXPLAIN QUERY PLAN ' + sql, args).fetchall()
        (out / 'query-plan.txt').write_text(sql + '\n' + repr(args) + '\n' + repr(plan) + '\n', encoding='utf-8')
    suite = CODE / 'christophe/services' / service / 'tests'
    data = out / 'coverage.db'
    command = [sys.executable, '-m', 'coverage', 'run', f'--data-file={data}', f'--source=christophe.{service}', '-m', 'pytest', str(suite), '-q']
    result = subprocess.run(command, cwd=CODE, capture_output=True, text=True)
    report = subprocess.run([sys.executable, '-m', 'coverage', 'report', f'--data-file={data}', '-m'], cwd=CODE, capture_output=True, text=True)
    (out / 'coverage.txt').write_text(result.stdout + result.stderr + report.stdout + report.stderr, encoding='utf-8')
    if result.returncode or report.returncode:
        raise SystemExit('Coverage/test run failed: inspect coverage.txt')
    commit = MEASURED_COMMIT or subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    values = dict(owner='Christophe ElChabab', service=service, label=label, commit=commit,
        rows=ROWS, queries=REQUESTS, result_rows=count, seconds=timings, median_seconds=statistics.median(timings),
        rss_before_mib=baseline, peak_rss_mib=peak, python=sys.version, platform=platform.platform(),
        tools={name: version(name) for name in ('line_profiler', 'memory-profiler', 'coverage', 'pytest', 'fastapi')})
    (out / 'results.json').write_text(json.dumps(values, indent=2), encoding='utf-8')
    summary = (f'Christophe ElChabab | {service} | Requirement 4 | {label}\n'
        f'Commit: {commit}\nRows: {ROWS}; identical deterministic seed; queries: {REQUESTS}; three unprofiled runs.\n'
        f'Actual service search/list functions called directly with a controlled actor and real SQLite.\n'
        f'HTTP, token decoding and outbox delivery are excluded from this workload; covered separately by pytest.\n'
        f'Returned row total: {count}\nTimes: {timings}\nMedian: {statistics.median(timings):.6f} s\n'
        f'{memory}Query plan: {plan}\nPython: {sys.version.split()[0]} | {platform.platform()}\n'
        'Memory samples can miss short peaks; profiler overhead is excluded from the timing comparison.\n'
        'See cprofile.txt, line-profile.txt, memory.txt, coverage.txt and results.json.\n')
    (out / 'summary.txt').write_text(summary, encoding='utf-8')
    print(summary)


def main():
    global CODE, MEASURED_COMMIT
    parser = argparse.ArgumentParser()
    parser.add_argument('service', choices=('threats', 'vulnerabilities', 'incidents'))
    parser.add_argument('--label', default='before')
    parser.add_argument('--commit', help='Replay a measured revision from a temporary Git export')
    parser.add_argument('--compare', action='store_true')
    args = parser.parse_args()
    import re
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,49}', args.label):
        parser.error('Use a short lowercase label without path separators')
    if args.compare:
        folder = OUTPUT / args.service
        a, b = (json.loads((folder / label / 'results.json').read_text()) for label in ('before', 'after'))
        assert (a['rows'], a['queries'], a['result_rows']) == (b['rows'], b['queries'], b['result_rows'])
        text = (f'Christophe ElChabab | {args.service} | Requirement 4 | before/after\n'
            f'Median seconds: {a["median_seconds"]:.6f} -> {b["median_seconds"]:.6f}\n'
            f'Ratio before/after: {a["median_seconds"] / b["median_seconds"]:.3f}\n'
            f'Peak RSS MiB: {a["peak_rss_mib"]:.3f} -> {b["peak_rss_mib"]:.3f}\n'
            'Same workload and row count; use the coverage and profiler outputs alongside these timings.\n')
        (folder / 'comparison.txt').write_text(text, encoding='utf-8')
        print(text)
    elif args.commit:
        MEASURED_COMMIT = subprocess.check_output(['git', 'rev-parse', args.commit + '^{commit}'], cwd=ROOT, text=True).strip()
        archive = subprocess.check_output(['git', 'archive', MEASURED_COMMIT, 'joey', 'karl', 'christophe'], cwd=ROOT)
        with tempfile.TemporaryDirectory(prefix='christophe-profile-source-') as folder:
            CODE = Path(folder)
            with tarfile.open(fileobj=io.BytesIO(archive)) as files:
                files.extractall(CODE, filter='data')
            sys.path.insert(0, str(CODE))
            profile(args.service, args.label)
    else:
        profile(args.service, args.label)


if __name__ == '__main__':
    main()
