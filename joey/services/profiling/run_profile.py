"""Profile one of Joey Saade's services with a repeatable workload (Sprint II, requirement 4).

    python run_profile.py <users|assets|notifications> --label before --commit <sha>
    python run_profile.py <users|assets|notifications> --label after
    python run_profile.py <users|assets|notifications> --compare before after

--commit profiles an earlier commit, exported read-only with `git archive` into a temporary folder, so the "before"
code goes through exactly this harness. Nothing in the repository is checked out, stashed or changed.

Every measurement starts from a fresh database seeded from the same seed, and each tool gets its own run, so one
profiler's overhead never leaks into another's numbers:

1. timing          REPEATS clean runs, wall-clock seconds per phase (median, min, max), no profiler attached
2. query plans     EXPLAIN QUERY PLAN and best-of-7 time of the service's main SQL statements
3. cProfile        one run, function call counts and times (cprofile.prof, cprofile.txt)
4. line_profiler   one run, line-by-line times of the functions listed in workloads.py
5. memory          memory_profiler.memory_usage of the process during each phase (peak and growth, MiB)
6. coverage        coverage.py over the workload (which service lines ran), and pytest-cov over the service's suite

Results go to docs/evidence/sprint2/joey/profiling/<service>/<label>/.
"""
import argparse
import cProfile
import io
import json
import os
import platform
import pstats
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUTPUT = REPO / "docs" / "evidence" / "sprint2" / "joey" / "profiling"
REPEATS = 3
TOOLS = ("fastapi", "starlette", "pydantic", "line_profiler", "memory-profiler", "psutil", "coverage", "pytest", "pytest-cov")


def export(commit, folder):
    archive = subprocess.run(["git", "archive", "--format=tar", commit, "joey"], cwd=REPO, check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(folder, filter="data")


def run(service, hook=None):
    with workloads.fresh_database():
        work = service()
        work.setup()
        try:
            return {name: (hook(name, fn) if hook else fn()) for name, fn in work.phases()}
        finally:
            work.teardown()


def timed(_, fn):
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


def measure_timing(service):
    runs = [run(service, timed) for _ in range(REPEATS)]
    return {phase: {"median": statistics.median(r[phase] for r in runs), "min": min(r[phase] for r in runs), "max": max(r[phase] for r in runs)} for phase in runs[0]}


def measure_queries(service):
    results = {}
    with workloads.fresh_database():
        work = service()
        work.setup()
        try:
            with workloads.connect() as conn:
                for label, (sql, args) in work.queries.items():
                    plan = [row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, args)]
                    best = min(_once(conn, sql, args) for _ in range(7))
                    results[label] = {"sql": sql, "plan": plan, "best_ms": round(best * 1000, 3)}
        finally:
            work.teardown()
    return results


def _once(conn, sql, args):
    start = time.perf_counter()
    conn.execute(sql, args).fetchall()
    return time.perf_counter() - start


def measure_cprofile(service, folder):
    profiler = cProfile.Profile()
    run(service, lambda name, fn: (profiler.enable(), fn(), profiler.disable()))
    profiler.dump_stats(folder / "cprofile.prof")
    text = io.StringIO()
    stats = pstats.Stats(profiler, stream=text).strip_dirs()
    stats.sort_stats("cumulative").print_stats(35)
    text.write("\n\n===== sorted by internal time =====\n")
    stats.sort_stats("tottime").print_stats(25)
    (folder / "cprofile.txt").write_text(text.getvalue(), encoding="utf-8")


def measure_lines(service, folder):
    from line_profiler import LineProfiler
    profiler = LineProfiler()
    for module, name in service.line_targets:
        mod = __import__(module, fromlist=[name])
        target = getattr(mod, name)
        profiler.add_function(getattr(target, "__wrapped__", target))
    run(service, lambda name, fn: (profiler.enable_by_count(), fn(), profiler.disable_by_count()))
    text = io.StringIO()
    profiler.print_stats(stream=text, output_unit=1e-3, stripzeros=True)
    (folder / "line-profile.txt").write_text(text.getvalue(), encoding="utf-8")


def measure_memory(service, folder):
    from memory_profiler import memory_usage
    phases = {}

    def hook(name, fn):
        samples = memory_usage((fn, (), {}), interval=0.01, include_children=False)
        phases[name] = {"start_mib": round(samples[0], 1), "peak_mib": round(max(samples), 1), "growth_mib": round(max(samples) - samples[0], 1)}

    run(service, hook)
    lines = [f"{'phase':<36} {'start MiB':>10} {'peak MiB':>10} {'growth MiB':>11}"]
    lines += [f"{name:<36} {m['start_mib']:>10} {m['peak_mib']:>10} {m['growth_mib']:>11}" for name, m in phases.items()]
    (folder / "memory.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return phases


def measure_coverage(service, folder, code_root):
    import coverage
    cov = coverage.Coverage(source=[str(code_root / "joey")], omit=["*/services/*", "*/tests/*"], data_file=None)
    cov.start()
    run(service)
    cov.stop()
    text = io.StringIO()
    workload_pct = cov.report(file=text, show_missing=False)
    suite = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--cov={code_root / 'joey'}", "--cov-report=term",
                            str(code_root / "joey" / "services" / service.name / "tests")],
                           cwd=code_root, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(code_root)})
    suite_tail = "\n".join(line for line in suite.stdout.splitlines() if "joey" in line and "%" in line or "passed" in line or "TOTAL" in line)
    (folder / "coverage.txt").write_text(f"coverage.py over the workload ({round(workload_pct, 1)}% of all statements in the joey package, including modules this service never imports)\n{text.getvalue()}\n"
                                         f"pytest-cov over the {service.name} suite\n{suite_tail}\n", encoding="utf-8")
    return round(workload_pct, 1)


def environment(label, commit):
    lines = [f"Label:    {label}" + (f" (code from commit {commit})" if commit else " (working tree)"),
             f"Machine:  {platform.platform()}, {os.cpu_count()} logical CPUs",
             f"Python:   {sys.version.split()[0]}",
             "Packages: " + ", ".join(f"{name} {metadata.version(name)}" for name in TOOLS),
             f"CPU mode: {workloads.CPU_MODE}",
             f"Recorded: {time.strftime('%Y-%m-%d %H:%M')}"]
    return "\n".join(lines)


def profile(name, label, commit):
    global workloads
    with tempfile.TemporaryDirectory() as temp:
        code_root = Path(temp) if commit else REPO
        if commit:
            export(commit, code_root)
        os.environ["PROFILE_CODE_ROOT"] = str(code_root)
        sys.path.insert(0, str(HERE))
        import workloads as loaded
        workloads = loaded
        service = workloads.SERVICES[name]
        folder = OUTPUT / name / label
        folder.mkdir(parents=True, exist_ok=True)
        print(f"[{name}/{label}] timing ({REPEATS} runs)", flush=True)
        timing = measure_timing(service)
        print(f"[{name}/{label}] query plans", flush=True)
        queries = measure_queries(service)
        print(f"[{name}/{label}] cProfile", flush=True)
        measure_cprofile(service, folder)
        print(f"[{name}/{label}] line_profiler", flush=True)
        measure_lines(service, folder)
        print(f"[{name}/{label}] memory", flush=True)
        memory = measure_memory(service, folder)
        print(f"[{name}/{label}] coverage", flush=True)
        workload_coverage = measure_coverage(service, folder, code_root)
    total = sum(t["median"] for t in timing.values())
    results = {"service": name, "label": label, "commit": commit, "timing": timing, "total_median_s": total, "queries": queries,
               "memory": memory, "workload_coverage_pct": workload_coverage}
    (folder / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    plans = [f"{label_}\n  SQL:  {q['sql']}\n  plan: {' | '.join(q['plan'])}\n  best of 7: {q['best_ms']} ms" for label_, q in queries.items()]
    (folder / "query-plans.txt").write_text("\n\n".join(plans) + "\n", encoding="utf-8")
    rows = [f"{phase:<36} {t['median']:>9.3f} {t['min']:>9.3f} {t['max']:>9.3f}" for phase, t in timing.items()]
    summary = (f"{environment(label, commit)}\n\nWall-clock seconds per phase, {REPEATS} clean runs (no profiler attached)\n"
               f"{'phase':<36} {'median':>9} {'min':>9} {'max':>9}\n" + "\n".join(rows) + f"\n{'total (sum of medians)':<36} {total:>9.3f}\n\n"
               "SQL (best of 7)\n" + "\n".join(f"  {k:<30} {q['best_ms']:>9} ms   {' | '.join(q['plan'])}" for k, q in queries.items()) +
               "\n\nMemory (process RSS)\n" + "\n".join(f"  {k:<34} peak {m['peak_mib']} MiB, growth {m['growth_mib']} MiB" for k, m in memory.items()) +
               f"\n\nWorkload coverage: {workload_coverage}% of all statements in the joey package (per-module figures in coverage.txt)\n")
    (folder / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)


def compare(name, before, after):
    a = json.loads((OUTPUT / name / before / "results.json").read_text(encoding="utf-8"))
    b = json.loads((OUTPUT / name / after / "results.json").read_text(encoding="utf-8"))
    lines = [f"{name}: {before} (commit {a['commit'] or 'working tree'}) vs {after} (commit {b['commit'] or 'working tree'})", "",
             f"{'phase (median of ' + str(REPEATS) + ' runs)':<38} {before + ' s':>10} {after + ' s':>10} {'speed-up':>9}"]
    for phase, t in a["timing"].items():
        new = b["timing"][phase]["median"]
        lines.append(f"{phase:<38} {t['median']:>10.3f} {new:>10.3f} {t['median'] / new:>8.1f}x")
    lines.append(f"{'total':<38} {a['total_median_s']:>10.3f} {b['total_median_s']:>10.3f} {a['total_median_s'] / b['total_median_s']:>8.1f}x")
    lines += ["", f"{'SQL statement (best of 7)':<38} {before + ' ms':>10} {after + ' ms':>10} {'speed-up':>9}"]
    for label, q in a["queries"].items():
        new = b["queries"][label]["best_ms"]
        lines.append(f"{label:<38} {q['best_ms']:>10.3f} {new:>10.3f} {q['best_ms'] / max(new, 0.001):>8.1f}x")
        lines.append(f"    plan before: {' | '.join(q['plan'])}")
        lines.append(f"    plan after:  {' | '.join(b['queries'][label]['plan'])}")
    lines += ["", f"{'memory peak per phase (MiB)':<38} {before:>10} {after:>10}"]
    for phase, m in a["memory"].items():
        lines.append(f"{phase:<38} {m['peak_mib']:>10} {b['memory'][phase]['peak_mib']:>10}")
    text = "\n".join(lines) + "\n"
    (OUTPUT / name / f"comparison-{before}-vs-{after}.txt").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("service", choices=("users", "assets", "notifications"))
    parser.add_argument("--label")
    parser.add_argument("--commit")
    parser.add_argument("--compare", nargs=2)
    options = parser.parse_args()
    if options.compare:
        compare(options.service, *options.compare)
    else:
        profile(options.service, options.label, options.commit)
