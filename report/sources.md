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

## Facts mentioned in basin descriptions, not yet sourced (estimate, to verify)

- Bhote Koshi GLOF events in 1981 and 2016.
- Balakot / Kunhar flash floods in 2022.
- Shisper and Batura glacier GLOF history in the Hunza.
