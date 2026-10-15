# Phase 5 evidence

Recorded 2026-10-15. Owner: Yasith Nirmal Peiris. The threshold study is from 2026-10-14. The demo, the psql dump, the scenario log, and the pytest log are from 2026-10-15. TimescaleDB is `infra-db-1` on host port 5433. The threshold choice is [ADR-0006](../../adr/ADR-0006-detection-thresholds.md).

| File | What it shows |
|---|---|
| `threshold-study.md` | `uv run python scripts/detection_threshold_study.py` from `backend/` on 2026-10-14. In-memory replay of local days 2026-09-01 through 2026-09-27. 3,888 windows, 1,585 daylight (264.2 h), 214 monitored strings, 54 faulted. At low-current ratio 0.60 with no fault: 167.81 flags/h, 34.19 alerts/h, 334.52 false alerts/day. Factor 0.5 alerts 90.5% of faulted string-days, median 2 cycles. The script wrote nothing to either database. |
| `scenario-tests.log` | `uv run pytest tests/integration/test_detection_scenarios.py -v` from `backend/` on 2026-10-15: 5 passed in 13.18s. Cloud (one abnormal cycle, no alert), sustained fault (one alert), stale, night, and unmonitoring a flagged string. |
| `demo-run.log` | `scripts/demo_two_cycle.py` against the mock, first window `2026-09-29T10:00:00+05:30`, string `mdb1-inverter-01-pv01` (`BN2531044120:PV1`). Seven `succeeded` cycles, each `received=62` `stored=62` `rejected=0`. Cloud ratio 0.3903 flags and the next cycle resets it, with no alert. The 0.5 fault flags at 10:30 (ratio 0.5097) and confirms at 10:40 (ratio 0.5915). The 10:50 fault window is normal (ratio 0.8308), so the alert recovers at 10:55 and stays `open`. The 11:00 cycle does not change it. No refresh line for this string. |
| `demo-tables.txt` | `psql` on `solaraim_app` after that run. 7 alerts and 24 confirmation rows. pv01 is the recovered `low_current` alert. `pv09`, `pv10`, `pv11`, `pv12`, `pv15`, and `pv16` are open unrecovered `high_current` alerts, severity `low`, confirmed count 2. |
| `pytest.log` | `uv run pytest` from `backend/` on 2026-10-15: 348 passed in 164.55s. |
