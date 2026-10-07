# ADR-0001: Report-replay mock as interim data source
Date: 2026-10-07   Status: accepted
## Context
SolarAIM needs live-looking string telemetry every 10-minute cycle to build baselines and to demonstrate the two-cycle alert rule. The team has no FusionSolar Northbound API access yet and no Huawei documentation to build that adapter from. The plant's Smart Logger must never be polled. What the team does have is FusionSolar xlsx reports (Inverter, EMI, SmartLogger) downloaded for 2026-09-28. Report column names can differ between FusionSolar versions; `plans/00-decisions.md` leaves that open for Phase 2.
## Decision
We run `mock-fusionsolar`, a separate FastAPI process, as the source until Phase 8. It loads every xlsx under `reports/`, detects the report type from the row 4 headers, reads `Start Time` in the plant timezone, and serves the project-defined contract in `plans/02-data-source-contract.md` section 4. A simulated clock (x1, x12, x60, paused, jump-to) decides what "now" is. Readings after simulated now are never served. Dates outside the reports are filled with shifted copies of covered days marked `replayed: true`. Faults and cloud events change string current at read time only. The backend reaches it only through its own `ExternalSourceClient` adapter (Phase 3), so the mock's names stay out of the rest of the backend.

For varying report columns, the loader normalises each header (lowercase, unit in parentheses removed, unicode symbols replaced) and maps it through a per-type table in `mock_fusionsolar/loader/headers.py`. A missing required column fails that file with `MissingHeadersError` naming the columns. An unknown column is logged as a warning and ignored, as the Phase 2 task list requires, and columns known to be unused are skipped without a warning. A new FusionSolar column name is therefore one table entry.
## Alternatives considered
- Polling the Smart Logger directly. Rejected: forbidden by the fixed decisions, and it would put plant-side load and credentials into a student project.
- Writing the Northbound adapter now from guessed endpoints. Rejected: no endpoint or field may be invented; Phase 8 builds it from official documentation only.
- Loading the reports straight into the telemetry database. Rejected: there would be no live cycle to run, no clock to speed up for a demo, and no way to inject the faults the alert rule needs.
- Generating synthetic telemetry. Rejected: out of scope for Phase 2; looping recorded days keeps real irradiance and current shapes.
## Consequences
- Only the days in `reports/` are real. Baselines built from backfill repeat the same days until more reports are downloaded and `POST /api/v1/control/reload` is called.
- The contract is SolarAIM's own and does not match Huawei's API. Phase 8 adds a second adapter and an asset-mapping step rather than reusing the mock's shape.
- Clock, faults, and cloud events live in memory and reset on restart.
- `monitored_hint` comes from a provisional current threshold (`UNMONITORED_HINT_MAX_CURRENT_A`, default 1.0).
- The JSON schemas in `mock-fusionsolar/contract/` are the shared contract; the Phase 3 adapter tests validate against the same files.
## Evidence (links to tests, scripts, data tables)
- `mock-fusionsolar/README.md` documents endpoints, looping, and limitations.
- `mock-fusionsolar/tests/test_headers.py` and `test_xlsx_loader.py` cover header mapping, a renamed column, and loader row counts.
- `mock-fusionsolar/tests/test_looping.py` covers the 28-day backfill against one real day.
- `mock-fusionsolar/tests/test_contract.py` validates every endpoint against `mock-fusionsolar/contract/`.
- `docs/evidence/phase-02/loader-output.log`, `fault-injection.log`, `pytest.log`, `control-ui.png`, `control-ui-faults.png`.
