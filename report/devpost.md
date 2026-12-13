# Himal Siren 
**Tagline:** Himal Siren: offline-first flash flood and glacial lake outburst warnings for the mountain villages that national systems don't reach.

## Inspiration

I come from Sindhupalchok, where people I closely know have been caught in floods and lost their lives in a matter of seconds. As a computer science student studying thousands of miles away, I felt I could only do so much and raise so much awareness. So I decided to take the solution into my own hands.

When this hackathon asked for solutions to real problems, one of the biggest problems to strike my country couldn't help but cross my mind: 26 August 2026, when a flash flood tore down the Bhote Koshi in Rasuwa, not far from home. In a single day, colorful, lovely villages turned into a dreadful grey disaster, left with nothing but mud and the souls of the people who lived there.

In a flood like this, a second is worth more than a million. So I decided to build Himal Siren, a system that gives mountain villages the warning they never got, even when the network goes down.

If only someone could have told them. So I decided to be the one who could.

## What it does

Himal Siren warns mountain villages about floods on two timescales. A cloud model forecasts river flow and the chance of a flood 1 to 3 days ahead for 11 river basins. Small solar-powered river sensors run a tiny AI model that spots sudden surges every 15 minutes and sound sirens, loudspeakers and SMS in Nepali, Urdu, Pashto and English. If the internet, the cloud or the radio mesh fails, each layer keeps working on its own. A sensor that goes silent while the river is rising is treated as a warning, and a sensor about to be swept away sends one last packet.

## How we built it

- **Data:** GloFAS v4 river discharge (1997 to May 2025) and ERA5 rainfall, snowfall, soil moisture and temperature from the Open-Meteo APIs, with caching, validation and a check of every river cell against published mean flows.
- **Cloud model:** LightGBM regressors and a flood classifier with strict no-leakage features, thresholds tuned only on validation years, conformal 80% intervals, and three baselines (persistence, climatology, a rainfall rule).
- **Edge model:** a 1D CNN trained on SYNTHETIC river-sensor data driven by real ERA5 rain, quantised to int8 TensorFlow Lite (6,992 bytes) and exported as a C header for an ESP32 sketch with LoRa.
- **Alert engine:** four levels with hysteresis and three degraded modes; message templates in four languages.
- **Delivery:** FastAPI endpoints and a static web demo with event and edge replays.

## Results (test period 2020 to May 2025, never used for training or tuning)

- 1-day discharge forecasts beat persistence in 10 of 11 basins (median NSE 0.964 vs 0.959).
- The flood classifier detected 67% of 81 floods (median lead 3 days). **A seasonal climatology baseline scores higher on our event metric (CSI 0.59 vs 0.34)** but is on alert on 15.7% of days vs 4.6%.
- GloFAS underestimates the 2022 Swat flood by about 26 times and does not show the 2026 Rasuwa flood at all: daily global models cannot see these floods, which is why the edge layer exists.
- SYNTHETIC edge scenarios based on Swat 2022, Melamchi 2021 and Rasuwa 2026 give the village 45 to 135 minutes of WARNING before the water arrives.

## Challenges we ran into

- The floods we cared most about are invisible in global data, so we had to change what the cloud model is for and build the edge layer around that.
- Our first edge simulation warned a village 15 minutes too late, because the upstream sensor was destroyed between two readings. Burst mode fixed it.
- Free API limits, a missing snow depth variable, and a TensorFlow Lite converter that needed the legacy Keras API.

## Accomplishments that we're proud of

- An honest evaluation: baselines everywhere, held-out basins, bootstrap intervals, and a published list of what the system misses, including where a simple baseline beats us.
- An int8 model that fits easily on a 5-dollar class microcontroller (estimate, to verify).

## What we learned

A good flood model is not enough when the flood arrives in 30 minutes and the network is gone. The design has to start from what fails.

## What's next for Himal Siren

A hardware pilot in one valley with an upstream and a village node; validation against real gauges with DHM; native-speaker review of every message; conformal intervals that hold in floods.

## Respect

The 26 August 2026 Rasuwa flood took 1,451 lives and left 5,705 people missing as of 22 September 2026 (UNICEF Nepal Humanitarian Situation Report No. 5, citing NDRRMA). We refer to it to understand the problem, not to claim our system would have changed that day.

## Team and contributions

- **Salina Giri:** concept and problem framing, data pipeline, system architecture, ML forecasting models and evaluation, edge layer and firmware design, Nepali alert messages, report writing.
- **Zakaria Shahruri:** data pipeline, system architecture, video production, and publishing (YouTube, Devpost uploads).

## Built With

python, lightgbm, tensorflow-lite, esp32, lora, fastapi, open-meteo, github-pages, sentinel-2, playwright