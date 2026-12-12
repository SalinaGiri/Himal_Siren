# Sources

Every external fact used in the report, README or demo must be listed here with a URL, or be
marked "estimate, to verify" where it is used. Retrieved December 2026.

## Data and APIs

| Fact | Source |
|---|---|
| Open-Meteo Flood API (GloFAS daily river discharge) | https://open-meteo.com/en/docs/flood-api |
| Open-Meteo Historical Weather API (ERA5) | https://open-meteo.com/en/docs/historical-weather-api |
| Free tier limits (600 calls/min, 5,000/hour, 10,000/day) | https://open-meteo.com/en/pricing |
| Call weighting by locations, days and variables | https://openmeteo.substack.com/p/weather-data-for-multiple-locations |
| GloFAS v4 `consolidated_v4` record on Open-Meteo runs 1997-01-01 to 2025-05-31 | Checked directly against the API on 2026-12-13 (request logged in `data/raw`); not a published statement |

## Published long-term mean flows (GloFAS cell verification)

Used in `results/cell_verification.md`. Wikipedia infobox values are secondary sources: estimate,
to verify against WAPDA (Pakistan) and DHM (Nepal) records before the report relies on them.

| Station | Mean flow | Source |
|---|---|---|
| Swat at Munda (downstream of Chakdara, includes Panjkora) | 280 m3/s | https://en.wikipedia.org/wiki/Swat_River |
| Kabul near Nowshera | 800 m3/s | https://en.wikipedia.org/wiki/Kabul_River |
| Chitral at Chitral City gauge | 292 m3/s | https://en.wikipedia.org/wiki/Chitral_River |
| Chitral, about 7 MAF/yr runoff (about 270 m3/s) from 11,400 km2 | | https://agris.fao.org/search/en/records/647240ed08fd68d546002db6 |
| Hunza at Danyor bridge (above Gilgit confluence) | 323 m3/s | https://en.wikipedia.org/wiki/Hunza_River |
| Bagmati at Khokana, 2007 validation period only | 15 m3/s | https://elibrary.tucl.edu.np/handle/123456789/14640?mode=full |
| Melamchi River mean annual flow (station not stated) | 9.7 m3/s | https://en.wikipedia.org/wiki/Melamchi_River |
| Trishuli at Betrawati: catchment 4,110 km2, records 1977 to 2019 (no mean found) | | https://dhm.gov.np/assets/vendors/fileman/Uploads/Published_Station_List_2019_Final1.pdf |
| Seti at Pokhara, Bhote Koshi at Barhabise, Kunhar at Garhi Habibullah | none found | |

## Station locations and catchment areas

Station coordinates and catchment areas in `src/himal_siren/data/basin_specs.py` are
**estimate, to verify**. They locate the GloFAS search neighbourhood only; the GloFAS cell is
then picked by rule from the data (see `data/basins.yaml`).

## Historical floods used in the known-event check

### Pakistan floods, July to August 2010 (Swat, Kabul at Nowshera, Chitral)
- Deluge of 29 July 2010, worst since independence: https://www.aljazeera.com/features/2010/8/6/a-disaster-pakistan-could-ill-afford
- Munda headworks (Swat) failed on 29 July under roughly 450,000 cusecs: https://www.himalmag.com/khyber-pakhtunkhwa-left-high-and-wet/
- Nowshera inundated by the Kabul River: https://www.aljazeera.com/features/2010/8/2/swat-is-bent-and-broken
- Record 274 mm in 24 h at Peshawar; fatalities: https://en.wikipedia.org/wiki/2010_Pakistan_floods
- ReliefWeb disaster page: https://reliefweb.int/disaster/fl-2010-000141-pak

### Melamchi debris flood, 15 June 2021
- Date (15 June at Melamchi Bazaar, with intense rain from 14 June), landslide-dam breach mechanism: https://en.wikipedia.org/wiki/2021_Melamchi_flood
- ICIMOD rapid assessment: https://www.icimod.org/?p=34677
- Melamchi mean annual flow 9.7 m3/s, maximum 289 m3/s; estimated 2021 flood discharge of about
  2,893 m3/s at the Melamchi town segment (2024 flood study): https://ideas.repec.org/a/spr/nathaz/v120y2024i12d10.1007_s11069-024-06645-7.html
- AGU Landslide Blog, landslide-dam break flood: https://blogs.agu.org/landslideblog/2021/06/21/melamchi-a-landslide-dam-break-flood-in-nepal-last-week/
- Note: sources disagree on the date (14, 15 or 16 June). We use 15 June at Melamchi Bazaar and a
  window of 13 to 19 June.

### Swat flood, late August 2022
- Swat at Khwazakhela 227,899 cusecs (about 6,450 m3/s; 1 cusec = 0.0283 m3/s) on 26 Aug 2022,
  provincial emergency advisory reported by Dawn: https://dawn.com/news/1706887
- Swat at Khwazakhela receded from 246,000 to 32,000 cusecs by 28 Aug (FFC report below).
- Swat at Munda headworks 260,000 cusecs on 27 Aug 2022 (Dawn; URL to verify, the search result did not show the article text): https://www.dawn.com/news/1706974
- Federal Flood Commission daily situation report, 28 Aug 2022: https://ffc.gov.pk/wp-content/uploads/2022/08/DFSR-28-08-2022.pdf
- Federal Flood Commission daily situation report, 29 Aug 2022: https://ffc.gov.pk/wp-content/uploads/2022/08/DFSR-29-08-2022.pdf
- Note: we did not find a published peak discharge at Chakdara itself.

### Kathmandu valley / Bagmati flood, 27 to 28 September 2024
- World Weather Attribution analysis: https://www.worldweatherattribution.org/rapid-urbanisation-and-climate-change-key-drivers-o
- ICIMOD, more than 340 mm in under three days in parts of the valley: https://www.icimod.org/?p=68982
- Bagmati at Khokana 6.16 m, 2.16 m above danger level; deaths: https://www.dawn.com/news/1861932
- ReliefWeb disaster page: https://reliefweb.int/disaster/fl-2024-000177-npl

### Seti River debris flood, Pokhara, 5 May 2012
- Rock and ice avalanche from Annapurna IV, not a GLOF: https://science.nasa.gov/earth/earth-observatory/making-sense-of-nepals-seti-river-disaster-82937
- Mechanism (avalanche into a rockfall-dammed reservoir, hyperconcentrated flow): https://meetingorganizer.copernicus.org/EGU2014/EGU2014-12448-2.pdf
- ReliefWeb situation report: https://reliefweb.int/report/nepal/updates-flooding-seti-river-situation-report-01
- Note: the death toll differs between sources (about 72 per NASA, lower figures elsewhere).

### Rasuwa Bhote Koshi glacial lake outburst, 8 July 2025

- Kathmandu Post, 11 July 2025, "Supraglacial lake outburst in Tibet caused Bhotekoshi flooding":
  https://kathmandupost.com/province-no-3/2025/07/11/supraglacial-lake-outburst-in-tibet-caused-bhotekoshi-flooding
  Facts used: flood on Tuesday morning at Rasuwagadhi (the date 8 July 2025 is inferred from "Tuesday");
  cause a supraglacial lake outburst in Tibet at about 5,150 m, about 36 km upstream of Rasuwagadhi
  (Department of Hydrology and Meteorology preliminary analysis; ICIMOD); at least 9 dead and 19
  unaccounted for (Nepal Police, as reported on 11 July 2025); the Friendship Bridge was swept away.

### Rasuwa flash flood, 26 August 2026 (Bhote Koshi into the Trishuli)

- UNICEF Nepal Humanitarian Situation Report No. 5, 22 September 2026 (read directly from the PDF):
  https://www.unicef.org/media/184566/file/Nepal-Humanitarian-Situation-Report-No.5,-22-September-2026.pdf
  (identical file also at https://www.unicef.org/nepal/media/31591/file/Nepal-Humanitarian-Situation-Report-No.5,-22-September-2026.pdf).
  Facts used, all "as of 22 September 2026": government authorities reported 1,451 deaths and 5,705
  people missing (the report cites NDRRMA, "Rasuwa-Bhotekoshi Flood: Search, Rescue and Relief
  Response, Situation Report #21", 22 September 2026). 84,270 people affected, including 32,021
  children and 1,854 persons with disabilities, in 17 municipalities across 6 districts (Flash Appeal
  estimates of 4 September 2026; the report notes numbers may change).
- WMO news, "Flood tragedy in Nepal highlights cross-border and cascading risks", updated 27 August 2026:
  https://wmo.int/media/news/flood-tragedy-nepal-highlights-cross-border-and-cascading-risks
  Facts used: preliminary trigger an avalanche of ice and rocks in the Tibet Autonomous Region of
  China near the Nepal border, under investigation by ICIMOD and partners; debris possibly entered
  the Lende Khola (a Bhote Koshi tributary), a temporary landslide dam not confirmed; persistent heavy
  rainfall in Nepal over the preceding ten days; the Trishuli at Galchhi rose by up to 9 m within 30
  minutes and by 7 m at Malekhu; several Trishuli gauges were damaged or washed away.
- UN Nepal / OCHA Flash Update No. 3, 28 August 2026:
  https://nepal.un.org/sites/default/files/2026-09/Nepal_Rasuwa_Flood_Flash_Update_3_28_August_2026.pdf
  Facts used: flash floods swept down the Trishuli corridor into Rasuwa, Nuwakot, Dhading and Gorkha
  districts on 26 August 2026. The time of day is not stated in any source we could read, so all
  timings in the SYNTHETIC edge scenario C are design choices (estimate, to verify).
- Not readable from this machine (recorded for transparency): ICIMOD press release
  https://www.icimod.org/press-release/major-flash-flood-sweeps-through-nepals-rasuwa-district-raising-fears-of-further-downstream-flooding/
  (HTTP 403), the Copernicus GloFAS news page (empty response) and an ADRC PDF (TLS error). Search
  summaries suggest ICIMOD's view of the origin may differ from the WMO preliminary account; we
  therefore describe the trigger only as "preliminary" and "under investigation".

## Related work and the 2026 warning chain

- Mongabay, Abhaya Raj Joshi, "During Nepal floods, decentralized, community-based warning saved lives",
  3 September 2026 (read directly):
  https://news.mongabay.com/2026/09/during-nepal-floods-decentralized-community-based-warning-saved-lives/
  Facts used: the Bhotekoshi/Trishuli flood started near Gyirong in China; in areas nearest the border
  "everything happened in just seven minutes"; DHM learned about the flood from a call by a local
  official; official SMS alerts went out only in Nepali and, per a University of Geneva researcher,
  lacked exact locations, severity and actionable instructions; in some downstream areas the SMS was
  not timely; DHM's legal mandate covers forecasting and warning, not ordering evacuation (DHM
  official Binod Parajuli); a head teacher in Nuwakot evacuated about 900 students after phone calls
  shortly before the flood arrived. (The article's casualty figures, as of 3 September, are older than
  and differ from the UNICEF figures we use.)
- WMO, "Reducing flood casualties in Nepal" (last updated 17 March 2025, read directly):
  https://wmo.int/site/science-action/water-resource-monitoring-and-management/reducing-flood-casualties-nepal
  Facts used: DHM introduced Flood Forecasting and Early Warning Services in 2016 as a community-based
  system, now extended through SMS, social media, radio, television and email; the South Asian Flash
  Flood Guidance System extended the scope to flash floods in 2018.
- UNDP Pakistan, GLOF-II project page (HTTP 403, could not be read; URL to verify):
  https://www.undp.org/pakistan/projects/scaling-glacial-lake-outburst-flood-glof-risk-reduction-northern-pakistan
  Used only for: a UNDP and Ministry of Climate Change project installing early warning systems
  (weather stations, water level gauges, warning posts) in valleys of Gilgit-Baltistan and Khyber
  Pakhtunkhwa (from search summaries, to verify).
- "Global prediction of extreme floods in ungauged watersheds", Nature, 2024 (title from search results)
  (page behind a login redirect, not read; details to verify): https://www.nature.com/articles/s41586-024-07145-1
  Used only for: AI river forecasting for ungauged basins at global scale (Google Flood Hub).
- ICIMOD community-based flood early warning (HTTP 403, could not be read; URL to verify):
  https://icimod.org/success-stories/chapter-1/a-sustainable-model-of-community-based-flood-early-warning
  Used only for: the existence of community-based flood early warning systems in Nepal built with DHM.

## Satellite imagery (Sentinel-2)

- Earth Search STAC API (Element 84), https://earth-search.aws.element84.com/v1, collection sentinel-2-l2a, public COGs on AWS (no account).
- Before: scene S2B_45RUM_20251130_0_L2A, acquired 2025-11-30 05:10 UTC.
- After: scene S2C_45RUM_20261130_0_L2A, acquired 2026-11-30 05:10 UTC.
- Both have no cloud or cloud shadow inside our box (lon 85.31 to 85.41, lat 28.145 to 28.29),
  checked from each scene's SCL classification band. True colour B04/B03/B02, one shared linear stretch.
- Credit: "Contains modified Copernicus Sentinel data 2025/2026". Copernicus Sentinel data are free and open.
- Positions of Rasuwagadhi and Syaphrubesi used for the markers: estimate, to verify.

## Hardware facts

- ESP32 on-chip SRAM of 520 KB: Espressif ESP32 Series Datasheet,
  https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf (URL to verify;
  not fetched during this build).
- Node and gateway prices in the report are estimates, to verify. No supplier prices were checked.

## Facts mentioned in basin descriptions, not yet sourced (estimate, to verify)

- Bhote Koshi GLOF events in 1981 and 2016.
- Balakot / Kunhar flash floods in 2022.
- Shisper and Batura glacier GLOF history in the Hunza.
