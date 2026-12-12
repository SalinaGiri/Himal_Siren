# Himal Siren

Offline-first flash flood and glacial lake outburst flood (GLOF) early warning for small mountain
catchments in Nepal and northern Pakistan. Entry for the Global AI & Robotics Hackathon 2026
(ML & AI domain). Deliverable: a written Solution Report judged offline by academics on
(1) problem understanding and originality, (2) technical architecture and system design,
(3) real-world feasibility. Deadline: Dec 13, 2026 12:00 PKT (07:00 UTC).

## Architecture in one paragraph

Cloud layer: ML forecasts of daily river discharge and flood exceedance 1 to 3 days ahead from
rainfall, snow, soil moisture and discharge history (GloFAS reanalysis + ERA5 via Open-Meteo).
Edge layer: ESP32 river sensors run a tiny int8 model that detects surges locally and relays
over a LoRa mesh to sirens, loudspeakers and SMS in Nepali, Urdu and Pashto. It keeps working
when the internet and the cloud are down.

## Non-negotiable rules

1. **No data leakage.** A feature for day t only uses data up to t-1. The single documented
   exception is observed rainfall (and other ERA5 meteorology) for day t itself, which is allowed
   because it is measured before the day t+1..t+3 forecast is issued; any such feature must be
   named and documented as "uses day t". Flood thresholds, scalers and any tuning are fit on the
   training period only.
2. **The test period and held-out basins are never used for model selection or threshold
   tuning.** Use the validation split for that.
3. **Never invent, round up or hand-type a metric.** Every number in the report and README is
   generated from `results/*.json` by script.
4. **Always compare against simple baselines** (persistence, climatology, rainfall threshold
   rule). If the model loses to a baseline anywhere, report it.
5. **Clearly label anything synthetic as synthetic.**
6. **Do not use em dashes anywhere in docs or report text.** Use commas, colons, parentheses or
   "to".
7. **External facts need a source.** Prices, dates of historical floods and any external facts
   must have a source URL in `report/sources.md`, or be marked "estimate, to verify".

## Layout

- `src/himal_siren/` package: `data/` (download, cache, validation), `features/`, `models/`,
  `edge/`, `alerts/`, `api/`.
- `data/raw/` cached API responses (parquet), `data/processed/` tidy tables, `data/basins.yaml`.
- `results/` all metrics as JSON (the only source of numbers), `figures/`, `report/`,
  `firmware/` (ESP32), `demo/` (static site).
- `tests/` pytest.

## Conventions

- Python 3.11, `make setup` then `make all`. `make all` must reproduce everything from scratch.
- Fixed random seeds everywhere: use `himal_siren.config.SEED` and `set_seeds()`.
- All dates and daily aggregation in UTC (matches GloFAS daily means).
- Units: discharge m3/s, precipitation and rain mm, snowfall cm, snow depth m, temperature C,
  soil moisture m3/m3.

## Data facts that constrain the design (checked against the API, Dec 2026)

- GloFAS v4 on the Open-Meteo Flood API starts 1997-01-01, not 1990. The reanalysis
  (`consolidated_v4`) ends 2025-05-31; later values in `seamless_v4` are forecasts, so we use
  `consolidated_v4` only. Discharge record: 1997-01-01 to 2025-05-31.
- ERA5 is fetched from 1996-01-01 (one year of spin-up for rolling features), not 1990, because
  there is no discharge to pair with earlier years and the free API has a daily call budget.
- The Open-Meteo free tier is limited to 10,000 weighted calls per day; long multi-year requests
  count as many calls. The downloader caches every chunk so re-runs resume where they stopped.
