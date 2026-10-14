# ADR-0006: Detection thresholds and severity
Date: 2026-10-14   Status: accepted
## Context
Plan 04 gave provisional detection defaults: low current below 0.70 of expected, high current above 1.40, zero current at or below 0.2 A when the sibling median is above 1.0 A, high severity for low current below 0.50, evaluation only at irradiance >= 200 W/m2, and a stale tolerance of 15 minutes. Phase 5 had to test the low-current ratio on replayed faults and record the thresholds, the severity cut, and three open decisions: the deviation rule, whether a recovered string auto-resolves its alert, and the maintenance status set.

The phase file says to drive the mock at x60 with injected faults. Re-ingesting a window with different faulted values writes `conflict` rows, so every mock run would need unused days. The study instead replays stored telemetry in memory. The Task 10 demo still drives the mock.

The data is the Phase 4 load for September 2026 local days (2026-09-01 through 2026-09-27, Asia/Colombo): 214 monitored strings, baseline version 1, 3,888 cycle windows of which 1,585 are daylight (264.2 h, latest environment irradiance >= 200 W/m2). Every fourth monitored string, ordered by inverter code and string code (54 strings), had its current multiplied by 0.9, 0.7, 0.5, or 0.0 from 10:00 to 12:00 local each day, on `[start, end)`, the same scaling the mock uses. A run with no fault was included. The script calls `eligibility`, `outcome`, and `transition`. It writes nothing to either database. The baseline was built from these same days, so false-alert counts are a lower bound.

False alerts per day are `confirmed` effects on monitored strings over the 27 days. On the no-fault run that is all 214 strings. About 1.56 confirmed alerts per string per day at ratio 0.60.

| Ratio | No-fault false alerts/day | Factor 0.7 share alerted | Factor 0.5 share | Factor 0.0 share |
|---|---|---|---|---|
| 0.60 | 334.52 | 40.1% | 90.5% | 90.9% |
| 0.70 | 408.44 | 72.7% | 90.5% | 90.9% |
| 0.80 | 602.48 | 90.2% | 90.3% | 90.9% |

Factor 0.5 and factor 0.0 confirm in a median of 2 cycles at every ratio. Factor 0.9 alerts 22.3% of faulted string-days at 0.60 and 46.0% at 0.80. The full fifteen-row table is in the evidence.

The other values were held at the plan 04 defaults. The study did not vary them. Ineligibility on the stored currents, counted once: night 200,756, stale 242,636, not_monitored 147,744, no_reading 34,128, no_environment 16,008, insufficient_baseline 14,546, inverter_not_producing 2,385, invalid_value 0. Eligible evaluations: 321,573 of 979,776.
## Decision
- Low-current ratio: 0.60. A ratio equal to 0.60 is normal. No longer provisional.
- High-current ratio: 1.40. A ratio equal to 1.40 is normal. No longer provisional.
- Zero current: actual current at or below 0.2 A, and the median of the other monitored strings on the same inverter with a valid cycle reading above 1.0 A. No longer provisional. Precedence stays zero, then low, then high.
- Severity: `zero_current` is high. `low_current` below 0.50 is high, otherwise medium. `high_current` is low. No longer provisional.
- Evaluation irradiance: 200 W/m2. Below that the reason is `night`. No longer provisional.
- Stale tolerance: 15 minutes. No longer provisional.
- `insufficient_baseline` also applies when the lookup returns an expected current at or below `zero_current_a`. The ratio needs a positive expected current. Phase 5 does not change any `monitored` flag.
- Confirmation transitions are stored in `anomaly_evaluations.context_json` (`{"transitions": [...]}`), not in a `confirmation_transitions` table. Phase 6 and 7 list no timeline view, and `alerts` already holds `first_detected_at` and `confirmed_at`.
- Alerts do not auto-resolve. A normal cycle sets `recovered_at` and leaves status unchanged. Status moves only by `acknowledge` and `resolve`.
- Maintenance statuses stay `open`, `in_progress`, `completed`. Completing a task does not resolve the alert.
- `AlertService.mark_recovered(string_id, fingerprint, at)` takes the string and fingerprint. Analysis does not hold alert ids.
- These keys stay `Settings` fields in `app/core/config.py`, set by environment variables, the same as ADR-0005. Plan 04 section 8 puts them in `system_configuration`. That service is not built.
## Alternatives considered
- Low-current ratio 0.70. Rejected: false alerts rise from 334.52 to 408.44 a day, and the share alerted for a half-current or open-circuit fault does not improve. A 30% fault (factor 0.7) rises from 40.1% to 72.7%, with a median of 5 cycles, because a reading that sits on its expected current and is then scaled by 0.7 has ratio 0.70, which is normal at this threshold.
- Low-current ratio 0.80. Rejected: false alerts rise to 602.48 a day. A 10% fault is still only 46% alerted. ADR-0005 found a median daylight spread of 0.765, so a 10% drop sits inside normal cell variation.
- Driving the mock at x60 for the study. Rejected: a second ingest of the same window with faulted current writes `conflict` rows and would need a fresh day for every factor.
- A `confirmation_transitions` table. Rejected: nothing in Phase 6 or 7 reads a timeline, and the alert row already records when the fault was first seen and when it confirmed.
- Auto-resolve when the string returns to normal. Rejected: the operator's status (`open`, `acknowledged`, `resolved`) stays until someone acts. `recovered_at` is enough for the UI to show that the string recovered.
- Adding maintenance statuses. Rejected: the schema already constrains the three, and completing a task is not the same action as resolving the alert.
## Consequences
- An unfaulted plant at these defaults still produces about 1.56 confirmed alerts per monitored string per day on this September data. That count is a lower bound. Later months should be replayed with `detection_threshold_study.py` before the ratio is moved again.
- Half-current and open-circuit faults confirm in a median of 2 cycles for about 91% of faulted string-days. The remaining share is eligibility (including `insufficient_baseline`) and alerts already open before the fault, not the ratio. Open-circuit share is 90.9% at all three ratios.
- A 10% current drop is usually not an alert. A 30% drop is an alert on 40.1% of faulted string-days, median 4 cycles.
- 14,546 evaluations are `insufficient_baseline`, including expected current at or below 0.2 A. Those strings are not ratio-tested.
- `context_json` is the handoff Phase 6 uses instead of a transitions table. `mark_recovered` is called with a string id and a fingerprint.
## Evidence (links to tests, scripts, data tables)
- `backend/scripts/detection_threshold_study.py` replays the comparison. It reads the dev stores and writes nothing.
- `docs/evidence/phase-05/threshold-study.md` holds the full table and the ineligibility counts.
- `backend/app/core/config.py` holds the defaults.
- `backend/tests/unit/test_outcome.py` and `backend/tests/unit/test_eligibility.py` lock the 0.60 boundary, the severity cut, and the defaults.
