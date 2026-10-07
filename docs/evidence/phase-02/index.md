# Phase 2 evidence

Recorded 2026-10-07 from `mock-fusionsolar/` on Windows, with the three sample reports for 2026-09-28 in `mock-fusionsolar/reports/`. Owner: sda2003.

| File | What it shows |
|---|---|
| `loader-output.log` | Each sample file's detected type, row count (EMI 258, Inverter 161, SmartLogger 263), first and last local timestamps, and canonical fields. Then the catalog: one plant, loggers `mdb1` and `mdb2`, inverter `BN2531044120`, EMI `EM00102537258577`, 28 strings with PV5, PV14, PV19, and PV24 hinted unmonitored, and PV29 to PV40 absent. |
| `fault-injection.log` | Against a running server with the clock paused at 13:00: PV1 readings from 12:20 to 12:55 before and after a `disconnect` fault from 12:30 (current 0.0, voltage unchanged), PV2 with a 0.5 `multiplier`, and PV3 with a 0.3 cloud event from 12:40 to 12:50. Rows outside each window are unchanged. Deleting the PV1 fault restores the recorded values. Also shows `to` clipped to simulated now, a 28-day backfill (30 pages, 28 days, all `replayed: true`), and `replay_start` staying at 00:00 across a jump and a speed change. |
| `pytest.log` | `uv run pytest -v`: 68 passed. |
| `control-ui.png` | The control page at `/ui/` with the clock running at 12x. |
| `control-ui-faults.png` | The same page after adding a PV4 `disconnect` fault through the form, listed with the PV2 fault and the PV3 cloud event. The PV4 fault was then removed with its **Remove** button, and the server log shows `DELETE ... 204`. |

Not recorded: the Docker Compose service was not built or started, because Docker is not installed on the machine used for this run.
