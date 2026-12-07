PY ?= python3
VENV ?= .venv
BIN := $(VENV)/bin

.PHONY: install browsers run demo test clean

install:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -U pip
	$(BIN)/pip install -r requirements.txt

browsers:
	$(BIN)/playwright install chromium

run:
	$(BIN)/python -m jobforge serve

demo:
	$(BIN)/python -m jobforge demo

test:
	$(BIN)/python -m pytest

clean:
	rm -rf $(VENV) .pytest_cache jobforge/__pycache__ jobforge/ats/__pycache__ tests/__pycache__
