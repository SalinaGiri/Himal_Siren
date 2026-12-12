"""`make report`: fill report/devpost/README templates from results/*.json and render the PDF.

Numbers are never typed into the documents: templates reference values in the context `R`
(one entry per results JSON) through the `n` filter, which formats them. The check script
(report/check_numbers.py) then verifies that every number in the rendered documents traces
back to results/*.json or to a whitelisted constant.
"""

from __future__ import annotations

import json
import re

import markdown
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from himal_siren import config as C

TEMPLATES = C.REPORT / "templates"
RESULT_FILES = {
    "metrics": "metrics.json", "thr": "threshold_selection.json", "bt": "backtest.json", "edge": "edge_metrics.json",
    "scen": "edge_scenarios_summary.json", "ke": "known_events.json", "gap": "glofas_vs_reported.json",
    "flash": "flash_index_case_study.json", "cells": "cell_verification.json", "dq": "data_quality.json",
    "train": "train_info.json", "feat": "features_meta.json", "levels": "flood_levels.json", "rasuwa": "rasuwa_case.json", "feas": "feasibility.json", "clinv": "climatology_investigation.json", "sat": "sentinel_scenes.json",
}


def load_results() -> dict:
    R = {}
    for k, f in RESULT_FILES.items():
        p = C.RESULTS / f
        R[k] = json.loads(p.read_text()) if p.exists() else None
    import yaml

    R["basins"] = yaml.safe_load(C.BASINS_YAML.read_text())["basins"]
    return R


def n(v, k: int = 2, pct: bool = False, signed: bool = False) -> str:
    """Format a number from results. None -> 'n/a'. pct: 0.42 -> '42%'."""
    if v is None:
        return "n/a"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if pct:
        return f"{v * 100:.{max(k - 2, 0)}f}%"
    if isinstance(v, int) or (isinstance(v, float) and k == 0):
        return f"{v:,.0f}"
    s = f"{v:,.{k}f}"
    return ("+" + s) if signed and v > 0 else s


def env() -> Environment:
    e = Environment(loader=FileSystemLoader(str(TEMPLATES)), undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    e.filters["n"] = n
    e.globals["max"] = max
    e.globals["min"] = min
    e.globals["sorted"] = sorted
    return e


CSS = """
@font-face { font-family: "Noto Sans Devanagari"; src: url("fonts/NotoSansDevanagari-Regular.ttf") format("truetype"); }
.ne { font-family: "Noto Sans Devanagari", sans-serif; }
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
body { font-family: "Georgia", "Times New Roman", "Noto Sans Devanagari", serif; font-size: 9.6pt; line-height: 1.32; color: #1d2733; }
h1 { font-family: Helvetica, Arial, sans-serif; font-size: 20pt; margin: 0 0 4pt; color: #0f2236; }
h2 { font-family: Helvetica, Arial, sans-serif; font-size: 13pt; margin: 14pt 0 4pt; color: #1f4e79; border-bottom: 1px solid #d9e0e7; padding-bottom: 2pt; }
h3 { font-family: Helvetica, Arial, sans-serif; font-size: 11pt; margin: 10pt 0 3pt; }
p, li { text-align: justify; }
table { border-collapse: collapse; width: 100%; font-size: 8.4pt; margin: 6pt 0; font-family: Helvetica, Arial, sans-serif; }
th, td { border: 1px solid #c9d3dd; padding: 2.5pt 4pt; text-align: left; }
th { background: #eef2f6; }
img { max-width: 78%; display: block; margin: 4pt auto; }
.fig { font-size: 8.6pt; color: #5d6b7a; text-align: center; margin-bottom: 8pt; }
.draft { color: #c0392b; font-weight: bold; }
blockquote { border-left: 3px solid #c0392b; margin: 6pt 0; padding: 2pt 8pt; color: #333; background: #fbf3f2; }
code { font-size: 8.6pt; }
"""


def to_html(md_text: str, title: str) -> str:
    body = markdown.markdown(md_text, extensions=["tables", "attr_list", "sane_lists"])
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{title}</title><style>{CSS}</style></head><body>{body}</body></html>"


def html_to_pdf(html_path, pdf_path) -> str:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto(html_path.resolve().as_uri())
            pg.wait_for_load_state("networkidle")
            pg.pdf(path=str(pdf_path), format="A4", print_background=True,
                   margin={"top": "14mm", "bottom": "14mm", "left": "14mm", "right": "14mm"},
                   display_header_footer=True, header_template="<span></span>",
                   footer_template="<div style='font-size:7pt;width:100%;text-align:center;color:#888'>"
                                   "Himal Siren, DRAFT. Page <span class='pageNumber'></span> of <span class='totalPages'></span></div>")
            b.close()
        return "chromium"
    except Exception as exc:  # fallback: pure-Python renderer
        from xhtml2pdf import pisa

        with open(pdf_path, "wb") as f:
            pisa.CreatePDF(html_path.read_text(), dest=f, path=str(html_path))
        return f"xhtml2pdf (chromium unavailable: {type(exc).__name__})"


def main() -> None:
    R = load_results()
    e = env()
    from himal_siren.alerts import messages as MSG

    ctx = {"R": R, "draft": True, "inspiration": (C.REPORT / "inspiration.md").read_text().strip(), "MSG": MSG}
    out = {}
    for tpl, dest in [("report.md.j2", C.REPORT / "report.md"), ("devpost.md.j2", C.REPORT / "devpost.md"),
                      ("README.md.j2", C.ROOT / "README.md"), ("video_script.md.j2", C.REPORT / "video_script.md")]:
        if not (TEMPLATES / tpl).exists():
            continue
        text = e.get_template(tpl).render(**ctx)
        text = re.sub(r"\n{3,}", "\n\n", text)
        dest.write_text(text)
        out[tpl] = str(dest)
    html = C.REPORT / "report.html"
    md = (C.REPORT / "report.md").read_text().replace("](../figures/", "](../figures/")
    html.write_text(to_html(md, "Himal Siren Solution Report (DRAFT)"))
    engine = html_to_pdf(html, C.REPORT / "report.pdf")
    print("rendered", list(out), "pdf via", engine)


if __name__ == "__main__":
    main()
