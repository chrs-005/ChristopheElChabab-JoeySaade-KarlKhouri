"""Helpers shared by Karl Khouri's three PyBuilder configurations (Sprint II).

These are plain functions; each service's build.py declares its own PyBuilder tasks and calls them.
The service code stays in the repository's karl/ and joey/ packages. A build copies only the modules
its service imports into target/staging, which is build output and never committed.
"""
import shutil
import subprocess
from pathlib import Path

from pybuilder.errors import BuildFailedException

REPO = Path(__file__).resolve().parents[2]


def stage_sources(project, logger, modules):
    """Copy the listed files of each shared package into the PyBuilder source directory (target/staging)."""
    staging = Path(project.expand_path("$dir_source_main_python"))
    if staging.exists():
        shutil.rmtree(staging)
    for package, files in modules.items():
        (staging / package).mkdir(parents=True)
        for file in files:
            shutil.copy2(REPO / package / file, staging / package / file)
        logger.info("Staged %s: %s", package, ", ".join(files))


def run_pytest(project, logger, reactor):
    """Run the service's pytest suite with the build virtual environment PyBuilder prepared; fail the build on any failure."""
    python = reactor.python_env_registry["build"].executable
    reports = Path(project.expand_path("$dir_reports"))
    reports.mkdir(parents=True, exist_ok=True)
    junit = reports / "pytest-junit.xml"
    command = [*python, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider", f"--junitxml={junit}"]
    logger.info("Running the pytest suite: %s", " ".join(command[1:]))
    result = subprocess.run(command, cwd=project.basedir, capture_output=True, text=True)
    (reports / "pytest-output.txt").write_text(result.stdout + result.stderr, encoding="utf-8")
    for line in result.stdout.strip().splitlines()[-3:]:
        logger.info("pytest: %s", line)
    if result.returncode != 0:
        raise BuildFailedException(f"pytest failed with exit code {result.returncode}; see {reports / 'pytest-output.txt'}")
    logger.info("JUnit report written to %s", junit)


# Imports the installed package (not the repository copy), creates the schema in a scratch database and lists the routes.
SMOKE_CHECK = """
import importlib, os, sqlite3, sys, tempfile
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "wheel-check.db")
service = importlib.import_module(sys.argv[1])
from karl.common import init_db
init_db()
tables = [r[0] for r in sqlite3.connect(os.environ["DATABASE_PATH"]).execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
routes = sorted(f"{sorted(r.methods)[0]} {r.path}" for r in service.app.routes if r.path.startswith("/api/"))
print("module", service.__file__)
print("tables", ", ".join(tables))
print("routes", len(routes))
for route in routes:
    print("  ", route)
"""


def verify_wheel(project, logger, reactor, module):
    """Install the built wheel into PyBuilder's clean 'test' venv (runtime dependencies only) and run SMOKE_CHECK there."""
    python = reactor.python_env_registry["test"].executable
    wheel = next(Path(project.expand_path("$dir_dist", "dist")).glob("*.whl"))
    install = subprocess.run([*python, "-m", "pip", "install", "--quiet", "--no-deps", "--force-reinstall", str(wheel)], capture_output=True, text=True)
    if install.returncode != 0:
        raise BuildFailedException(f"could not install {wheel.name}: {install.stderr.strip()}")
    logger.info("Installed %s into the clean test venv", wheel.name)
    check = subprocess.run([*python, "-c", SMOKE_CHECK, module], cwd=project.expand_path("$dir_target"), capture_output=True, text=True)
    if check.returncode != 0:
        raise BuildFailedException(f"the installed package failed to start: {check.stderr.strip()[-800:]}")
    for line in check.stdout.strip().splitlines():
        logger.info("wheel check: %s", line)
