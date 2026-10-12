# ADR-0005: Baseline parameters
Date: 2026-10-12   Status: accepted
## Context
A baseline cell is keyed by `(string, irradiance bucket, local hour, month)` and holds the median, p10, and p90 of string current. `plans/04-detection-rules.md` section 2 gave provisional values: 100 W/m2 buckets, hour-of-day and calendar month keys, 12 samples per cell, a 60-day window. Phase 4 had to test the bucket width and minimum samples on replayed data and record the result.

The data is the real FusionSolar reports for 9 inverters under MDB1, EMI, and SmartLogger: 32 local days, 2026-08-27 to 2026-09-27, backfilled into the telemetry store. August holds 5 of those days. The plant has 214 monitored strings, every one with readings. After the filters (irradiance >= 50 W/m2, an environment row within 10 minutes, inverter `producing`) 939,642 samples remain. There were no alerts, so no reading was excluded.

The study built cells in memory for widths 50, 100, and 200 W/m2 and minimum samples 6, 12, and 24. Daylight means bucket >= 200 W/m2, the provisional evaluation threshold. Every combination gave all 214 strings at least one daylight string-level cell, so that count does not separate the options. The share of daylight samples whose own cell qualifies does: it is how often a lookup at that time is answered at the string level.

| Width | Min | Daylight samples covered | Spread median | August qualifying cells |
|---|---|---|---|---|
| 50 | 12 | 73.3% | 0.699 | 1,277 |
| 100 | 6 | 96.1% | 0.733 | 9,413 |
| 100 | 12 | 87.0% | 0.765 | 2,782 |
| 100 | 24 | 72.4% | 0.763 | 428 |
| 200 | 12 | 96.1% | 0.883 | 5,136 |

Spread is `(p90 - p10) / median` over qualifying daylight cells. The full nine-row table is in the evidence.
## Decision
- Irradiance bucket width: 100 W/m2. No longer provisional.
- Minimum samples per cell: 12. No longer provisional.
- Keys: local hour of day and calendar month, both in the plant timezone, as plan 04 section 2.1 states.
- Window: 60 days. Stays provisional; 32 days of data cannot test it.
- Minimum irradiance 50 W/m2 and rebuild hour 02:00 local stay provisional; the study did not vary them.
- Configuration lives in `Settings` fields in `app/core/config.py`, set by environment variables, the same as Phase 3. Plan 04 section 8 puts these keys in `system_configuration` behind a `ConfigurationService`. Neither is built in Phase 4. The defaults are the same, so a later phase can move them without changing behaviour.
- Alert exclusion: a reading taken while an alert was active on its string is left out of the sample set. Plan 04 section 2.3 says it should still count for the sibling and plant levels. Those levels are computed at lookup time from the string cells, and the phase allows no extra tables, so the excluded reading feeds no level at all.
## Alternatives considered
- 50 W/m2 buckets. Rejected: at 12 samples, coverage falls from 87.0% to 73.3% of daylight samples, while the median spread only drops from 0.765 to 0.699.
- 200 W/m2 buckets. Rejected: coverage rises to 96.1%, but the median spread rises to 0.883. Within one bucket, a healthy string's current can vary two to one, so the median moves towards the middle of the bucket. That weakens a ratio test against the expected current.
- 24 minimum samples. Rejected: coverage falls to 72.4%, August keeps 428 qualifying cells, and the spread does not improve.
- 6 minimum samples. Rejected: coverage is 96.1%, but six 5-minute readings can all come from one half hour on one day, which is too few for a stable median and p10/p90.
- Dropping the month key while history is short. Rejected for now: it would fold seasonal changes into one cell once a year of data exists, and the key is part of the plan 04 cell definition.
## Consequences
- Typical relative spread is wide. At 100/12 the median is 0.765 and the p90 is 1.565. A one-off check (not kept as a script) showed the per-bucket median between 0.62 and 1.14 for every bucket from 200 to 1100 W/m2, so the spread is not a dawn effect and does not come from the bucket width. One irradiance sensor serves the whole plant, and passing clouds separate its value from what each string sees. The same check found at least one monitored string with a daylight median of 0 A. Phase 5 should weigh the 0.70 low-current ratio against this spread.
- Each new calendar month starts without a baseline. Every fallback level uses the same month, and the window holds no earlier data for that month, so lookups return `InsufficientBaseline` until about 12 samples per cell exist. With more than a year of history and a longer window, the previous year's month would fill the gap.
- August cells are thin (2,782 qualifying daylight cells against 16,444 for September). When more history is added to `docs/knowledge/fusion_solar_reports/`, rerun the study before changing these values.
- `rebuild-baselines` on this data writes version 1 with 44,697 cells and string-level coverage for 214 of 214 monitored strings.
## Evidence (links to tests, scripts, data tables)
- `backend/scripts/baseline_parameter_study.py` produces the comparison. It reads samples once and writes nothing.
- `docs/evidence/phase-04/parameter-study.md` holds the full table.
- `docs/evidence/phase-04/rebuild-baselines.log` holds the rebuild with the chosen defaults.
- `docs/evidence/phase-04/backfill.log` shows the data load.
- `backend/app/core/config.py` and `backend/.env.example` hold the defaults.
