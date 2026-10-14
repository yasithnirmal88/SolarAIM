# Detection threshold study

Recorded 2026-10-14 from `backend/` against the Phase 4 dev stores
(local days 2026-09-01 to 2026-09-27). Command:

    uv run python scripts/detection_threshold_study.py

The script loads readings once, replays `eligibility`, `outcome`, and
`transition` in memory, and writes nothing to either database. Output follows.

## vallibel-dolahena-plant-1

- Timezone: Asia/Colombo
- Local days: 2026-09-01 .. 2026-09-27 (27)
- Windows: 3888; daylight: 1585 (264.2 h, irradiance >= 200 W/m2)
- Readings loaded: 1275459
- Baseline version: 1
- Monitored strings: 214; faulted: 54 (every 4th by inverter code, string code)
- Fault: 10:00 local for 2 h (12 windows each day). Current is multiplied on [start, end), the same rule as the mock.
- Held fixed: zero_current_a=0.2, zero_current_sibling_min_a=1, high_current_ratio=1.4, low_current_high_severity_ratio=0.5, stale_tolerance_minutes=15, confirmation cycles=2
- The baseline was built from the same days (in-sample), so false-alert counts are a lower bound.

Flags/h and alerts/h sum `flagged` and `confirmed` effects on monitored strings over daylight windows. Faulted share alerted is the share of faulted string-days with a `confirmed` effect during the fault. Median cycles to alert counts fault windows from the start until that effect. False alerts/day counts `confirmed` effects on unfaulted monitored strings in daylight, divided by local days. A factor of `none` scales nothing, so every monitored string is unfaulted.

| Ratio | Factor | Flags/h | Alerts/h | Faulted share alerted | Median cycles to alert | False alerts/day |
|---|---|---|---|---|---|---|
| 0.60 | none | 167.81 | 34.19 | - | - | 334.52 |
| 0.60 | 0.9 | 167.24 | 34.02 | 22.3% | 3 | 251.30 |
| 0.60 | 0.7 | 169.54 | 35.08 | 40.1% | 4 | 251.07 |
| 0.60 | 0.5 | 171.24 | 40.99 | 90.5% | 2 | 250.59 |
| 0.60 | 0.0 | 168.59 | 39.05 | 90.9% | 2 | 250.74 |
| 0.70 | none | 203.73 | 41.75 | - | - | 408.44 |
| 0.70 | 0.9 | 203.21 | 42.03 | 32.4% | 4 | 307.22 |
| 0.70 | 0.7 | 209.38 | 45.89 | 72.7% | 5 | 307.00 |
| 0.70 | 0.5 | 203.95 | 47.38 | 90.5% | 2 | 306.52 |
| 0.70 | 0.0 | 203.30 | 46.47 | 90.9% | 2 | 306.56 |
| 0.80 | none | 251.04 | 61.58 | - | - | 602.48 |
| 0.80 | 0.9 | 251.78 | 62.09 | 46.0% | 4 | 453.04 |
| 0.80 | 0.7 | 253.05 | 67.71 | 90.2% | 3 | 452.81 |
| 0.80 | 0.5 | 248.63 | 65.72 | 90.3% | 2 | 452.33 |
| 0.80 | 0.0 | 249.25 | 65.55 | 90.9% | 2 | 452.33 |

Ineligibility is counted once on the stored currents. It does not depend on the ratio or the fault factor. Evaluations: 979776. Eligible: 321573.

| Reason | Count |
|---|---|
| not_monitored | 147744 |
| stale | 242636 |
| no_reading | 34128 |
| invalid_value | 0 |
| no_environment | 16008 |
| night | 200756 |
| inverter_not_producing | 2385 |
| insufficient_baseline | 14546 |

Faulted string-days that only refreshed an alert already open before the fault, and did not emit a new `confirmed` during it: 0.60/0.9: 26; 0.60/0.7: 30; 0.60/0.5: 30; 0.60/0.0: 26; 0.70/0.9: 30; 0.70/0.7: 30; 0.70/0.5: 31; 0.70/0.0: 26; 0.80/0.9: 30; 0.80/0.7: 33; 0.80/0.5: 34; 0.80/0.0: 26.
