PYTHON ?= python
PYB ?= pyb
LABEL ?= before
.DEFAULT_GOAL := help
.PHONY: help install build test package run profile compare clean
help:
	@echo Christophe ElChabab - Incident Management: install build test package run profile compare clean
install:
	$(PYTHON) -m pip install -r requirements.txt -r requirements-dev.txt
build:
	$(PYB) package
test:
	$(PYTHON) -m pytest tests -v
package:
	$(PYB) publish
run:
	$(PYTHON) -m uvicorn christophe.incidents:app --app-dir ../../.. --host 127.0.0.1 --port 8106
profile:
	$(PYTHON) ../profiling/run_profile.py incidents --label $(LABEL)
compare:
	$(PYTHON) ../profiling/run_profile.py incidents --compare
clean:
	$(PYB) clean
