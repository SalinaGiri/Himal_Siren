# Overnight log

Decisions, deviations from the build prompts, and instructions carried forward. Newest at the
bottom of each section. Times are Shanghai time, 2026-12-13.

## HANDOFF (read this first)

Latest working tag: **v4-report-draft** (also v0-safety-net, v1-models, v2-edge, v3-demo). Tasks a, b and d are done; task c (video) is in progress, see below. Everything on main is committed
and `pytest` passes (102 tests at the last full run). The report, devpost and README render with
`make report` and pass the number-traceability check (results/number_check.json).

### Video module: exact state

Done (src/himal_siren/report/video.py):
- Scene list of 11 scenes, 2:45 total, each with on-screen HTML and narration as Jinja templates
  filled from results/*.json (no hand-typed numbers). Scenes: title, 26 Aug 2026 remembrance (UNICEF
  figures with date and source), satellite before/after (real Sentinel-2, credited), what the data
  saw, reality gap, architecture, live demo edge replay C (SYNTHETIC label on screen), live demo
  event replay Trishuli 2024, results (including "a seasonal baseline beats us on CSI"), on the
  device (SYNTHETIC), next steps with your quote.
- `python -m himal_siren.report.video --scripts-only` writes report/video/video_slides.html,
  report/video_script.md and report/voiceover_script.md (with timestamps and words per minute;
  all scenes 108 to 159 wpm).
- Renderer: deterministic frame capture (Web Animations API time control, demo sliders driven per
  frame through the iframe), Playwright screenshots piped to ffmpeg (libx264, 1920x1080, 30 fps).
  Preview frames checked by eye: slides, demo iframes, Devanagari all render correctly.

Done since the first handoff:
- 5-second news-footage slot right after the hook (placeholder card, no narration). Two versions:
  report/video.mp4 (2:45, no slot) and report/video_with_news_slot.mp4 (2:50).
  report/video_script.md has start and end columns for both versions.
- scripts/script_to_srt.py (subtitles from the video_script.md table, either version) and
  scripts/add_voiceover.sh (trim silence, loudnorm -16 LUFS, pad audio to the video length, burn
  subtitles -> report/video_final.mp4 or video_final_with_news_slot.mp4). Tested end to end on a
  synthetic clip (two bugs fixed: an apad/-shortest hang and a silent pipefail exit).
- `make video` renders both versions. The MP4 files are git-ignored (large); rebuild with
  `make video`.
- Full render: see "Video render" below for the result.

### Video render

- First full render of report/video.mp4 succeeded (2:45.00, 1920x1080, 30 fps). Frame check found
  the demo message cards flickering at every slider step (the fade-in restarted on each redraw);
  fixed in demo/app.js. The slot version failed once because the first run's web server kept its
  port; fixed (server_close, address reuse). Output now forced to standard-range yuv420p.
- Re-render of BOTH versions after these fixes: DONE (`make video`, exit 0).
  report/video.mp4 2:45.00 (29 MB) and report/video_with_news_slot.mp4 2:50.00 (30 MB),
  1920x1080, 30 fps, H.264 yuv420p. Frame check: title, slot card, satellite, demo scenes with the
  reviewed Nepali EVACUATE card rendering correctly, numbers slides. No voice-over yet (silent).


How to finish the video (Salina): record report/voiceover_script.md in one take, then run
`scripts/add_voiceover.sh voice.m4a` (and `--with-slot` for the version with news footage; pause
5 s after the title line). To use real news footage, replace the slot in an editor or tell the
next session which licensed clip to cut in.

### Remaining tasks, in priority order

a. Rerun `make edge` so results/edge_scenarios.json carries the new Nepali texts (the demo already
   re-renders messages from the current templates), rebuild the demo, tag **v3-demo**.
b. DRAFT marking check, final QA pass/fail list, "3 weakest points" in this log, re-render the
   report, tag **v4-report-draft**. Keep the report at 12 pages (Salina: 12 is fine).
c. Video: code complete; check the rendered files (see "Video render") and record the voice-over.
d. Investigate why climatology beats the model on event CSI (test: 0.59 vs 0.34), on the
   VALIDATION split only: threshold choice, a model plus climatology blend, the event and
   false-alarm definitions. Change final test results only if justified on validation, and report
   both before and after.

## Salina, check this (most important first)

1. **Rasuwa 2026 wording and figures.** Casualty figures come only from UNICEF Nepal Sitrep No. 5
   (1,451 deaths and 5,705 missing, "as of 22 September 2026", citing NDRRMA Sitrep #21), read
   directly from the PDF. The trigger is described only as "preliminary ... under investigation"
   (WMO, 27 Aug 2026), because ICIMOD's page could not be read and may differ. Please read every
   sentence about this event for tone and accuracy.
2. **Inspiration** is your text, verbatim (report/inspiration.md, included in report and devpost;
   a script check confirms it is identical in both). The Sindhupalchok sentence I added is in
   Section 2 of the report: please check its wording ("the district the author of this project
   comes from").
3. **Nepali messages:** your WATCH, WARNING and EVACUATE texts are used verbatim. They name no river,
   so the river name is not in Nepali messages any more (English still names it). The Nepali
   ALL_CLEAR is still my draft and is flagged as such. The English translations in the report are
   mine: please check them. Urdu and Pashto remain machine drafts.
8. **Satellite box** is about 10 km wide by 15 km tall (lon 85.31 to 85.41, lat 28.145 to 28.29),
   a little larger than 8 to 12 km, because Rasuwagadhi and Syaphrubesi are about 13 km apart.
9. **Report is 12 pages** (target was 8 to 10); you said 12 is fine, so nothing was cut.
4. **Python 3.9, not 3.11.** Installing a newer Python (uv) was blocked by the permission system;
   everything is built and tested on 3.9 in `.venv`. `make setup` still says 3.11.
5. **Cell verification:** Chitral and Melamchi cells MISMATCH published mean flows; Trishuli, Seti,
   Sindhupalchok Bhote Koshi, Kunhar and Rasuwa Bhote Koshi are unverified (no published mean found).
   See results/cell_verification.md.
6. **Edge results are SYNTHETIC** throughout (simulated sensors driven by real ERA5 rain).
   Scenario timings for Rasuwa (surge at 03:00 UTC, 45 min travel) are design choices, not facts.
7. **LightGBM needed a manual libomp fix** on this Mac (copied from sklearn, see Failures). A fresh
   machine with Homebrew `libomp` will not need it.

Latest working tag: **v0-safety-net** (also v1-models at 1957f7b, v2-edge at 0304bae).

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

## Phase A and B progress (02:30 to 03:00)

- Edge layer committed (f7e5e46), firmware sketch (dab40dd), API (d09364a), diagrams (2303fcc).
- ERA5 download finished at 02:49 (all 90 chunks, within the daily budget); `make data` rerun from
  cache with the 0.3 deg verification, Rasuwa basin, reality gap. Data tests: all pass.
- **Rasuwa Bhote Koshi basin added** (`rasuwa_bhotekoshi`, cell 28.325, 85.375, about 5 km upstream
  of Rasuwagadhi on the Kyirong valley axis). Unverified: no published mean flow found. Its ERA5
  primary point snaps to the same 0.25 deg cell as Trishuli's (28.50, 85.25).
- **Rasuwa what-was-seen case** (results/rasuwa_case.json, figures/rasuwa_what_was_seen.png).
  Both events are after the GloFAS reanalysis ends, so discharge is `seamless_v4`
  (forecast-driven), labelled everywhere. Daily GloFAS and ERA5 show no signal for either event.
  Caveat: seamless_v4 flow sits above the reanalysis 2-year level for the whole month at the Rasuwa
  cell, so "exceeds_q2" there is a product mismatch, not a warning signal.

### Failures and fallbacks

- ERA5 `soil_moisture_0_to_7cm` has tiny negative values (to -0.004) at the Kabul point on 266
  days: clipped at 0 in aggregation (reanalysis artifact). Test kept strict.
- **ERA5 snow depth is null everywhere** on Open-Meteo `era5` (all 55 chunks that carry it).
  Training failed on the all-NaN columns. Fallback: dropped snow-depth features, added
  `snowfall_sum_30d_lag1` (snowpack proxy, t-1). New test fails if any feature is all NaN.
- Edge scenario A (Swat type) never reached danger even with ERA5 rain x3 (peak stage 2.03 m vs
  2.52 m danger). Decision: stop scaling ERA5 and instead insert a labelled SYNTHETIC design storm
  (3 h burst on 26 Aug 2022), choosing the smallest total from a fixed grid that reaches danger.
- Edge scenario B (Melamchi type) warned 15 min AFTER danger: the upstream node was destroyed
  within one 15-min sample, so it never reported a rise and the silence rule could not fire.
  Decision: add **burst mode** (node pings every minute, transmits at once on a 0.3 m rise above
  its last report; threshold fixed a priori, not tuned). Its false alarms are measured on the
  SYNTHETIC test set and reported next to the other detectors. Firmware: see firmware/README.md.

## Status and results

(updated below as the run finishes)

### Salina's three additions (done by 03:06)

1. **Inspiration:** stored verbatim in report/inspiration.md and inserted into report and devpost
   (commit fa1d59b). Sindhupalchok connection: one sentence in report Section 2.
2. **Nepali messages:** verbatim (commit 01d363a), review status "reviewed by a native speaker";
   ALL_CLEAR still flagged draft. Noto Sans Devanagari (OFL) bundled in report/fonts and
   demo/fonts; verified embedded in the PDF and rendered correctly (conjuncts included) in the
   report table and the demo. The demo now re-renders messages from the current templates, so it
   cannot show stale text.
3. **Sentinel-2 before/after** (commit 52716e5). Earth Search STAC, sentinel-2-l2a. Window Oct to
   Nov was enough (no widening). Chosen scenes: before S2B_45RUM_20251130_0_L2A (2025-11-30 05:10
   UTC), after S2C_45RUM_20261130_0_L2A (2026-11-30 05:10 UTC); 0% cloud or shadow inside the box
   by the SCL band. Same day of year and time, so the lighting matches. **Damage is visible:**
   the bright active channel is much wider along the whole reach (fresh sediment, scoured banks),
   most clearly near Rasuwagadhi and the Syaphrubesi confluence. Stated as a visual reading, not a
   measurement. A white patch on the right of the 2026 image is seasonal snow; the caption says so.

### Bugs found and fixed in this block

- demo.json contained bare NaN (invalid JSON): the whole demo failed to load. Fixed; the build now
  refuses NaN (allow_nan=False).
- Map markers were invisible: a global svg CSS rule also hit Leaflet's marker layer. Scoped.
- Edge scenarios: a destroyed node could still send burst packets after the water fell; and lead
  times were taken from the first-ever alert rather than the alert in force at danger onset
  (scenario B showed a misleading 1,440 min). Both fixed before any number went into the report.

### Task d: why climatology beats the model on event CSI (VALIDATION only)

Script: src/himal_siren/models/investigate_climatology.py, output results/climatology_investigation.json.
The test split is not read. Variants chosen by the same pre-registered rule (min 10 x misses + false
alarm episodes on validation).

- Not a test fluke: on validation climatology also wins (CSI 0.62 vs 0.26; cost 35 vs 193).
- Cause: climatology's chosen threshold is the grid minimum (0.025), i.e. "on alert for the whole
  high-flow season" (17% of days). That is about 1.1 alert episodes per basin-season, which overlaps
  every flood window, so it hits almost everything and counts almost no false alarms. The model's
  alerts fragment into 2.3 episodes per basin-season, each non-overlapping one a false alarm.
  Climatology wins most where floods are one-day events in very regular monsoon seasons
  (Melamchi, Rasuwa, Seti, Trishuli, Barhabise: CSI 0.80 to 0.86 vs 0.13 to 0.40).
- Hysteresis (holding the model's alert k days): cost 193 to 50 at k = 7 and CSI 0.51, but the
  chosen threshold falls to 0.025 and alert days rise to 13%: it becomes climatology.
- Blends w x model + (1 - w) x climatology: best w = 0.25 (cost 43), still worse than pure
  climatology (35). Max-CSI threshold for the model (information only): CSI 0.38 at 0.40.
- If every false-alert DAY counted instead of every episode, the ranking reverses: cost 475
  (model) vs 3,046 (climatology) on validation.
- **Decision: no change to final test results.** Nothing beats climatology on validation under the
  pre-registered rule, and switching the metric after seeing test results would be post-hoc. The
  finding is about the metric: episode-based scoring rewards blanket seasonal alerts. The report
  already reports both views (CSI and alert-day burden). Before/after: unchanged (test CSI model
  0.34, climatology 0.59). Suggested future work: pre-register a cost that includes false-alert
  days, agreed with the community, and use climatology as the seasonal prior (WATCH) with the
  model choosing the days (WARNING).

## Final QA (Prompt 6)

| Check | Result | Evidence |
|---|---|---|
| Fresh clone + `make all` + `make test` | PASS | fresh `git clone` in the scratchpad, sharing only the cached raw API responses (data/raw) and the venv: `make all` exit 0, 102 tests passed, and results/metrics.json, edge_metrics.json and backtest.json are byte-identical to the main copy. Not tested: a cold run without the API cache (hours, rate-limited) |
| Every number in report, devpost, README traces to results/*.json | PASS | `make report` runs report/check_numbers.py: 0 unexplained numbers (results/number_check.json). Whitelist: design constants, section numbers, "18650" battery format |
| No em dashes anywhere | PASS | grep over all tracked text files: none (the test that checks messages now uses a — escape) |
| Every external fact has a source in report/sources.md | PASS with caveats | items we could not open are marked "URL to verify" (ICIMOD, UNDP GLOF-II, Nature, ESP32 datasheet); prices and power figures are "estimate, to verify" |
| Everything synthetic is labelled synthetic | PASS | edge sections, tables, figures, demo tab, video scenes and the design storm in scenario A all say SYNTHETIC |
| DRAFT marking | PASS | report title, devpost title, README title, demo header badge, video corner mark |
| Nepali messages render (PDF, demo, video) | PASS | Noto Sans Devanagari embedded in the PDF; demo and video frames checked by eye |

## The 3 weakest points a judge could attack, and how the report answers them

1. **"Your cloud model is scored against a model (GloFAS), and GloFAS misses the very floods you
   care about."** The report says this in the Summary, Section 2 (reality-gap table: about 26x and
   60x underestimates) and Section 10. It repositions the cloud layer as days-ahead context for
   large floods and makes the edge layer the answer for fast floods. Validation against DHM gauges
   is the first roadmap item. Remaining exposure: 2 basins mismatch published mean flows and 5 are
   unverified (Section 6).
2. **"The edge results are all simulated and the firmware has never run on hardware."** Labelled
   SYNTHETIC everywhere; the simulator is driven by real ERA5 rain; detectors are compared with a
   simple rate-of-rise baseline; the burst threshold was fixed a priori, not tuned; the pilot plan
   starts in shadow mode, measuring false alarms on real data before sirens go live. Remaining
   exposure: no power measurements and no compiled firmware.
3. **"A day-of-year climatology beats your ML model on your own event metric."** Reported in the
   Summary, Section 8.2 and the README table, with alert burden (15.7% vs 4.6% of days),
   probabilistic skill (BSS, PR-AUC) and a validation-only investigation showing that
   episode-based scoring rewards blanket seasonal alerts; no change was made to the test results.
   Remaining exposure: a judge may still prefer the simpler method; the report's answer is "use
   both: climatology for the season, the model for the days".
