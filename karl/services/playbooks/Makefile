# Karl Khouri | Security Playbook and Response Automation | Makefile (Sprint II)
# Run each target from this folder with a Python 3.12 virtual environment active.
# Every recipe is a single python or pyb command, so it behaves the same under cmd/PowerShell and a POSIX shell.

SERVICE := Security Playbook and Response Automation
APP     := karl.playbooks:app
PORT    ?= 8108
ROOT    := ../../..
PYTHON  ?= python
PYB     ?= pyb
LABEL   ?= before

.DEFAULT_GOAL := help
.PHONY: help install build test package run profile compare clean

help:
	@echo Targets for $(SERVICE):
	@echo   install  - install runtime and test requirements plus PyBuilder into the active environment
	@echo   build    - PyBuilder: create build/test venvs, stage the modules this service imports, run the tests, assemble target/dist
	@echo   test     - run the pytest suite of this service directly, one line per test
	@echo   package  - PyBuilder: build the sdist and wheel, install the wheel in a clean venv and start the service from it
	@echo   run      - serve $(APP) on 127.0.0.1:$(PORT), needs DATABASE_PATH and the three secrets set or in a local .env
	@echo   profile  - requirement 4: cProfile, line_profiler, memory_profiler and coverage over a fixed workload, LABEL=before or LABEL=after
	@echo   compare  - requirement 4: compare the before and after measurements
	@echo   clean    - delete target/ and the pytest cache

install:
	$(PYTHON) -m pip install -r requirements.txt -r requirements-dev.txt pybuilder==0.13.25

build:
	$(PYB) package

test:
	$(PYTHON) -m pytest tests -v

package:
	$(PYB) publish

run:
	$(PYTHON) -m uvicorn $(APP) --app-dir $(ROOT) --host 127.0.0.1 --port $(PORT)

profile:
	$(PYTHON) ../profiling/run_profile.py playbooks --label $(LABEL)

compare:
	$(PYTHON) ../profiling/run_profile.py playbooks --compare before after

clean:
	$(PYB) clean
	$(PYTHON) -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('target', '.pytest_cache', 'tests/__pycache__')]"
