"""Controlled faults for the requirement 5 demonstration against the running Compose deployment.

    python joey/services/deploy/faults.py unavailable on|off    # make /data/sprint2.db unreadable (503), then restore
    python joey/services/deploy/faults.py schema <table> on|off   # rename <table> to <table>_hidden (500), then back
    python joey/services/deploy/faults.py newman <env.json>       # run every request of the collection, one at a time,
                                                                  # applying and removing its fault around it

Nothing here is an endpoint in the services: the faults are applied from outside with `docker exec`, exactly as an
operator would break and repair the shared database volume.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
COLLECTION = ROOT / "postman" / "joey-sprint2.collection.json"
SCHEMA_FAULTS = {"Users": "user_id_allocations", "Assets": "asset_history", "Notifications": "notifications"}


def docker(*args, user=None):
    command = ["docker", "exec"] + (["-u", user] if user else []) + ["users", *args]
    subprocess.run(command, check=True)


def unavailable(state):
    docker("chmod", "000" if state == "on" else "644", "/data/sprint2.db", user="root")


def schema(table, state):
    old, new = (table, f"{table}_hidden") if state == "on" else (f"{table}_hidden", table)
    docker("python", "-c", f"import sqlite3; c=sqlite3.connect('/data/sprint2.db'); c.execute('ALTER TABLE {old} RENAME TO {new}'); c.commit()")


def newman(environment):
    names = [item["name"] for group in json.loads(COLLECTION.read_text(encoding="utf-8"))["item"] for item in group["item"]]
    failures = 0
    for name in names:
        service = name.split()[0]
        undo = None
        if " 503 " in name:
            unavailable("on"); undo = lambda: unavailable("off")
        elif " 500 " in name:
            table = SCHEMA_FAULTS[service]
            schema(table, "on"); undo = lambda table=table: schema(table, "off")
        try:
            result = subprocess.run(["npx", "--yes", "newman@6.2.1", "run", str(COLLECTION), "-e", environment, "--folder", name, "--reporters", "cli", "--color", "off"],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace", shell=sys.platform == "win32")
        finally:
            if undo:
                undo()
        passed = result.returncode == 0
        failures += not passed
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            print(result.stdout[-1500:])
    print(f"{len(names) - failures}/{len(names)} requests passed every check")
    return failures


if __name__ == "__main__":
    kind = sys.argv[1]
    if kind == "unavailable":
        unavailable(sys.argv[2])
    elif kind == "schema":
        schema(sys.argv[2], sys.argv[3])
    elif kind == "newman":
        sys.exit(1 if newman(sys.argv[2]) else 0)
