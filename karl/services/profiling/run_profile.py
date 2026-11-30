"""Profile one of Karl Khouri's services with a repeatable workload (Sprint II, requirement 4).

    python run_profile.py <audit-logs|playbooks|reports> --label before --commit 868d9a6
    python run_profile.py <audit-logs|playbooks|reports> --label after
    python run_profile.py <service> --compare before after

--commit profiles the code of an earlier commit, exported read-only with `git archive` into a temporary folder,
so the "before" code goes through exactly the same harness as the current working tree. Nothing in the
repository is checked out, stashed or changed.

Every measurement starts from a fresh database seeded from the same random seed, and each tool gets its own run,
so one profiler's overhead never leaks into another's numbers:

1. timing:        REPEATS clean runs, wall-clock time per phase (median, min, max) with no profiler attached
2. cProfile:      one run, function-level call counts and times (all threads), saved as .prof and text
3. line_profiler: one run, line-by-line times of the service functions named in workloads.py
4. memory:        one run with memory_profiler.memory_usage sampling the process RSS during each phase, plus a
                  line-by-line memory_profiler report of the heaviest request called directly in this thread
5. coverage:      coverage.py over the workload run (which service lines the profile exercised) and pytest-cov
                  over the service's own test suite

Results go to docs/evidence/sprint2/karl/profiling/<service>/<label>/.
"""
import argparse
import cProfile
import io
import json
import os
import platform
import pstats
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from importlib import import_module, metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SERVICE_NAMES = ("audit-logs", "playbooks", "reports")
workloads = None  # imported in main() once the code source is known; it sets the test secrets before the apps import

REPO = HERE.parents[2]
OUTPUT = REPO / "docs" / "evidence" / "sprint2" / "karl" / "profiling"
REPEATS = 3
TOOLS = ("fastapi", "starlette", "pydantic", "httpx", "line_profiler", "memory-profiler", "psutil", "coverage", "pytest", "pytest-cov")


def run_phases(service, hook=None):
    """Fresh database, seed, then each phase once. hook(name, fn) wraps a phase; returns {phase: result}."""
    with workloads.fresh_database():
        service.setup()
        try:
            results = {}
            for name, fn in service.phases():
                results[name] = hook(name, fn) if hook else fn()
            return results
        finally:
            service.teardown()


def timed(_, fn):
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


def environment():
    lines = [f"Machine:  {platform.platform()}, {platform.processor() or platform.machine()}, {os.cpu_count()} logical CPUs"]
    try:
        import psutil
        lines.append(f"Memory:   {psutil.virtual_memory().total / 2**30:.1f} GiB")
    except ImportError:
        pass
    lines.append(f"Python:   {sys.version.split()[0]} ({sys.executable})")
    lines.append("Packages: " + ", ".join(f"{name} {metadata.version(name)}" for name in TOOLS))
    lines.append(f"CPU mode: {workloads.CPU_MODE} (harness process only)")
    if EXPORTED:
        lines.append(f"Code:     commit {EXPORTED}, exported with git archive into a temporary folder (working tree not touched)")
    else:
        try:
            commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
            dirty = subprocess.run(["git", "status", "--porcelain", "--", "karl"], cwd=REPO, capture_output=True, text=True).stdout
            changed = [line[3:] for line in dirty.splitlines() if not line[3:].startswith("karl/services/")]
            lines.append(f"Code:     working tree at commit {commit}" + (f" with uncommitted changes to {', '.join(changed)}" if changed else ", no uncommitted service changes"))
        except OSError:
            pass
    lines.append("Database: SQLite file in a fresh temporary folder for every run (same seed, same rows)")
    return lines


def measure_time(service, out):
    runs = [run_phases(service, timed) for _ in range(REPEATS)]
    phases = list(runs[0])
    rows = {p: [r[p] for r in runs] for p in phases}
    totals = [sum(r.values()) for r in runs]
    table = [f"{'Phase':<40} {'median s':>9} {'min s':>9} {'max s':>9}"]
    for phase in phases:
        table.append(f"{phase:<40} {statistics.median(rows[phase]):>9.3f} {min(rows[phase]):>9.3f} {max(rows[phase]):>9.3f}")
    table.append(f"{'Total':<40} {statistics.median(totals):>9.3f} {min(totals):>9.3f} {max(totals):>9.3f}")
    return {"phases": {p: statistics.median(v) for p, v in rows.items()}, "runs": rows, "total": statistics.median(totals)}, table


def measure_cprofile(service, out):
    profiler = cProfile.Profile()

    def hook(_, fn):
        profiler.enable()
        try:
            fn()
        finally:
            profiler.disable()
    run_phases(service, hook)
    profiler.dump_stats(out / "cprofile.prof")
    text = io.StringIO()
    stats = pstats.Stats(profiler, stream=text).strip_dirs()
    text.write(f"cProfile of the full workload ({service.description}).\nSetup and seeding are not profiled.\n\n")
    text.write("=== Service code (karl/*.py), sorted by cumulative time ===\n")
    pstats.Stats(profiler, stream=text).sort_stats("cumulative").print_stats(r"[\\/]karl[\\/](?!services)", 25)
    text.write("\n=== All functions, top 30 by internal time (tottime) ===\n")
    stats.sort_stats("tottime").print_stats(30)
    text.write("\n=== All functions, top 30 by cumulative time ===\n")
    stats.sort_stats("cumulative").print_stats(30)
    (out / "cprofile.txt").write_text(text.getvalue(), encoding="utf-8")
    total = pstats.Stats(profiler).total_tt
    return {"total_tt": total}


def measure_lines(service, out):
    from line_profiler import LineProfiler
    module = import_module(service.module)
    profiler = LineProfiler()
    for name in service.line_functions:
        profiler.add_function(getattr(module, name))

    def hook(_, fn):
        profiler.enable_by_count()
        try:
            fn()
        finally:
            profiler.disable_by_count()
    run_phases(service, hook)
    text = io.StringIO()
    text.write(f"line_profiler {metadata.version('line_profiler')} over the full workload; functions: {', '.join(service.line_functions)}\n")
    profiler.print_stats(stream=text, output_unit=1e-3, stripzeros=True)
    (out / "line-profile.txt").write_text(text.getvalue(), encoding="utf-8")


def measure_memory(service, out):
    from memory_profiler import LineProfiler as MemoryLines, memory_usage, show_results
    results = {}

    def hook(name, fn):
        baseline = memory_usage(-1, interval=0.01, timeout=0.05, max_usage=True)
        peak = memory_usage((fn, (), {}), interval=0.005, max_usage=True, include_children=False)
        results[name] = (baseline, peak)
        return peak

    with workloads.fresh_database():
        service.setup()
        try:
            for name, fn in service.phases():
                hook(name, fn)
            target = service.memory_target()
            lines = MemoryLines(backend="psutil")
            lines.add_function(getattr(import_module(service.module), target.__name__.replace("_request", "")))
            lines.add_function(target)
            lines.enable_by_count()
            try:
                body_size = target()
            finally:
                lines.disable_by_count()
        finally:
            service.teardown()
    table = [f"{'Phase':<40} {'RSS before MiB':>15} {'peak MiB':>10} {'growth MiB':>11}"]
    for name, (before, peak) in results.items():
        table.append(f"{name:<40} {before:>15.1f} {peak:>10.1f} {peak - before:>11.1f}")
    text = io.StringIO()
    text.write(f"memory_profiler {metadata.version('memory-profiler')} (psutil backend). Process RSS sampled every 5 ms during each phase.\n\n")
    text.write("\n".join(table))
    text.write(f"\n\nLine-by-line memory of one {target.__name__.replace('_request', '')} request called directly in this thread "
               f"(response body {body_size:,} bytes):\n")
    show_results(lines, stream=text)
    (out / "memory.txt").write_text(text.getvalue(), encoding="utf-8")
    return {name: peak - before for name, (before, peak) in results.items()}, table


def measure_coverage(service, out):
    import coverage
    module_file = import_module(service.module).__file__
    cov = coverage.Coverage(include=[module_file], data_file=None)
    cov.start()
    run_phases(service)
    cov.stop()
    text = io.StringIO()
    percent = cov.report(file=text, show_missing=True)
    folder = workloads.CODE / "karl" / "services" / service.name  # the suite of the code being profiled
    suite = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider", f"--cov={service.module}",
                            "--cov-report=term-missing"], cwd=folder, capture_output=True, text=True)
    tail = "\n".join(line for line in suite.stdout.splitlines() if line.strip())
    (out / "coverage.txt").write_text(
        f"coverage.py {metadata.version('coverage')}: service lines executed by the profiling workload\n{text.getvalue()}\n"
        f"pytest-cov {metadata.version('pytest-cov')}: the service's test suite (python -m pytest tests --cov={service.module} --cov-report=term-missing)\n{tail}\n",
        encoding="utf-8")
    return round(percent, 1), suite.returncode


def profile(name, label):
    service = workloads.SERVICES[name]()
    out = OUTPUT / name / label
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    print(f"[{name}] timing: {REPEATS} clean runs", flush=True)
    timing, time_table = measure_time(service, out)
    functions = {}
    if hasattr(service, "function_benchmarks"):
        print(f"[{name}] function timings", flush=True)
        with workloads.fresh_database():
            service.setup()
            try:
                functions = service.function_benchmarks()
                if hasattr(service, "query_plans"):
                    (out / "query-plans.txt").write_text(service.query_plans(), encoding="utf-8")
            finally:
                service.teardown()
    width = max([70, *map(len, functions)])
    function_table = [f"{name:<{width}} {seconds * 1000:>8.1f} ms" for name, seconds in functions.items()]
    print(f"[{name}] cProfile", flush=True)
    cprof = measure_cprofile(service, out)
    print(f"[{name}] line_profiler", flush=True)
    measure_lines(service, out)
    print(f"[{name}] memory_profiler", flush=True)
    memory, memory_table = measure_memory(service, out)
    print(f"[{name}] coverage", flush=True)
    workload_cov, suite_rc = measure_coverage(service, out)
    command = f"python karl/services/profiling/run_profile.py {name} --label {label}" + (f" --commit {EXPORTED}" if EXPORTED else "")
    summary = [f"Karl Khouri | {service.title} | Requirement 4: Profiling | {label} measurements", "",
               f"Command:  {command}", *environment(),
               f"Workload: {service.description}.",
               f"          The real FastAPI app runs in-process through Starlette's TestClient: routing, validation, token check, SQLite and JSON.",
               f"          Outbox delivery to other services is switched off, as in the pytest suites. Fixed seed {workloads.SEED}.", "",
               f"Wall-clock time, {REPEATS} clean runs without profilers:", *time_table, "",
               *(["Isolated timings, single thread, best of 7, no HTTP, no profiler:", *function_table, ""] if functions else []),
               f"cProfile total (profiled run, includes profiler overhead): {cprof['total_tt']:.3f} s",
               "Memory per phase (separate run, process RSS):", *memory_table, "",
               f"Coverage: the workload executed {workload_cov}% of {service.module}; the test suite "
               f"{'passed' if suite_rc == 0 else 'FAILED (exit ' + str(suite_rc) + ')'} (details in coverage.txt)",
               f"Files: summary.txt, cprofile.prof, cprofile.txt, line-profile.txt, memory.txt, coverage.txt{', query-plans.txt' if hasattr(service, 'query_plans') else ''} ({time.time() - started:.0f} s in all)"]
    (out / "summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    (out / "results.json").write_text(json.dumps({"timing": timing, "cprofile_total": cprof["total_tt"], "memory_growth_mib": memory,
                                                  "functions": functions, "workload_coverage": workload_cov, "suite_exit": suite_rc}, indent=2), encoding="utf-8")
    print("\n".join(summary))


def compare(name, before, after):
    service = workloads.SERVICES[name]
    load = lambda label: json.loads((OUTPUT / name / label / "results.json").read_text(encoding="utf-8"))
    a, b = load(before), load(after)
    rows = [f"Karl Khouri | {service.title} | Requirement 4: Profiling | {before} vs {after}", "",
            f"Median wall-clock time of {REPEATS} clean runs per phase (same workload, same seed, no profiler attached):", "",
            f"{'Phase':<40} {before + ' s':>9} {after + ' s':>9} {'change':>8} {'speed-up':>9}"]
    for phase, old in a["timing"]["phases"].items():
        new = b["timing"]["phases"][phase]
        rows.append(f"{phase:<40} {old:>9.3f} {new:>9.3f} {(new - old) / old:>+8.0%} {old / new:>8.1f}x")
    old, new = a["timing"]["total"], b["timing"]["total"]
    rows.append(f"{'Total':<40} {old:>9.3f} {new:>9.3f} {(new - old) / old:>+8.0%} {old / new:>8.1f}x")
    if a.get("functions") and b.get("functions"):
        width = max([70, *map(len, a["functions"])])
        rows += ["", f"Isolated timings, single thread, best of 7 (no HTTP, no profiler):", "",
                 f"{'Measured part':<{width}} {before + ' ms':>10} {after + ' ms':>10} {'change':>8} {'speed-up':>9}"]
        for function, old in a["functions"].items():
            new = b["functions"][function]
            rows.append(f"{function:<{width}} {old * 1000:>10.1f} {new * 1000:>10.1f} {(new - old) / old:>+8.0%} {old / new:>8.1f}x")
    rows += ["", f"{'Phase memory growth (RSS)':<40} {before + ' MiB':>11} {after + ' MiB':>11}"]
    for phase, old in a["memory_growth_mib"].items():
        rows.append(f"{phase:<40} {old:>11.1f} {b['memory_growth_mib'][phase]:>11.1f}")
    rows += ["", f"cProfile total: {a['cprofile_total']:.3f} s -> {b['cprofile_total']:.3f} s",
             f"Workload coverage of {service.module}: {a['workload_coverage']}% -> {b['workload_coverage']}%",
             f"Test suite: {'passed' if a['suite_exit'] == 0 else 'failed'} -> {'passed' if b['suite_exit'] == 0 else 'failed'}"]
    text = "\n".join(rows) + "\n"
    (OUTPUT / name / f"comparison-{before}-vs-{after}.txt").write_text(text, encoding="utf-8")
    print(text)


EXPORTED = None


def export(commit):
    """Extract the tracked joey/ and karl/ folders of a commit into a new temporary folder."""
    folder = Path(tempfile.mkdtemp(prefix="karl-profile-code-"))
    archive = subprocess.run(["git", "archive", "--format=tar", commit, "joey", "karl"], cwd=REPO, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(folder, filter="data")
    return folder


def main():
    global workloads, EXPORTED
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("service", choices=SERVICE_NAMES)
    parser.add_argument("--label", default="before")
    parser.add_argument("--commit", help="profile this commit's code instead of the working tree")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"))
    args = parser.parse_args()
    source = None
    if args.commit:
        EXPORTED = subprocess.run(["git", "rev-parse", "--short", args.commit], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
        source = export(EXPORTED)
        os.environ["KARL_PROFILE_SOURCE"] = str(source)
    try:
        import workloads as loaded
        workloads = loaded
        if args.compare:
            compare(args.service, *args.compare)
        else:
            profile(args.service, args.label)
    finally:
        if source:
            shutil.rmtree(source, ignore_errors=True)


if __name__ == "__main__":
    main()
