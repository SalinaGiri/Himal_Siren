# Himal Siren build. `make all` reproduces every result from scratch.
# PY can be overridden, e.g. `make all PY=python3.11`.
PY ?= .venv/bin/python
export PYTHONHASHSEED := 0
export PYTHONPATH := src

.PHONY: all setup data features train evaluate edge demo report test clean-processed

all: data features train evaluate edge demo report test

setup:
	python3.11 -m venv .venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -e ".[ml,edge,api,report,dev]"

# Prompt 1: download GloFAS + ERA5 (cached, idempotent), verify cells, validate, known-event
# check, GloFAS vs reported figure, then the rainfall flash-flood index case study.
data:
	$(PY) -m himal_siren.data.pipeline
	$(PY) -m himal_siren.features.flash_index

# Steps below are implemented in later build prompts. They fail loudly until then,
# so `make all` can never silently skip a step.
features:
	@echo "features: not implemented yet (Prompt 2)"; exit 1

train:
	@echo "train: not implemented yet (Prompt 3)"; exit 1

evaluate:
	@echo "evaluate: not implemented yet (Prompt 3)"; exit 1

edge:
	@echo "edge: not implemented yet (Prompt 4)"; exit 1

demo:
	@echo "demo: not implemented yet (Prompt 5)"; exit 1

report:
	@echo "report: not implemented yet (Prompt 6)"; exit 1

test:
	$(PY) -m pytest

clean-processed:
	rm -f data/processed/*.parquet
