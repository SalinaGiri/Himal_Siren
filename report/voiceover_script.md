# Voice-over script (2:45, read at a calm pace, about 130 to 150 words per minute)

Record in one take in a quiet room. Pause briefly between scenes. scripts/add_voiceover.sh trims leading and trailing silence, normalises loudness and adds subtitles.

**[0:00 to 0:08] Title** (19 words, 142 wpm)

Himal Siren: offline-first warnings for floods that arrive in minutes, for the mountain villages that national systems don't reach.

**[0:08 to 0:22] 26 August 2026, Rasuwa** (37 words, 159 wpm)

On the twenty-sixth of August 2026, a flash flood and debris flow came down the Bhote Koshi in Rasuwa. As of the twenty-second of September, authorities reported 1,451 deaths and 5,705 people missing. We remember them first.

**[0:22 to 0:34] Satellite view: before and after** (22 words, 110 wpm)

Sentinel-2 images taken a year apart, in the same season, show the river channel widened and scoured from Rasuwagadhi down to Syaphrubesi.

**[0:34 to 0:48] What the data saw** (33 words, 141 wpm)

Daily global data saw almost nothing. River flow on the day was 0.98 times the month before, and rainfall was ordinary. A surge that starts above the border is invisible to daily models.

**[0:48 to 0:58] The reality gap** (18 words, 108 wpm)

Even for the Swat flood of 2022, the global model peaked about 26 times below the reported flow.

**[0:58 to 1:18] Architecture** (53 words, 159 wpm)

So Himal Siren has two layers. In the cloud, LightGBM forecasts floods one to three days ahead. In the river, solar sensors run a tiny AI model and talk over a radio mesh to sirens, loudspeakers and SMS. If the internet or the mesh fails, each node can still sound its own siren.

**[1:18 to 1:44] Demo: edge replay, Rasuwa 2026 type (SYNTHETIC)** (54 words, 125 wpm)

Here is a simulated replay modelled on Rasuwa. The upstream node at the border is destroyed by the surge, but burst mode sends one last packet. The village gets a warning 45 minutes before the water arrives, then an evacuation order in Nepali and English as it arrives, even after the mesh goes down.

**[1:44 to 1:59] Demo: event replay, Trishuli July 2024** (30 words, 120 wpm)

For larger monsoon floods the cloud layer gives days. On the Trishuli in July 2024, a year the model never saw, the first alert came 7 days before the peak.

**[1:59 to 2:17] Results** (37 words, 123 wpm)

Across 81 test floods the model detected 67%, and beat persistence in 10 of 11 basins. A simple seasonal baseline scores higher on our event metric, but it is on alert far more often. We report both.

**[2:17 to 2:30] On the device** (26 words, 120 wpm)

On the device, the model is 6,992 bytes, small enough for an ESP32. All edge results are simulated, so the next step is a real pilot.

**[2:30 to 2:45] Next** (28 words, 112 wpm)

Next: one valley, 10 nodes, one monsoon, with the community, local disaster committees and DHM. In a flood like this, a second is worth more than a million.

