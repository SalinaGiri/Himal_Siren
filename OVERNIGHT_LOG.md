# Overnight log

Decisions, deviations from the build prompts, and instructions carried forward. Newest at the
bottom of each section. Times are Shanghai time, 2026-12-13.

## Prompt 0: setup (done, 01:30)

- Repo layout, `pyproject.toml`, `Makefile` (data, features, train, evaluate, edge, demo, report,
  test, all), `CLAUDE.md` with the 7 rules, seeds in `himal_siren.config`.
- Later Makefile targets fail loudly ("not implemented yet") so `make all` can never skip a step.
- **Python 3.11 is not installed** (system has 3.9.6, no Homebrew). Installing `uv` to get 3.11
  was not approved in this session. Development is running in a temporary `.venv` on Python 3.9;
  code avoids 3.10+ syntax. `make setup` expects `python3.11`. To do: install Python 3.11 and
  rebuild `.venv` before Prompt 3 (LightGBM, TensorFlow).

## Prompt 1: data pipeline

### Data constraints found (checked against the API)

- **GloFAS v4 on Open-Meteo starts 1997-01-01, not 1990.** The reanalysis (`consolidated_v4`)
  ends 2025-05-31; after that `seamless_v4` serves forecasts, which we do not treat as
  observations. Discharge record: 1997-01-01 to 2025-05-31 (28.4 years, still above 25).
- **Prompt 2 split change:** train 1997 to 2014 (not 1990 to 2014), validation 2015 to 2019,
  test 2020 to 2025-05-31. Kathmandu Sept 2024, Swat Aug 2022 and Melamchi June 2021 are all in
  test. Encoded in `config.py` (TRAIN_*, VAL_*, TEST_*).
- ERA5 is fetched from 1996-01-01 (one spin-up year), not 1990, to save API quota.
- Free tier is 600 weighted calls/min, 5,000/hour, 10,000/day, and long requests count as many
  calls. The downloader paces on estimated weight, caches every chunk, waits out minute and hour
  limits, and stops cleanly on the daily limit (re-run `make data` to resume).

### GloFAS cell selection (deviation from the prompt)

- The prompt said: pick the highest mean discharge cell within 0.15 deg. Doing that literally
  picked the wrong river in several basins (Kunhar got the Jhelum, Bhote Koshi got another river,
  Hunza got Hunza plus Gilgit below the confluence, Melamchi got the Indrawati).
- Rule used instead: river cells are those with mean flow >= 10% of the neighbourhood maximum;
  take the river cell nearest the station. 10% rather than 15% so the Kunhar (13% of the
  adjacent Jhelum) still counts. Hunza has one documented manual override (last Hunza-only cell
  above the Gilgit confluence). The highest-flow cell is still recorded in `data/basins.yaml`.

### Adjustments requested after the known-event check (01:45)

1. **Cell verification (done).** Search widened to 0.3 deg. Top 5 cells by mean flow, plus the
   selected cell, compared with published long-term mean flows: `results/cell_verification.md`,
   embedded in `data/basins.yaml`, sources in `report/sources.md`.
   - In every basin the top-5 cells are downstream of a confluence or on a bigger river (Indus,
     Jhelum, Gilgit, Sun Koshi). The nearest-river-cell choice is the main stem in all 10.
   - **Swat:** the 252 m3/s 2022 peak is not a wrong cell. The selected cell is the Swat main
     stem (about 98 m3/s annual mean, 2017 to 2019). Even the cell below the Panjkora confluence
     is only about half the 280 m3/s published at Munda. GloFAS runs low on the Swat.
   - Verified (GloFAS/published within 0.5 to 2): Kabul at Nowshera (0.6), Hunza at Danyore (0.5,
     at the edge).
   - **Flagged:** Chitral (main stem but about 4x low), Melamchi (about 3.4x high; published value
     may be for the upstream intake), Bagmati (published figure is a 2-year thesis record),
     Swat (published figure is for Munda, downstream). Trishuli, Seti, Bhote Koshi and Kunhar:
     no published mean found, unverified.
   - Source for the 228,000 cusecs Swat 2022 figure (227,899 cusecs at Khwazakhela, 26 Aug
     2022): https://dawn.com/news/1706887 , now in `report/sources.md`.
2. **Prompt 3 changes (binding when Prompt 3 runs):**
   - Forecast backtest hero events: use events GloFAS actually captures (Kabul at Nowshera 2022,
     Pakistan 2010 where visible, and others found in the test period by the event catalog).
     Swat 2022 and Melamchi 2021 stay in the evaluation and failure analysis, but they are not
     the forecast hero figures.
   - "GloFAS vs reported reality" figure for Swat 2022 and Melamchi 2021: built now as part of
     `make data`: `figures/glofas_vs_reported.png`, numbers in `results/glofas_vs_reported.json`.
     This is a key Problem-section figure.
3. **Rainfall-driven flash flood risk index (built, runs in `make data`).**
   `src/himal_siren/features/flash_index.py`. Intensity (max of 1 h and 24 h rain percentiles,
   day t, observed) plus antecedent soil moisture (day t-1). Percentile thresholds per basin from
   training years 1997 to 2014 only, fixed in advance (HIGH: intensity >= 99 and antecedent >= 75;
   ELEVATED: >= 95 and >= 50). Leakage tests in `tests/test_flash_index.py`. Output:
   `results/flash_index_case_study.md/json`, a qualitative case study (not tuned on the
   events), with how often the index fires in ordinary years as false-alarm context.
4. **Prompt 4 changes (binding when Prompt 4 runs):** edge simulator scenarios based on the two
   cases:
   - Scenario A, "Swat 2022 type": rapid rainfall-driven surge. Real hourly ERA5 rain from the
     Swat 2022 window into the linear-reservoir model, scaled to the reported magnitude; the
     sensor sees a steep rise over a few hours with matching rainfall.
   - Scenario B, "Melamchi 2021 type": landslide-dam breach. Moderate monsoon rain, then a
     sudden pulse with no matching rainfall (the dam fails), large sediment-laden surge, and the
     node nearest the breach washed away (tests "silence is a signal").
   - Both clearly labelled SYNTHETIC, with the real event only as the template.

## Status and results

(updated below as the run finishes)
