"""Hand-entered station and catchment-sampling definitions.

Station coordinates are approximate gauge or town locations ("estimate, to verify").
`era5_points` are sampled inside the catchment so meteorology represents the catchment and not
only the outlet. The first point is the primary point and gets all ERA5 variables; the rest add
catchment rainfall and snowfall only (fewer variables keeps the free API budget manageable).
ERA5 on Open-Meteo is a 0.25 degree grid, so points are spaced at least one cell apart.
"""

from __future__ import annotations

BASIN_SPECS: list[dict] = [
    {
        "id": "swat_chakdara",
        "published_mean_q_m3s": {"value": 280, "station": "Munda (downstream of Chakdara, includes the Panjkora)", "url": "https://en.wikipedia.org/wiki/Swat_River", "comparable": False},
        "river": "Swat",
        "station": "Chakdara",
        "country": "Pakistan",
        "station_lat": 34.646,
        "station_lon": 72.022,
        "approx_area_km2": 5776,
        "why": "Swat valley flash floods (2010, 2022); upper Swat is steep and snow fed.",
        "era5_points": [
            {"name": "Mingora (mid catchment)", "lat": 34.78, "lon": 72.36},
            {"name": "Bahrain/Kalam (upper Swat)", "lat": 35.30, "lon": 72.55},
        ],
    },
    {
        "id": "kabul_nowshera",
        "published_mean_q_m3s": {"value": 800, "station": "near Nowshera", "url": "https://en.wikipedia.org/wiki/Kabul_River", "comparable": True},
        "river": "Kabul",
        "station": "Nowshera",
        "country": "Pakistan",
        "station_lat": 34.005,
        "station_lon": 71.985,
        "approx_area_km2": 88600,
        "why": "Large transboundary basin (Afghanistan to Pakistan); Nowshera flooded in 2010 and 2022. "
        "Included as a contrast to the small catchments.",
        "era5_points": [
            {"name": "Jalalabad (Kabul main stem)", "lat": 34.43, "lon": 70.45},
            {"name": "Asadabad (Kunar)", "lat": 34.87, "lon": 71.15},
            {"name": "Kabul city (upper basin)", "lat": 34.52, "lon": 69.18},
        ],
    },
    {
        "id": "chitral_chitral",
        "published_mean_q_m3s": {"value": 292, "station": "Chitral City gauge", "url": "https://en.wikipedia.org/wiki/Chitral_River", "comparable": True},
        "river": "Chitral (Kunar)",
        "station": "Chitral",
        "country": "Pakistan",
        "station_lat": 35.850,
        "station_lon": 71.790,
        "approx_area_km2": 11400,
        "why": "Glacier and snow fed, GLOF and flash flood exposure in Chitral district.",
        "era5_points": [
            {"name": "Booni (mid catchment)", "lat": 36.27, "lon": 72.25},
            {"name": "Mastuj (upper Yarkhun)", "lat": 36.55, "lon": 72.75},
        ],
    },
    {
        "id": "hunza_danyore",
        "published_mean_q_m3s": {"value": 323, "station": "Danyor bridge gauge, above Gilgit confluence", "url": "https://en.wikipedia.org/wiki/Hunza_River", "comparable": True},
        "river": "Hunza",
        "station": "Danyore",
        "country": "Pakistan",
        "station_lat": 35.930,
        "station_lon": 74.375,
        "approx_area_km2": 13700,
        "why": "Heavily glaciated (Shisper, Batura); repeated GLOFs from glacier-dammed lakes.",
        # The Danyore gauge is on the Hunza just above the Gilgit confluence. In GloFAS the
        # nearest river cell (35.925, 74.325, about 1000 m3/s) already includes the Gilgit, which
        # enters from the west (610 m3/s cells). We take the last Hunza-only cell upstream.
        "glofas_cell_override": {
            "lat": 35.975,
            "lon": 74.325,
            "reason": "Manual: last Hunza-only GloFAS cell above the Gilgit confluence. The nearest "
            "river cell (35.925, 74.325) and the highest-flow cell carry Hunza plus Gilgit flow.",
        },
        "era5_points": [
            {"name": "Karimabad (mid Hunza)", "lat": 36.32, "lon": 74.66},
            {"name": "Sost (upper Hunza)", "lat": 36.70, "lon": 74.85},
        ],
    },
    {
        "id": "bagmati_khokana",
        "published_mean_q_m3s": {"value": 15, "station": "Khokana, 2007 model-validation period only (short record)", "url": "https://elibrary.tucl.edu.np/handle/123456789/14640?mode=full", "comparable": False},
        "river": "Bagmati",
        "station": "Khokana",
        "country": "Nepal",
        "station_lat": 27.635,
        "station_lon": 85.292,
        "approx_area_km2": 585,
        "why": "Kathmandu valley urban flooding, record flood in Sept 2024.",
        "era5_points": [
            {"name": "Kathmandu valley", "lat": 27.72, "lon": 85.35},
        ],
    },
    {
        "id": "melamchi_bazaar",
        "published_mean_q_m3s": {"value": 9.7, "station": "Melamchi River mean annual flow", "url": "https://en.wikipedia.org/wiki/Melamchi_River", "comparable": True},
        "river": "Melamchi",
        "station": "Melamchi Bazaar",
        "country": "Nepal",
        "station_lat": 27.830,
        "station_lon": 85.575,
        "approx_area_km2": 330,
        "why": "June 2021 landslide-dam breach debris flood; small steep catchment.",
        "era5_points": [
            {"name": "Upper Melamchi (Timbu)", "lat": 28.00, "lon": 85.55},
        ],
    },
    {
        "id": "trishuli_betrawati",
        "published_mean_q_m3s": None,
        "river": "Trishuli",
        "station": "Betrawati",
        "country": "Nepal",
        "station_lat": 27.970,
        "station_lon": 85.185,
        "approx_area_km2": 4110,
        "why": "Transboundary from Tibet, hydropower cascade, GLOF and landslide risk.",
        "era5_points": [
            {"name": "Syabrubesi (mid catchment)", "lat": 28.16, "lon": 85.33},
            {"name": "Kerung (upper, Tibet)", "lat": 28.45, "lon": 85.25},
        ],
    },
    {
        "id": "seti_pokhara",
        "published_mean_q_m3s": None,
        "river": "Seti Gandaki",
        "station": "Pokhara",
        "country": "Nepal",
        "station_lat": 28.210,
        "station_lon": 83.985,
        "approx_area_km2": 600,
        "why": "May 2012 debris flood from Annapurna IV rock-ice avalanche; city of Pokhara downstream.",
        "era5_points": [
            {"name": "Upper Seti (Kharapani)", "lat": 28.35, "lon": 84.00},
        ],
    },
    {
        "id": "bhotekoshi_barhabise",
        "published_mean_q_m3s": None,
        "river": "Bhote Koshi",
        "station": "Barhabise",
        "country": "Nepal",
        "station_lat": 27.785,
        "station_lon": 85.895,
        "approx_area_km2": 2400,
        "why": "Added: transboundary GLOF corridor from Tibet (GLOF events in 1981 and 2016), "
        "the archetype case for an edge sensor layer.",
        "era5_points": [
            {"name": "Kodari (border)", "lat": 27.97, "lon": 85.96},
            {"name": "Nyalam (upper, Tibet)", "lat": 28.20, "lon": 86.00},
        ],
    },
    {
        "id": "kunhar_garhi_habibullah",
        "published_mean_q_m3s": None,
        "river": "Kunhar",
        "station": "Garhi Habibullah",
        "country": "Pakistan",
        "station_lat": 34.400,
        "station_lon": 73.380,
        "approx_area_km2": 2400,
        "why": "Added: small snow-fed Kaghan valley catchment with flash floods (Balakot 2022), "
        "comparable in size to the Nepal catchments.",
        "era5_points": [
            {"name": "Kaghan (mid catchment)", "lat": 34.78, "lon": 73.52},
            {"name": "Naran (upper Kunhar)", "lat": 34.95, "lon": 73.75},
        ],
    },
    {
        "id": "rasuwa_bhotekoshi",
        "published_mean_q_m3s": None,
        "river": "Bhote Koshi (Rasuwa, Kyirong)",
        "station": "Rasuwagadhi",
        "country": "Nepal",
        "station_lat": 28.276,
        "station_lon": 85.378,
        "approx_area_km2": 2100,
        "why": "Added: the Rasuwa Bhote Koshi flows from Kyirong (Tibet) past Rasuwagadhi into the Trishuli "
        "at Syaphrubesi. Site of the 8 July 2025 glacial lake outburst and the 26 August 2026 flash flood. "
        "Not the Sindhupalchok Bhote Koshi (bhotekoshi_barhabise), which is a different river.",
        "era5_points": [
            {"name": "Kyirong valley (upper catchment, Tibet)", "lat": 28.55, "lon": 85.30},
        ],
    },
]
