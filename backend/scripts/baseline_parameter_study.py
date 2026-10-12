"""Compare baseline bucket widths and minimum samples on stored telemetry.

Run from ``backend/``: ``uv run python scripts/baseline_parameter_study.py``.
Reads samples once per plant, builds cells in memory per width, and prints a
Markdown report. Nothing is written to either database.
"""

import statistics
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.database.application import get_application_session_factory  # noqa: E402
from app.database.telemetry import get_telemetry_session_factory  # noqa: E402
from app.repositories.alerts import AlertRepository  # noqa: E402
from app.repositories.assets import AssetRepository  # noqa: E402
from app.repositories.telemetry import TelemetryRepository  # noqa: E402
from app.services.baseline.builder import (  # noqa: E402
    BaselineCell,
    build_cells,
    select_samples,
)
from app.services.baseline.buckets import local_month  # noqa: E402

WIDTHS = (50, 100, 200)
MIN_SAMPLES = (6, 12, 24)
# Provisional evaluation threshold, used here only to define daylight cells.
DAYLIGHT_BUCKET_W_M2 = 200


def _spread(cell: BaselineCell) -> float | None:
    if cell.expected_current_a <= 0:
        return None
    return (cell.p90_current_a - cell.p10_current_a) / cell.expected_current_a


def _p90(values: list[float]) -> float:
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=10, method="inclusive")[-1]


def _fmt(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


def _study_plant(application, telemetry, settings, plant) -> list[str]:
    assets = AssetRepository(application)
    monitored = [
        solar_string
        for inverter in assets.list_inverters(plant.id)
        for solar_string in assets.list_strings(inverter.id)
        if solar_string.monitored
    ]
    telemetry_repository = TelemetryRepository(telemetry)
    end = telemetry_repository.latest_string_observed_at([s.id for s in monitored])
    if end is None:
        return [f"## {plant.code}", "", "No readings.", ""]
    start = end - timedelta(days=settings.baseline_window_days)
    samples = select_samples(
        assets,
        AlertRepository(application),
        telemetry_repository,
        plant.id,
        start,
        end,
        min_irradiance=settings.baseline_min_irradiance_w_m2,
        env_tolerance=timedelta(minutes=settings.environment_match_tolerance_minutes),
    )
    with_data = {sample.string_id for sample in samples}
    months = sorted(
        {local_month(sample.observed_at, plant.timezone) for sample in samples}
    )

    lines = [
        f"## {plant.code}",
        "",
        f"- Window: {start.isoformat()} .. {end.isoformat()} "
        f"(`BASELINE_WINDOW_DAYS={settings.baseline_window_days}`)",
        f"- Samples used: {len(samples)}",
        f"- Monitored strings: {len(monitored)}; with data: {len(with_data)}",
        f"- Filters: irradiance >= {settings.baseline_min_irradiance_w_m2} W/m2, "
        f"environment within {settings.environment_match_tolerance_minutes} min, "
        "inverter `producing`",
        f"- Daylight: bucket >= {DAYLIGHT_BUCKET_W_M2} W/m2",
        "",
        "Spread is `(p90 - p10) / median` over qualifying daylight cells. "
        "Daylight samples covered is the share of daylight samples whose cell "
        "qualifies, which is how often a lookup at that time would hit the "
        "string level.",
        "",
        "| Width W/m2 | Min samples | Strings with data | Strings with daylight "
        "string cell | Daylight cells | Qualifying | Share | Daylight samples "
        "covered | Spread median | Spread p90 | "
        + " | ".join(f"Qualifying month {m}" for m in months)
        + " |",
        "|" + "---|" * (10 + len(months)),
    ]
    for width in WIDTHS:
        daylight = [
            cell
            for cell in build_cells(samples, width, plant.timezone)
            if cell.irradiance_bucket >= DAYLIGHT_BUCKET_W_M2
        ]
        daylight_samples = sum(cell.sample_count for cell in daylight)
        for minimum in MIN_SAMPLES:
            qualifying = [cell for cell in daylight if cell.sample_count >= minimum]
            covered = sum(cell.sample_count for cell in qualifying)
            spreads = sorted(
                value for value in map(_spread, qualifying) if value is not None
            )
            per_month = Counter(cell.month for cell in qualifying)
            row = [
                str(width),
                str(minimum),
                str(len(with_data)),
                str(len({cell.string_id for cell in qualifying})),
                str(len(daylight)),
                str(len(qualifying)),
                f"{len(qualifying) / len(daylight):.1%}" if daylight else "-",
                f"{covered / daylight_samples:.1%}" if daylight_samples else "-",
                _fmt(statistics.median(spreads) if spreads else None),
                _fmt(_p90(spreads) if spreads else None),
                *(str(per_month[m]) for m in months),
            ]
            lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    return lines


def main() -> int:
    settings = get_settings()
    application = get_application_session_factory()()
    telemetry = get_telemetry_session_factory()()
    try:
        lines = ["# Baseline parameter study", ""]
        for plant in AssetRepository(application).list_plants():
            lines.extend(_study_plant(application, telemetry, settings, plant))
    finally:
        application.rollback()
        application.close()
        telemetry.close()
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
