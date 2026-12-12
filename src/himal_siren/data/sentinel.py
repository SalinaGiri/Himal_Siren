"""Sentinel-2 L2A before/after views of the Bhote Koshi valley, Rasuwagadhi to Syaphrubesi.

Source: the public Earth Search STAC API (Element 84), collection sentinel-2-l2a, COGs on AWS
(no account). "Before" = clearest post-monsoon scene Oct to Nov 2025, "after" = Oct to Nov 2026.
Scenes are ranked by cloud and cloud shadow INSIDE our box (from the SCL scene classification
band), not by tile cloud cover. True colour B04/B03/B02 at 10 m, with the SAME linear stretch for
both images. Writes figures/rasuwa_before.png, rasuwa_after.png, rasuwa_before_after.png and
results/sentinel_scenes.json (scene IDs, dates, box cloud fractions).
Contains modified Copernicus Sentinel data 2025/2026.
"""

from __future__ import annotations

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.warp import transform_bounds  # noqa: E402
from rasterio.windows import from_bounds  # noqa: E402

from himal_siren import config as C  # noqa: E402

STAC = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"
# lon_min, lat_min, lon_max, lat_max: Rasuwagadhi (about 28.276 N, 85.378 E) to Syaphrubesi
# (about 28.16 N, 85.34 E); both positions are estimates, to verify
BOX = (85.31, 28.145, 85.41, 28.29)
POINTS = {"Rasuwagadhi": (85.378, 28.276), "Syaphrubesi": (85.338, 28.160)}
WINDOWS = {"before": [("2025-10-01", "2025-11-30"), ("2025-09-01", "2025-12-31")],
           "after": [("2026-10-01", "2026-11-30"), ("2026-09-01", "2026-12-31")]}
MAX_BOX_CLOUD = 0.10
CLOUDY_SCL = {3, 8, 9, 10}  # cloud shadow, cloud medium, cloud high, thin cirrus
NODATA_SCL = {0}

os.environ.setdefault("AWS_NO_SIGN_REQUEST", "YES")
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")


def read_box(href: str, out_res: float | None = None):
    with rasterio.open(href) as src:
        b = transform_bounds("EPSG:4326", src.crs, *BOX)
        win = from_bounds(*b, transform=src.transform)
        if out_res:
            h = int(round((b[3] - b[1]) / out_res))
            w = int(round((b[2] - b[0]) / out_res))
            arr = src.read(1, window=win, out_shape=(h, w), resampling=Resampling.nearest, boundless=True, fill_value=0)
        else:
            arr = src.read(1, window=win, boundless=True, fill_value=0)
        return arr, src.crs, b


def box_cloud(item) -> tuple[float, float]:
    scl, _, _ = read_box(item.assets["scl"].href)
    nod = np.isin(scl, list(NODATA_SCL)).mean()
    valid = ~np.isin(scl, list(NODATA_SCL))
    cl = np.isin(scl[valid], list(CLOUDY_SCL)).mean() if valid.any() else 1.0
    return float(cl), float(nod)


def pick(client, label: str) -> dict:
    tried = []
    for start, end in WINDOWS[label]:
        items = list(client.search(collections=[COLLECTION], bbox=BOX, datetime=f"{start}/{end}",
                                   query={"eo:cloud_cover": {"lt": 60}}, max_items=60).items())
        cands = []
        for it in items:
            try:
                cl, nod = box_cloud(it)
            except Exception as exc:  # unreadable asset: record and skip
                tried.append({"id": it.id, "error": type(exc).__name__})
                continue
            rec = {"id": it.id, "datetime": it.datetime.strftime("%Y-%m-%d %H:%M UTC"),
                   "tile_cloud_cover_pct": it.properties.get("eo:cloud_cover"), "box_cloud_or_shadow": cl,
                   "box_nodata": nod, "window": [start, end]}
            tried.append(rec)
            if nod < 0.02:
                cands.append((cl, it, rec))
        cands.sort(key=lambda x: x[0])
        if cands and cands[0][0] < MAX_BOX_CLOUD:
            cl, it, rec = cands[0]
            return {"chosen": rec, "item": it, "candidates": tried}
    best = min((c for c in tried if "box_cloud_or_shadow" in c), key=lambda c: c["box_cloud_or_shadow"], default=None)
    raise RuntimeError(f"no scene under {MAX_BOX_CLOUD:.0%} box cloud for {label}; best {best}")


def rgb(item) -> tuple[np.ndarray, tuple]:
    bands = []
    for name in ("red", "green", "blue"):  # B04, B03, B02
        a, crs, b = read_box(item.assets[name].href)
        bands.append(a.astype("float32"))
    return np.dstack(bands), (crs, b)


def stretch(img: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return np.clip((img - lo) / (hi - lo), 0, 1)


def draw(ax, img, crs_b, title):
    crs, b = crs_b
    ax.imshow(img, extent=(b[0], b[2], b[1], b[3]), origin="upper")
    ax.set_title(title, fontsize=10, loc="left")
    ax.set_xticks([]); ax.set_yticks([])
    # markers for the two places (projected)
    from rasterio.warp import transform

    for name, (lon, lat) in POINTS.items():
        x, y = transform("EPSG:4326", crs, [lon], [lat])
        ax.plot(x[0], y[0], marker="o", ms=4, mfc="none", mec="yellow", mew=1.2)
        ax.annotate(name, (x[0], y[0]), xytext=(5, 3), textcoords="offset points", color="yellow", fontsize=7.5)
    # scale bar: 2 km (UTM metres)
    x0, y0 = b[0] + (b[2] - b[0]) * 0.06, b[1] + (b[3] - b[1]) * 0.05
    ax.plot([x0, x0 + 2000], [y0, y0], color="white", lw=3)
    ax.text(x0 + 1000, y0 + (b[3] - b[1]) * 0.015, "2 km", color="white", ha="center", fontsize=8)
    # north arrow (UTM grid north, close to true north here)
    xa, ya = b[0] + (b[2] - b[0]) * 0.9, b[1] + (b[3] - b[1]) * 0.86
    ax.annotate("N", xy=(xa, ya + (b[3] - b[1]) * 0.08), xytext=(xa, ya), color="white", ha="center", fontsize=9,
                arrowprops=dict(arrowstyle="-|>", color="white", lw=1.5))
    ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3])


def main() -> dict:
    from pystac_client import Client

    client = Client.open(STAC)
    sel = {k: pick(client, k) for k in ("before", "after")}
    imgs = {k: rgb(v["item"]) for k, v in sel.items()}
    pooled = np.concatenate([imgs[k][0].reshape(-1, 3) for k in imgs])
    pooled = pooled[(pooled > 0).all(axis=1)]
    lo, hi = np.percentile(pooled, 2), np.percentile(pooled, 98)  # one stretch for both images
    credit = "Contains modified Copernicus Sentinel data 2025/2026"
    titles = {k: f"{k.capitalize()}: {sel[k]['chosen']['datetime'][:10]} (Sentinel-2 L2A, true colour)" for k in sel}
    for k in ("before", "after"):
        fig, ax = plt.subplots(figsize=(6, 8.4))
        draw(ax, stretch(imgs[k][0], lo, hi), imgs[k][1], titles[k])
        fig.text(0.01, 0.005, credit, fontsize=7)
        fig.tight_layout(); fig.savefig(C.FIGURES / f"rasuwa_{k}.png", dpi=170); plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(11, 7.6))
    for ax, k in zip(axes, ("before", "after")):
        draw(ax, stretch(imgs[k][0], lo, hi), imgs[k][1], titles[k])
    fig.suptitle("Bhote Koshi valley, Rasuwagadhi to Syaphrubesi, before and after the 26 August 2026 flood", fontsize=11)
    fig.text(0.01, 0.01, credit + ". Same contrast stretch for both images.", fontsize=7.5)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97)); fig.savefig(C.FIGURES / "rasuwa_before_after.png", dpi=170); plt.close(fig)
    out = {"stac": STAC, "collection": COLLECTION, "box_lonlat": BOX, "max_box_cloud": MAX_BOX_CLOUD,
           "stretch_reflectance_dn": [float(lo), float(hi)], "credit": credit,
           "before": sel["before"]["chosen"], "after": sel["after"]["chosen"],
           "candidates": {k: v["candidates"] for k, v in sel.items()}}
    (C.RESULTS / "sentinel_scenes.json").write_text(json.dumps(out, indent=2, default=str))
    return out


if __name__ == "__main__":
    o = main()
    print(json.dumps({k: o[k] for k in ("before", "after", "stretch_reflectance_dn")}, indent=1))
