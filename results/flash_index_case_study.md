# Rainfall-driven flash flood risk index: qualitative case study

Generated from `results/flash_index_case_study.json`. Thresholds are training-year (1997 to 2014) percentiles per basin, fixed in advance, not tuned on these events. This is a case study, not a skill score.

```
Index for basin b on day t (all thresholds are per-basin percentiles of TRAINING years only,
1997 to 2014; they were fixed before looking at any event and are not tuned on them):
```

| Event | Basin | Case study | Max level up to reported date | First HIGH | First ELEVATED+ | Day-before variant | HIGH days/yr (train) | ELEVATED+ days/yr (train) |
|---|---|---|---|---|---|---|---|---|
| pakistan_2010 | swat_chakdara | context | **HIGH** | 2010-07-28 | 2010-07-28 | HIGH | 3.5 | 18.23 |
| pakistan_2010 | kabul_nowshera | context | **HIGH** | 2010-07-29 | 2010-07-29 | LOW | 2.67 | 16.61 |
| pakistan_2010 | chitral_chitral | context | **HIGH** | 2010-07-29 | 2010-07-29 | LOW | 1.89 | 15.73 |
| melamchi_2021 | melamchi_bazaar | yes | **ELEVATED** |  | 2021-06-12 | ELEVATED | 4.72 | 24.23 |
| swat_2022 | swat_chakdara | yes | **ELEVATED** |  | 2022-08-20 | ELEVATED | 3.5 | 18.23 |
| swat_2022 | kabul_nowshera | yes | **HIGH** | 2022-08-20 | 2022-08-20 | HIGH | 2.67 | 16.61 |
| kathmandu_2024 | bagmati_khokana | context | **HIGH** | 2024-09-27 | 2024-09-26 | HIGH | 4.22 | 24.78 |
| seti_2012 | seti_pokhara | context | **LOW** |  |  | LOW | 4.61 | 21.84 |

Daily detail (7 days before to 1 day after the reported date):

### melamchi_2021 at melamchi_bazaar

| Date | Intensity pctile | Antecedent pctile | Level |
|---|---|---|---|
| 2021-06-08 | 86.1 | 63.6 | LOW |
| 2021-06-09 | 94.4 | 68.3 | LOW |
| 2021-06-10 | 87.3 | 75.1 | LOW |
| 2021-06-11 | 82.9 | 92.5 | LOW |
| 2021-06-12 | 95.6 | 79.5 | ELEVATED |
| 2021-06-13 | 80.7 | 89.4 | LOW |
| 2021-06-14 | 94.9 | 87.7 | LOW |
| 2021-06-15 | 95.8 | 89.8 | ELEVATED |
| 2021-06-16 | 77.4 | 99.0 | LOW |

### swat_2022 at swat_chakdara

| Date | Intensity pctile | Antecedent pctile | Level |
|---|---|---|---|
| 2022-08-19 | 54.8 | 88.9 | LOW |
| 2022-08-20 | 95.1 | 82.3 | ELEVATED |
| 2022-08-21 | 83.6 | 93.1 | LOW |
| 2022-08-22 | 52.7 | 95.6 | LOW |
| 2022-08-23 | 65.6 | 86.5 | LOW |
| 2022-08-24 | 98.7 | 79.1 | ELEVATED |
| 2022-08-25 | 98.9 | 92.8 | ELEVATED |
| 2022-08-26 | 96.1 | 99.6 | ELEVATED |
| 2022-08-27 | 89.8 | 96.5 | LOW |

### swat_2022 at kabul_nowshera

| Date | Intensity pctile | Antecedent pctile | Level |
|---|---|---|---|
| 2022-08-19 | 70.4 | 87.6 | LOW |
| 2022-08-20 | 99.1 | 83.8 | HIGH |
| 2022-08-21 | 91.9 | 85.6 | LOW |
| 2022-08-22 | 90.2 | 95.2 | LOW |
| 2022-08-23 | 88.0 | 91.5 | LOW |
| 2022-08-24 | 96.4 | 89.4 | ELEVATED |
| 2022-08-25 | 99.3 | 87.6 | HIGH |
| 2022-08-26 | 99.1 | 99.3 | HIGH |
| 2022-08-27 | 78.6 | 99.2 | LOW |
