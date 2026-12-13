# Himal Siren 
Offline-first flash flood and glacial lake outburst flood (GLOF) early warning for small mountain
catchments in Nepal and northern Pakistan. Entry for the Global AI & Robotics Hackathon 2026.

- **Cloud layer:** LightGBM forecasts of daily discharge and 2-year flood exceedance 1 to 3 days ahead
  from GloFAS v4 and ERA5, for 11 basins.
- **Edge layer:** ESP32 river nodes run a 6,992-byte int8 surge model and relay over
  LoRa to sirens, loudspeakers and SMS in Nepali, Urdu, Pashto and English. Keeps working when the internet
  and cloud are down. **Edge results are SYNTHETIC** (simulated sensors driven by real ERA5 rain).

## Key results (test period, generated from results/*.json)

| | Model | Best baseline |
|---|---|---|
| Median NSE, 1 day ahead | 0.964 | persistence 0.959 |
| Flood POD | 0.67 | climatology 0.79 |
| Flood CSI | 0.34 | climatology 0.59 (climatology wins) |
| Share of days on alert | 4.6% | climatology 15.7% |

Full results, limitations and sources: `report/report.pdf`, `report/sources.md`.

## Reproduce

```
make setup   # Python venv (built and tested on 3.9; target 3.11)
make all     # data > features > train > evaluate > edge > demo > report
make test
```

Data come from the Open-Meteo Flood and Archive APIs (free tier, cached under data/raw). The first run
downloads about 10 years of chunks per point and can take hours because of rate limits.

## Layout

`src/himal_siren/` (data, features, models, edge, alerts, api, demo, report), `results/` (all metrics,
JSON), `figures/`, `report/`, `firmware/` (ESP32 sketch, not yet compiled on hardware), `demo/` (static
site), `tests/`.

## Run the demo and API

```
make demo && python -m http.server -d demo 8000     # open http://localhost:8000
PYTHONPATH=src uvicorn himal_siren.api.app:app       # http://localhost:8000/docs
```

## Team and contributions

- **Salina Giri:** concept and problem framing, data pipeline, system architecture, ML forecasting models and evaluation, edge layer and firmware design, Nepali alert messages, report writing.
- **Zakaria Shahruri:** data pipeline, system architecture, video production, and publishing (YouTube, Devpost uploads).