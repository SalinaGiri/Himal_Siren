# Himal Siren build. `make all` reproduces every result from scratch.
# PY can be overridden, e.g. `make all PY=python3.11`.
PY ?= .venv/bin/python
export PYTHONHASHSEED := 0
export PYTHONPATH := src
export TF_USE_LEGACY_KERAS := 1
export TF_CPP_MIN_LOG_LEVEL := 2

.PHONY: video all setup data features train evaluate edge demo report test clean-processed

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
	$(PY) -m himal_siren.data.sentinel > /dev/null

# Steps below are implemented in later build prompts. They fail loudly until then,
# so `make all` can never silently skip a step.
features:
	$(PY) -m himal_siren.features.build
	$(PY) -m himal_siren.data.rasuwa_case > /dev/null

train:
	$(PY) -m himal_siren.models.train

evaluate:
	$(PY) -m himal_siren.models.evaluate

edge:
	$(PY) -m himal_siren.edge.train_edge

demo:
	$(PY) -m himal_siren.report.diagrams
	$(PY) -m himal_siren.demo.build

report:
	$(PY) -m himal_siren.report.feasibility > /dev/null
	$(PY) -m himal_siren.report.render
	$(PY) -m himal_siren.report.check_numbers

video:
	$(PY) -m himal_siren.report.video_story

test:
	$(PY) -m pytest

clean-processed:
	rm -f data/processed/*.parquet
