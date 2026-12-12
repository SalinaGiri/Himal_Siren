"""Trace every number in the rendered documents back to results/*.json (CLAUDE.md rule 3).

Collects every numeric value in results/*.json, data/basins.yaml and report/sources.md, expands
each into the formats the templates use, then lists any number in the rendered documents that
matches none of them. Design constants (horizons, grid sizes, years, dates) are whitelisted.
Writes results/number_check.json; exits 1 if an unexplained number is found.
"""

from __future__ import annotations

import json
import re
import sys

import yaml

from himal_siren import config as C

DOCS = [C.REPORT / "report.md", C.REPORT / "devpost.md", C.ROOT / "README.md"]
# design constants and plain counts used in prose (not metrics)
WHITELIST = {str(x) for x in range(0, 32)} | {"0.05", "0.25", "0.3", "0.8", "80", "100", "64", "60", "45", "520",
                                              "2.0", "3.9", "3.11", "10", "20", "1.0",
                                              "18650"}  # 18650: battery cell format, not a metric


def numbers_in(obj, out: set):
    if isinstance(obj, dict):
        for v in obj.values():
            numbers_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            numbers_in(v, out)
    elif isinstance(obj, bool):
        return
    elif isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, str):
        for m in re.findall(r"-?\d[\d,]*\.?\d*", obj):
            try:
                out.add(float(m.replace(",", "")))
            except ValueError:
                pass


def variants(v: float) -> set:
    s = set()
    for k in range(0, 5):
        s.add(f"{v:.{k}f}")
        s.add(f"{v:,.{k}f}")
        s.add(f"{v * 100:.{k}f}")
    s.add(str(int(v)) if v == int(v) else str(v))
    return s


def main() -> int:
    vals: set = set()
    for p in C.RESULTS.glob("*.json"):
        numbers_in(json.loads(p.read_text()), vals)
    numbers_in(yaml.safe_load(C.BASINS_YAML.read_text()), vals)
    numbers_in((C.REPORT / "sources.md").read_text(), vals)
    ok = set(WHITELIST)
    for v in vals:
        ok |= variants(v)
    report = {}
    bad_total = 0
    for doc in DOCS:
        if not doc.exists():
            continue
        text = doc.read_text()
        text = re.sub(r"https?://\S+", "", text)
        text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", text)  # ISO dates
        text = re.sub(r"\b(19|20)\d{2}\b", "", text)  # years
        text = re.sub(r"[\w./-]+\.(png|json|md|py|pdf|svg|mmd|h|ino|j2)\b", "", text)  # file names
        text = re.sub(r"\b[a-z_]+_\d{4}(_type)?\b", "", text)  # ids like swat_2022
        text = re.sub(r"`[^`]*`", "", text)
        text = re.sub(r"(?m)^#+\s*[\d.]+", "", text)  # section numbers in headings
        text = re.sub(r"Section \d+(\.\d+)?", "", text)
        found = re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text)
        bad = sorted({f for f in found if f.rstrip(".,") not in ok and f.replace(",", "") not in ok})
        report[doc.name] = bad
        bad_total += len(bad)
    (C.RESULTS / "number_check.json").write_text(json.dumps(
        {"unexplained_numbers": report, "rule": "every number must come from results/*.json, basins.yaml, "
                                                "sources.md, or the design-constant whitelist"}, indent=2))
    print(json.dumps(report, indent=1))
    return 1 if bad_total else 0


if __name__ == "__main__":
    sys.exit(main())
