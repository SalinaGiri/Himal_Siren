# Himal Siren: offline-first flash flood and glacial lake outburst warning for mountain villages 
**Solution Report, Global AI & Robotics Hackathon 2026, ML & AI domain.** 
## Summary

Himal Siren is a two-layer early warning system for small, steep river valleys in Nepal and northern Pakistan. A **cloud layer** forecasts daily river discharge and the chance of exceeding the 2-year flood level 1 to 3 days ahead, using LightGBM on GloFAS v4 discharge and ERA5 meteorology for 11 basins (6 in Nepal, 5 in Pakistan). An **edge layer** of low-cost ESP32 river sensors runs a 6.8 KB int8 neural network, watches for sudden surges every 15 minutes, and relays alerts over a LoRa mesh to sirens, mosque and temple loudspeakers and SMS in Nepali, Urdu, Pashto and English. When the internet, the cloud, or the mesh fail, each layer below keeps working on its own.

Three findings shape the design. (1) Daily global products **cannot see** the floods that kill people in these valleys: GloFAS peaked at 252 m3/s at Chakdara during the August 2022 Swat flood, against a reported 6,453 m3/s upstream, an underestimate of about 26 times. (2) On the floods GloFAS does represent, our model beats persistence on 1-day discharge forecasts in 10 of 11 basins (median NSE 0.964 vs 0.959), and detects 67% of 2-year floods in a test period it never saw; **but a simple seasonal climatology baseline scores better on our event metric** while being on alert 3 times as many days. We report this rather than hide it. (3) Fast surges from glacier and landslide failures need sensors in the river, not better daily models. In simulation (clearly labelled SYNTHETIC), an upstream node that sends a last packet as it is destroyed buys a village 45 to 135 minutes of warning.

## 1. Why this matters: 26 August 2026, Rasuwa

On 26 August 2026 a flash flood and debris flow came down the Bhote Koshi from near the Nepal-China border and into the Trishuli, sweeping through Rasuwa, Nuwakot, Dhading and Gorkha districts (UN Flash Update No. 3). The trigger is still under investigation; WMO reported a preliminary finding of an avalanche of ice and rocks on the Tibetan side, with ICIMOD and partners investigating. The Trishuli at Galchhi reportedly rose by as much as nine metres within 30 minutes, and several river gauges along the Trishuli were damaged or washed away (WMO, 27 August 2026). **As of 22 September 2026, government authorities reported 1,451 deaths and 5,705 people missing** (UNICEF Nepal Humanitarian Situation Report No. 5, citing the National Disaster Risk Reduction and Management Authority). The year before, on 8 July 2025, a glacial lake outburst in Tibet had already destroyed the Friendship Bridge at Rasuwagadhi on the same river (Kathmandu Post, 11 July 2025). All sources are listed in report/sources.md.

We open with this event because it is the clearest picture of the problem we are trying to help with, not because a hackathon project could have prevented it. We cannot know what any system would have changed on that day, and we make no such claim.

<img src="../figures/rasuwa_what_was_seen.png" alt="What daily GloFAS and ERA5 rainfall saw" style="width:66%">

<p class="fig">Figure 1. Daily GloFAS discharge (operational seamless_v4 series, which is forecast-driven, because the reanalysis ends in May 2025) and ERA5 rainfall around the 2025 and 2026 Rasuwa floods (red lines). Neither shows the floods.</p>

<img src="../figures/rasuwa_before_after.png" alt="Before and after" style="width:70%">

<p class="fig">Figure 2. The Bhote Koshi valley from Rasuwagadhi to Syaphrubesi, 30 November 2025 and 30 November 2026 (Sentinel-2, same season and time of day, same contrast stretch). After the flood the bright active channel is much wider along the whole reach, consistent with fresh sediment and scoured banks (our visual reading, not a measurement). The white patch on the right of the 2026 image is seasonal snow. Contains modified Copernicus Sentinel data 2025/2026. Scene IDs in report/sources.md.</p>

What the global data saw: at our Rasuwa Bhote Koshi cell, daily GloFAS discharge on 26 August 2026 was 122 m3/s, 0.98 times the median of the previous month: no signal. ERA5 rainfall in the three days up to the flood was 12.4 mm, around the 70th percentile of the training years: no rainfall trigger either. The 2025 outburst looks the same (1.56 times the prior median). A surge that starts as ice, rock or a lake failing above the border, with no unusual rain, is invisible to daily models by construction. The only thing that can see it in time is something in or next to the river, upstream, that keeps working when the network does not. That is the edge layer of Himal Siren.

## Inspiration

I come from Sindhupalchok, where people I closely know have been caught in floods and lost their lives in a matter of seconds. As a computer science student studying thousands of miles away, I felt I could only do so much and raise so much awareness. So I decided to take the solution into my own hands.

When this hackathon asked for solutions to real problems, one of the biggest problems to strike my country couldn't help but cross my mind: 26 August 2026, when a flash flood tore down the Bhote Koshi in Rasuwa, not far from home. In a single day, colorful, lovely villages turned into a dreadful grey disaster, left with nothing but mud and the souls of the people who lived there.

In a flood like this, a second is worth more than a million. So I decided to build Himal Siren, a system that gives mountain villages the warning they never got, even when the network goes down.

If only someone could have told them. So I decided to be the one who could.

## 2. Problem understanding

**Close to home.** Two of our basins, the Melamchi and the Bhote Koshi at Barhabise, are in Sindhupalchok, the district the author of this project comes from.

**Who is at risk.** Villages, hydropower sites, roads and bridges on the floors of narrow Himalayan and Hindu Kush valleys, often within 10 to 60 minutes of travel time below the places where floods start (estimate, to verify). Many have patchy mobile coverage, and the power and telecom networks fail in exactly the storms that cause floods.

**Three kinds of flood, three timescales.**

| Flood type | Typical warning time available | What can see it | Example in this report |
|---|---|---|---|
| Large monsoon or snowmelt floods on bigger rivers | days | global hydrological models, daily rainfall forecasts | Kabul at Nowshera 2022, Trishuli July 2024 |
| Cloudburst flash floods in small catchments | hours | rainfall intensity with wet soils, river sensors | Swat 2022 (as a template) |
| Glacial lake outbursts, landslide-dam breaches, ice-rock avalanches | minutes | only sensors in the river upstream | Melamchi 2021, Rasuwa 2025 and 2026 |

**The reality gap.** We checked what GloFAS v4, the global flood model behind many national systems, shows for two well documented floods.

<img src="../figures/glofas_vs_reported.png" alt="GloFAS vs reported" style="width:66%">

<p class="fig">Figure 3. GloFAS daily discharge vs reported peak flows. Reported values are sourced in report/sources.md.</p>

| Flood | Reported peak | Where | GloFAS peak at our cell | Underestimate |
|---|---|---|---|---|
| swat_2022 (2022-08-26) | 6,453 m3/s (227,899 cusecs) | Swat at Khwazakhela (upstream of Chakdara) | 252 m3/s | about 26x |
| melamchi_2021 (2021-06-15) | 2,893 m3/s (about 2,893 m3/s (estimate in a 2024 flood study)) | Melamchi River at the Melamchi town segment | 48 m3/s | about 60x |

Neither flood even crossed GloFAS's own 2-year level at our cells. This is not a criticism of GloFAS, which is designed for large rivers at a 0.05 degree grid and daily steps; it is the reason a cloud model trained on GloFAS cannot, on its own, warn for the floods that matter most in these valleys.

## 3. What is original

1. **Two layers that fail independently.** The cloud layer gives days of notice for large floods; the edge layer gives minutes of notice for surges. An alert engine combines them and degrades gracefully: cloud + mesh (mode A), mesh only (mode B), each node alone with its own siren (mode C).
2. **Silence is a signal.** A river sensor that stops reporting while the water was rising is treated as evidence of a dangerous surge, not as missing data. In the SYNTHETIC test set this rule flagged 12 of 13 washed-away nodes within 2 hours.
3. **Burst mode, a last packet before destruction.** Between its 15-minute reports, the node pings the river every minute and transmits at once if the water rose 0.3 m. This was added after our first simulation showed an upstream node being destroyed before it could report anything (Section 8.5).
4. **Honest evaluation by design.** No leakage (features for day t use data up to t-1, except observed rainfall on day t, documented), thresholds fit only on training years and tuned only on validation years, three baselines everywhere, held-out basins, bootstrap confidence intervals, and a published list of the floods the system misses.
5. **Built for the places it serves.** Messages in Nepali, Urdu, Pashto and English, rendered from templates by the alert level; solar-powered sensor nodes under 64 KB of model memory; a static demo that runs from a phone without a server.

## 4. Related work and the gap

- **National services.** Nepal's Department of Hydrology and Meteorology (DHM) has run flood forecasting and early warning services since 2016, reaching people by SMS, social media, radio, television and email, and added flash flood guidance in 2018 (WMO). In Pakistan, a UNDP and Ministry of Climate Change project has installed early warning systems in glacial valleys of Gilgit-Baltistan and Khyber Pakhtunkhwa (UNDP, to verify).
- **Community-based systems.** ICIMOD and DHM have built community-based flood early warning systems in which upstream caretakers and simple sensors warn villages downstream by phone and siren (ICIMOD, to verify).
- **Global models.** GloFAS and AI river models (such as the global ungauged-basin model behind Google Flood Hub, Nature 2024) give days of notice on rivers, at daily resolution.
- **What 26 August 2026 showed.** Reporting after the Rasuwa flood (Mongabay, 3 September 2026) found that the flood started near Gyirong in China; that DHM learned of it from a phone call by a local official; that official SMS alerts went out only in Nepali and lacked locations, severity and instructions; that DHM has no legal authority to order evacuations; and that informal phone calls saved lives, including about 900 students evacuated from a school in Nuwakot. Near the border, "everything happened in just seven minutes".

**The gap Himal Siren addresses.** Daily models cannot see minute-scale surges; national SMS depends on a forecaster learning about the flood and on networks that may be down; community systems depend on people being awake and reachable. Himal Siren adds an automatic upstream sensor that keeps working offline, a last-packet burst mode, silence-as-signal, messages that say what to do in the languages people speak, and a cloud layer that sets the context days ahead. It is meant to feed the existing chain (DHM, local disaster committees, community volunteers), not to replace it. For villages within minutes of the border no system can give much warning; the gain is for the communities further down the valley.

## 5. System architecture

<img src="../figures/architecture.png" alt="Architecture" style="width:86%">

<p class="fig">Figure 4. Himal Siren architecture. Red dashed paths keep working when the network fails.</p>

**Cloud layer.** Daily ingestion of GloFAS v4 discharge and ERA5 rainfall, snowfall, soil moisture and temperature (Open-Meteo APIs); leakage-safe features; LightGBM regressors for discharge 1, 2 and 3 days ahead; quantile models calibrated with split-conformal prediction for 80% intervals; and a classifier for "exceeds the 2-year level in the next 1 to 3 days". A FastAPI service exposes `/forecast`, `/alerts`, `/backtest`, `/edge/simulate`, `/validation` and `/health`.

**Edge layer.** An ESP32 LoRa board with an ultrasonic or radar stage sensor, solar panel and battery. Every 15 minutes it takes a median of 5 pings, keeps an 8-hour window in RTC memory, and runs a tiny 1D CNN (int8, 1697 parameters, 6,992 bytes) that scores "danger level within the next 2 hours". Between reports it checks the river every minute for burst mode. It sends readings and scores over LoRa to a village gateway, and drives its own siren relay when it can no longer hear the gateway (3 missed acknowledgements). The firmware sketch is in `firmware/` (written, not yet compiled on hardware).

**Alert engine.** Four levels: NORMAL, WATCH, WARNING, EVACUATE. Escalation is immediate; de-escalation is one level at a time after a hold period, so a flickering score cannot switch sirens on and off. The cloud alone can raise at most WARNING: a 1 to 3 day forecast is not an evacuation order. EVACUATE needs evidence from the river.

**Messages.** The engine renders a message for each level change in the languages of the area. The Nepali messages below were written and reviewed by a native speaker on our team; Urdu and Pashto messages are machine drafts that still need native review.

| Level | Nepali message (reviewed) | English translation |
|---|---|---|
| WATCH (सतर्क) | <span class="ne">सावधान! खोलाको पानी बढ्दैछ। तयार रहनुहोस् र खोला नजिक नजानुहोस्। थप सूचनाको लागि सुन्दै रहनुहोस्।</span> | Be careful! The river water is rising. Stay ready and do not go near the river. Keep listening for more information. |
| WARNING (चेतावनी) | <span class="ne">चेतावनी! खोलामा बाढी आउने खतरा छ। कागजात, औषधि र जरुरी सामान तयार राख्नुहोस्। बालबालिका, वृद्ध र अपाङ्गता भएका व्यक्तिलाई सुरक्षित ठाउँमा सार्न सुरु गर्नुहोस्।</span> | Warning! There is a danger of flooding in the river. Keep documents, medicines and essential items ready. Start moving children, older people and people with disabilities to a safe place. |
| EVACUATE (तुरुन्त सुरक्षित स्थानमा जानुहोस्) | <span class="ne">खतरा! बाढी आउँदैछ। अहिले नै अग्लो ठाउँमा जानुहोस्। सामान छोड्नुहोस्, ज्यान बचाउनुहोस्। खोला र पुल नजिक नजानुहोस्।</span> | Danger! A flood is coming. Go to high ground right now. Leave your belongings, save your life. Do not go near the river or bridges. |

**Design decisions and alternatives considered.**

| Decision | Alternatives considered | Why we chose it |
|---|---|---|
| LightGBM on engineered features | LSTM over raw sequences | 114,158 rows and 133 training floods: small data, fast, explainable with SHAP, easy to audit for leakage |
| One model for all basins, scaled by training mean flow | one model per basin | more floods to learn from; allows the leave-one-basin-out test |
| Threshold chosen by a cost ratio on validation years | fixed probability of 0.5 | a missed flood costs far more than a false alarm; the ratio is explicit and can be changed by the authority |
| Tiny 1D CNN, int8, on the node | thresholds only; send raw data to the cloud | works with no network; we also keep the simple rate-of-rise rule as a baseline and as a fallback |
| LoRa mesh | GSM only; satellite | GSM fails in storms; LoRa needs no operator and reaches several km per hop; satellite is costly per node |
| Cloud can raise at most WARNING | let the cloud evacuate | a 1 to 3 day forecast is not precise enough to move people; evacuation needs river evidence and the authority's decision |

<img src="../figures/degraded_modes.png" alt="Degraded modes" style="width:60%">

<p class="fig">Figure 5. Alert levels and degraded modes.</p>

## 6. Data

| Basin | Country | River at station | GloFAS cell verification |
|---|---|---|---|
| swat_chakdara | Pakistan | Swat at Chakdara | partly verified: published figure is for Munda (downstream of Chakdara, includes the Panjkora); selected/published = 0.35 |
| kabul_nowshera | Pakistan | Kabul at Nowshera | verified: selected/published = 0.6 |
| chitral_chitral | Pakistan | Chitral (Kunar) at Chitral | MISMATCH: selected/published = 0.23 (outside 0.5 to 2.0) |
| hunza_danyore | Pakistan | Hunza at Danyore | verified: selected/published = 0.5 |
| bagmati_khokana | Nepal | Bagmati at Khokana | partly verified: published figure is for Khokana, 2007 model-validation period only (short record); selected/published = 2.23 |
| melamchi_bazaar | Nepal | Melamchi at Melamchi Bazaar | MISMATCH: selected/published = 3.41 (outside 0.5 to 2.0) |
| trishuli_betrawati | Nepal | Trishuli at Betrawati | unverified: no published mean flow found |
| seti_pokhara | Nepal | Seti Gandaki at Pokhara | unverified: no published mean flow found |
| bhotekoshi_barhabise | Nepal | Bhote Koshi at Barhabise | unverified: no published mean flow found |
| kunhar_garhi_habibullah | Pakistan | Kunhar at Garhi Habibullah | unverified: no published mean flow found |
| rasuwa_bhotekoshi | Nepal | Bhote Koshi (Rasuwa, Kyirong) at Rasuwagadhi | unverified: no published mean flow found |

- **Discharge:** GloFAS v4 reanalysis (consolidated_v4) via the Open-Meteo Flood API, 1997-01-01 to 2025-05-31 (the reanalysis starts in 1997 and ends in May 2025). These are model outputs, not gauge observations: every skill score below is skill at forecasting GloFAS.
- **Meteorology:** ERA5 hourly via the Open-Meteo archive API at one to three points per catchment, aggregated to UTC days. ERA5 snow depth is not available from this API, so we use a 30-day snowfall sum instead.
- **Cell selection:** for each station we searched GloFAS cells within 0.3 degrees, kept those carrying at least 10% of the largest flow nearby (river cells), and chose the nearest. We compared each chosen cell with a published long-term mean flow where one exists. Two basins do not match (Chitral, Melamchi) and five could not be verified; we keep them, flagged, rather than drop inconvenient basins.
- **Quality:** no gaps longer than 3 days, no negative flows, at least 25 years per basin (results/data_quality.md).
- **Splits:** train 1997-01-01 to 2014-12-31, validation 2015-01-01 to 2019-12-31, test 2020-01-01 to 2025-05-31, with a 3-day purge at each boundary. Flood events: discharge above the basin's 2-year level from a Gumbel fit on training years; 133 training, 44 validation and 81 test events.

## 7. Cloud layer: method

**Features** (31): discharge lags (1 to 14 days), rises and rolling statistics, all up to day t-1; rainfall sums over 1 to 30 days and the maximum hourly rain, **including day t** (the single documented exception: rainfall for day t is observed before the t+1 to t+3 forecast is issued); snowfall, soil moisture, temperature and degree-days up to t-1; season; and static basin descriptors. Leakage tests check that changing any future value never changes a past feature.

**Models.** LightGBM (600 trees maximum, early stopping on validation) on log discharge divided by the basin's training mean, so one model serves all basins. Thresholds for alerts were chosen on the validation years only, by minimising C x misses + false alarms; we chose C = 10 because a missed flood can cost lives while a false alarm costs trust (results for C = 5 and 20 are in results/threshold_selection.json).

**Baselines** (same thresholding on validation): persistence (yesterday's flow above the 2-year level), day-of-year climatology (training-year frequency of exceedance), and a rainfall threshold rule (training-year percentile of 3-day rain).

## 8. Results

### 8.1 Discharge forecasts (test 2020-01-01 to 2025-05-31, never used for training or tuning)

| Lead | Median NSE model | Median NSE persistence | Median NSE climatology | Basins where model beats persistence |
|---|---|---|---|---|
| t+1 | 0.964 | 0.959 | 0.801 | 10 of 11 |
| t+2 | 0.957 | 0.926 | 0.801 | 11 of 11 |
| t+3 | 0.940 | 0.894 | 0.801 | 11 of 11 |

The 95% bootstrap interval (resampling basin-years) for the 1-day median NSE is 0.953 to 0.974. The advantage over persistence grows with lead time. The model is weakest on the Bagmati (NSE 0.57), the flashiest of our rivers, where it still far outperforms persistence (0.06). On the Rasuwa Bhote Koshi persistence is slightly better at 1 day (0.964 vs 0.950). Very high NSE values on the largest rivers (Kabul, Swat) were audited for leakage: persistence scores almost as high there, because these daily series are very smooth.

### 8.2 Flood alerts: model vs baselines

| Method | POD | FAR | CSI | False alarms per basin-season | Share of days on alert | False alert days per basin-year | Median lead (days) |
|---|---|---|---|---|---|---|---|
| **LightGBM classifier** | **0.67** | 0.60 | 0.34 | 1.18 | 4.6% | 6.0 | 3 |
| Persistence | 0.22 | 0.36 | 0.16 | 0.53 | 2.5% | 1.2 | 3 |
| Climatology | 0.79 | 0.45 | **0.59** | 0.41 | 15.7% | 40.6 | 4 |
| Rainfall rule | 0.25 | 0.65 | 0.13 | 1.17 | 1.0% | 2.2 | 1 |
| LightGBM, leave-one-basin-out | 0.65 | 0.60 | 0.31 | 1.38 | 5.2% | 8.1 | 3 |

<p class="fig">81 test events. POD: share of events with an alert between 3 days before the start and 1 day before the peak. FAR and false alarms count alert episodes that overlap no event. 95% bootstrap intervals for the model: POD 0.57 to 0.77, FAR 0.51 to 0.69, CSI 0.26 to 0.42.</p>

**The model loses to climatology on CSI, and we report it.** In snowmelt-fed rivers the 2-year level is crossed in the same weeks most summers, so an alert that simply stays on through the high-flow season catches most events with few separate "episodes". The cost is the alert burden: climatology is on alert on 15.7% of all days, with 40.6 days per basin-year on alert outside any flood, against 4.6% and 6.0 for the model. People stop listening to a siren that sounds for half the summer. The model beats persistence and the rainfall rule on POD and CSI, and its probabilities are better than climatology's (Brier skill score 0.38, precision-recall AUC 0.64 vs 0.18). A practical system should use both: climatology to set the season, the model to pick the days. We checked this on the validation years only (results/climatology_investigation.json): climatology's best threshold there is the lowest on our grid (0.025), giving 1.1 alert episode per basin-season against 2.3 for the model. Holding the model's alerts for 7 days raises its validation CSI from 0.26 to 0.51, but only by making it alert almost as often as climatology, and no blend of the two beats climatology under our pre-registered cost. We therefore kept the test results as they are.

**Unseen rivers.** Trained without a basin and tested on it, the model keeps a similar POD (0.65) but beats persistence on discharge in only 7 of 11 basins (median NSE 0.934). It still uses the held-out river's own training-period mean flow for scaling, so this is "a new river with some history", not a truly ungauged one.

**Uncertainty.** Conformal 80% intervals cover 78.5% of test days overall, but only 40.4% of days above the 2-year level: the intervals are too narrow exactly when it matters. This is a known limitation of a single, global calibration and is listed in Section 10.

<img src="../figures/threshold_tradeoff.png" alt="Threshold trade-off" style="width:55%">

<p class="fig">Figure 6. Probability of detection vs false alarm ratio on the validation years, and the thresholds chosen for each cost ratio.</p>

### 8.3 Backtests: floods it caught and floods it missed

| River and peak | Peak vs 2-year level | First alert | Lead |
|---|---|---|---|
| kabul_nowshera 2022-08-30 | 1.02x | none (missed) | none |
| bagmati_khokana 2024-09-28 | 1.07x | none (missed) | none |
| rasuwa_bhotekoshi 2024-07-11 | 1.80x | 2024-07-04 | 7 days |
| rasuwa_bhotekoshi 2021-08-14 | 1.62x | 2021-07-07 | 38 days |
| trishuli_betrawati 2024-07-12 | 1.61x | 2024-07-05 | 7 days |
| hunza_danyore 2021-07-26 | 1.57x | 2021-07-25 | 1 day |

The two showcase floods we had hoped to use (Kabul at Nowshera, August 2022; Bagmati, September 2024) were **missed**: both only just crossed the 2-year level in GloFAS, and the model's probability stayed below the threshold. The long leads on some monsoon events reflect events that last for weeks, not a week of skill. Swat 2022 and Melamchi 2021 cannot be backtested at all, because GloFAS does not show them (Section 2).

<img src="../figures/backtest_trishuli_betrawati_2024-07-12.png" alt="Backtest" style="width:62%">

<p class="fig">Figure 7. Trishuli, July 2024 (test period). Note that the 1-day forecast follows the sharp peak a day late: daily models are slow on fast rises.</p>

### 8.4 A rainfall flash flood index (qualitative case study)

For flash floods that GloFAS misses, we built a simple index from rainfall intensity (1-hour and 24-hour, day t) and antecedent soil moisture (day t-1), with thresholds set on training-year percentiles and never tuned on any event. Results are a case study, not a skill score:

| Event | Basin | Highest level on or before the reported date | First ELEVATED or HIGH | ELEVATED or HIGH days per year (training) |
|---|---|---|---|---|
| melamchi_2021 | melamchi_bazaar | ELEVATED | 2021-06-12 | 24.2 |
| swat_2022 | swat_chakdara | ELEVATED | 2022-08-20 | 18.2 |
| swat_2022 | kabul_nowshera | HIGH | 2022-08-20 | 16.6 |

The index reached ELEVATED before both floods, but ELEVATED happens on many days every year, so on its own it is a reason to watch, not to evacuate.

### 8.5 Edge layer (all results SYNTHETIC)

**SYNTHETIC.** We have no real sensor data. We simulate river nodes driven by **real** ERA5 hourly rainfall for 5 basins, with a two-reservoir rainfall-runoff model, a rating curve, sensor noise, drift, packet loss, battery dropouts, nodes washed away, and random outburst pulses. Seasons are split by year exactly like the cloud layer. These numbers show that the pipeline works and how detectors compare; they are not field performance.

| Detector (SYNTHETIC test seasons) | Events | POD | False alarms per node-month | Median lead (min) |
|---|---|---|---|---|
| int8 CNN on the ESP32 (6,992 bytes) | 60 | 0.32 | 1.01 | 60 |
| Same model, float32 | 60 | 0.32 | 1.02 | 60 |
| Rate-of-rise rule (baseline) | 60 | 0.30 | 0.40 | 38 |
| Burst-mode packets | 60 | 0.22 | 0.08 | 30 |

The int8 model matches the float model (decision agreement 0.9995, AUC 0.766 vs 0.767) and gives about 22 more minutes of lead than the rate-of-rise rule at a similar detection rate, but with 2.5 times the false alarms. All single-node detectors miss most events: a node sees its own water, and many dangerous rises are too fast for a 15-minute sample. This is why the system relies on **upstream** nodes, silence, and burst packets, and why the cloud's daily context is still useful.

**Scenarios based on real events.** Each uses real ERA5 rain for the real place and dates, with a simulated river, two nodes (U upstream, D at the village) and scripted network failures. All timings are scenario design choices.

| Scenario (SYNTHETIC) | What we simulate | WARNING before danger at the village | EVACUATE before danger |
|---|---|---|---|
| A, Swat 2022 type | ERA5 rain plus a 45 mm, 3-hour SYNTHETIC cloudburst (ERA5 alone never reached danger); cloud down | 135 min | 105 min |
| B, Melamchi 2021 type | breach pulse without rain; U washed away; cloud down, then mesh down | 60 min | 15 min |
| C, Rasuwa 2026 type | surge from across the border with no matching rain; U at the border destroyed; 45 min travel to the village (estimate, to verify) | 45 min | 0 min |

In B and C the upstream node is destroyed within a single 15-minute interval. In our first version it therefore never reported a rise, the silence rule could not fire, and the village was warned only after the water arrived. Burst mode changed this: the node's last packet raises WARNING across the mesh immediately. In C, EVACUATE still comes only when the water reaches the village; giving EVACUATE on a large burst alone would add up to 45 minutes, but we have no data to set that threshold and did not tune one on this scenario.

<img src="../figures/edge_scenario_C_rasuwa_2026_type.png" alt="Scenario C" style="width:60%">

<p class="fig">Figure 8. SYNTHETIC scenario C (Rasuwa 2026 type). Real ERA5 rain; simulated river and sensors.</p>

**Fits on the ESP32.** The int8 model is 6,992 bytes, with an upper bound of 1,976 bytes for activations, against 520 KB of SRAM on the ESP32.

## 9. Real-world feasibility

**Bill of materials** (all prices are estimates, to verify; no supplier quotes were checked):

| River node | US$ |
|---|---|
| ESP32 LoRa board (TTGO LoRa32 class) | 20 |
| Waterproof ultrasonic level sensor (radar for wide rivers costs more) | 10 |
| Solar panel 10 W | 15 |
| Two 18650 cells, holder, solar charge controller | 15 |
| IP65 enclosure, antenna, cabling | 15 |
| Mounting pole or bridge bracket, fixings | 25 |
| 12 V siren and relay (village nodes only) | 20 |
| **Total per node** (without siren: 100) | **120** |

| Village gateway | US$ |
|---|---|
| ESP32 LoRa board | 20 |
| GSM/LTE modem with SIM | 35 |
| Amplifier for the mosque or temple loudspeaker | 40 |
| Solar panel 30 W and 12 V battery | 80 |
| Enclosure, mast, antenna | 40 |
| **Total per gateway** | **215** |

**Power budget** (estimate, to verify on hardware). With a dev-board sleep current of 1.0 mA, a 3 s wake every 15 minutes, a LoRa packet each time and a one-minute burst ping, a node uses about 33.7 mAh per day, so two 18650 cells last about 142 days without any sun; a 10 W panel recharges a day's use in minutes of good light. Monsoon cloud makes the battery, not the panel, the real buffer.

**Pilot plan.** 1 valley, 10 river nodes, 2 gateways, 1 monsoon, hardware about 1,630 US dollars (estimate, to verify):
1. Choose the valley with the municipality and DHM; place nodes from the highest safe upstream site (glacier outlet, tributary junction or the border bridge) down to the villages, so each village has at least one node 30 minutes or more upstream where geography allows.
2. Co-design messages, siren patterns and evacuation routes with residents, the municipal disaster committee and Nepal Red Cross or Pakistan Red Crescent volunteers. Run drills before the monsoon.
3. Run the system in "shadow mode" for the first weeks: alerts go to the committee and DHM, not to sirens, so false alarm rates can be measured on real data before sirens are switched on.
4. Evaluate after the season: detection, false alarms per node-month, lead times, battery and uptime, and how people responded.

**Governance.** DHM forecasts and warns but does not order evacuations (Mongabay, 3 September 2026); that power sits with district, provincial and central disaster management committees. Himal Siren therefore sends WATCH and WARNING to the committee and DHM as well as to residents, and EVACUATE follows rules the committee agrees in advance (for example: a burst packet plus silence from the upstream node). In Pakistan the equivalent partners are the provincial disaster management authorities and PMD. Upstream nodes across a border need agreements between governments; where that is not possible, the first node goes at the border on our side, as in scenario C.

**Maintenance and trust.** Nodes report battery and health; silence in dry weather is flagged as maintenance, not danger. A local caretaker per valley checks nodes before the monsoon. False alarms are tracked per village and season, because a system people ignore is worse than none.

**Ethics.** Data on who lives where and who received an alert stays local. The system must never delay or contradict an official order.

## 10. Limitations, threats to validity and mitigations

| Threat | Effect | Mitigation |
|---|---|---|
| Target is GloFAS reanalysis, not gauges | skill is skill at forecasting a model; several cells unverified or mismatched | validate against DHM and WAPDA gauges; flagged cells listed in Section 6 |
| Daily resolution | lead times are whole days; fast floods invisible | the edge layer covers minutes; the cloud sets context only |
| Climatology beats our classifier on CSI | the model is not best on every metric | report alert burden; combine season prior and model |
| Intervals too narrow in floods (coverage 40.4% above the 2-year level) | false confidence at peaks | flow-dependent conformal calibration (next step) |
| Edge data are SYNTHETIC | real noise, debris and failures will differ | shadow-mode pilot before sirens; firmware not yet tested on hardware |
| Translation | wrong or unclear messages | Nepali reviewed by a native speaker; Urdu and Pashto flagged until reviewed |
| Sensor theft and vandalism | silent nodes, false silence alarms | community ownership, caretaker, mounting on bridges or public buildings, health reports separate dry-weather silence from flood silence |
| Alert fatigue | people ignore sirens | cost ratio set with the community, shadow mode, false alarms tracked per village |
| Debris and sediment | sensor fouled or destroyed | radar sensors for debris-prone sites; burst mode and silence rule assume nodes will be lost |

## 11. Roadmap

1. Before the next monsoon: hardware tests of the firmware, power measurements, and a shadow-mode pilot in one valley.
2. Validation against real gauges with DHM; flow-dependent uncertainty; a season-aware alert rule.
3. Native review of Urdu and Pashto messages; cell broadcast and radio as extra channels.
4. Scale to more valleys with municipalities and national agencies.

## 12. AI-use disclosure

This project was built with Claude Code as a pair-programming tool for code, tests, figures and drafts of this report. All numbers come from our own code and results; the Inspiration section and the Nepali messages were written by the team.

## 13. Reproducibility

Everything in this report is generated by `make all` from public data: download with caching, features, models, evaluation, edge simulation, demo and this document. Every number is inserted from results/*.json by script; nothing is typed by hand. Fixed seeds throughout. Code, tests (pytest), firmware and the static demo are in the repository.

**Sources.** See report/sources.md for every external fact, with URLs and access notes.

## 14. Team and contributions

- **Salina Giri:** concept and problem framing, data pipeline, system architecture, ML forecasting models and evaluation, edge layer and firmware design, Nepali alert messages, report writing.
- **Zaharia Shahruri:** data pipeline, system architecture, video production, and publishing (YouTube, Devpost uploads).