# Baseline parameter study

Recorded 2026-10-12 from `backend/` against the Task 0 data (real reports,
9 inverters, local days 2026-08-27 to 2026-09-27). Command:

    uv run python scripts/baseline_parameter_study.py

The script reads samples once and builds cells in memory per width. It writes
nothing to either database. Output follows.

## vallibel-dolahena-plant-1

- Window: 2026-07-29T18:25:00+00:00 .. 2026-09-27T18:25:00+00:00 (`BASELINE_WINDOW_DAYS=60`)
- Samples used: 939642
- Monitored strings: 214; with data: 214
- Filters: irradiance >= 50.0 W/m2, environment within 10 min, inverter `producing`
- Daylight: bucket >= 200 W/m2

Spread is `(p90 - p10) / median` over qualifying daylight cells. Daylight samples covered is the share of daylight samples whose cell qualifies, which is how often a lookup at that time would hit the string level.

| Width W/m2 | Min samples | Strings with data | Strings with daylight string cell | Daylight cells | Qualifying | Share | Daylight samples covered | Spread median | Spread p90 | Qualifying month 8 | Qualifying month 9 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 6 | 214 | 214 | 71019 | 39784 | 56.0% | 89.6% | 0.672 | 1.465 | 7489 | 32295 |
| 50 | 12 | 214 | 214 | 71019 | 24113 | 34.0% | 73.3% | 0.699 | 1.540 | 1277 | 22836 |
| 50 | 24 | 214 | 214 | 71019 | 9651 | 13.6% | 43.1% | 0.706 | 1.404 | 0 | 9651 |
| 100 | 6 | 214 | 214 | 39561 | 28031 | 70.9% | 96.1% | 0.733 | 1.436 | 9413 | 18618 |
| 100 | 12 | 214 | 214 | 39561 | 19226 | 48.6% | 87.0% | 0.765 | 1.565 | 2782 | 16444 |
| 100 | 24 | 214 | 214 | 39561 | 12342 | 31.2% | 72.4% | 0.763 | 1.627 | 428 | 11914 |
| 200 | 6 | 214 | 214 | 21186 | 17548 | 82.8% | 98.8% | 0.842 | 1.597 | 7704 | 9844 |
| 200 | 12 | 214 | 214 | 21186 | 14952 | 70.6% | 96.1% | 0.883 | 1.615 | 5136 | 9816 |
| 200 | 24 | 214 | 214 | 21186 | 10058 | 47.5% | 86.7% | 0.948 | 1.664 | 1070 | 8988 |
