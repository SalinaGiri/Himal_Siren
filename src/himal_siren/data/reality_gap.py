"""'GloFAS vs reported reality' for Swat 2022 and Melamchi 2021 (problem-section figure).

Reported values are external facts from report/sources.md, converted to m3/s. They are entered
here once, with their URL, and written to results/glofas_vs_reported.json so the report reads
them from JSON like every other number. Reported station and GloFAS cell are not always the same
place; the `caveat` field says so.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

CUSEC_TO_M3S = 0.0283168

REPORTED = [
    {
        "event": "swat_2022",
        "basin": "swat_chakdara",
        "reported_date": "2022-08-26",
        "reported_q_m3s": round(227_899 * CUSEC_TO_M3S, 0),
        "reported_raw": "227,899 cusecs",
        "reported_where": "Swat at Khwazakhela (upstream of Chakdara)",
        "source": "https://dawn.com/news/1706887",
        "window": ("2022-07-15", "2022-09-30"),
        "caveat": "Khwazakhela is upstream of Chakdara, so the flow at Chakdara was likely at least as "
        "large (our inference, not a measurement). No published Chakdara peak was found.",
    },
    {
        "event": "melamchi_2021",
        "basin": "melamchi_bazaar",
        "reported_date": "2021-06-15",
        "reported_q_m3s": 2893.0,
        "reported_raw": "about 2,893 m3/s (estimate in a 2024 flood study)",
        "reported_where": "Melamchi River at the Melamchi town segment",
        "source": "https://ideas.repec.org/a/spr/nathaz/v120y2024i12d10.1007_s11069-024-06645-7.html",
        "window": ("2021-05-15", "2021-07-31"),
        "caveat": "Reported value is a post-event reconstruction of a debris flood, not a gauge reading.",
    },
]


def run(discharge: pd.DataFrame) -> list[dict]:
    out = []
    for r in REPORTED:
        s = discharge[discharge.basin_id == r["basin"]].set_index("date")["discharge"]
        d = pd.Timestamp(r["reported_date"])
        near = s[d - pd.Timedelta(days=3) : d + pd.Timedelta(days=5)]
        peak = float(near.max())
        out.append({
            **{k: v for k, v in r.items() if k != "window"},
            "window": list(r["window"]),
            "glofas_peak_q_m3s": round(peak, 1),
            "glofas_peak_date": near.idxmax().strftime("%Y-%m-%d"),
            "glofas_long_term_mean_q_m3s": round(float(s.mean()), 1),
            "underestimation_factor": round(r["reported_q_m3s"] / peak, 1),
        })
    return out


def plot(results: list[dict], discharge: pd.DataFrame, path) -> None:
    fig, axes = plt.subplots(1, len(results), figsize=(10, 3.6))
    for ax, r in zip(axes, results):
        s = discharge[discharge.basin_id == r["basin"]].set_index("date")["discharge"]
        w = s[r["window"][0] : r["window"][1]]
        ax.plot(w.index, w.values, color="#1f4e79", lw=1.6, label="GloFAS v4 reanalysis (daily)")
        ax.scatter([pd.Timestamp(r["reported_date"])], [r["reported_q_m3s"]], color="#b22222", s=60,
                   zorder=5, label="Reported peak")
        ax.annotate(f"reported {r['reported_q_m3s']:.0f} m3/s\n({r['reported_where']})",
                    (pd.Timestamp(r["reported_date"]), r["reported_q_m3s"]), fontsize=7,
                    xytext=(8, -18), textcoords="offset points")
        ax.annotate(f"GloFAS peak {r['glofas_peak_q_m3s']:.0f} m3/s", (pd.Timestamp(r["glofas_peak_date"]),
                    r["glofas_peak_q_m3s"]), fontsize=7, xytext=(8, 12), textcoords="offset points")
        ax.set_yscale("log")
        ax.set_ylabel("discharge, m3/s (log)")
        ax.set_title(f"{r['event']}: GloFAS about {r['underestimation_factor']:g}x below reported",
                     fontsize=9, loc="left")
        ax.tick_params(axis="x", labelsize=7, rotation=30)
        ax.legend(fontsize=7, loc="upper left")
    fig.suptitle("Daily global reanalysis misses mountain flash floods (sources: report/sources.md)",
                 fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
