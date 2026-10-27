"""CSV and a small dependency-free PDF for a performance report."""

import csv
import io
import zlib
from datetime import timedelta

from app.services.reports.performance import PerformanceReport

PR_NOTES = {
    "capacity_unset": "DC capacity not set in Settings",
    "no_yield": "no plant yield reading",
    "no_irradiance": "no irradiance data",
}
LOSS_NOTES = {
    "no_string_readings": "no string readings",
    "no_irradiance": "no irradiance at or above the evaluation minimum",
    "no_baseline": "expected current cannot be computed (no baseline cell)",
}

CSV_COLUMNS = (
    "date",
    "scope",
    "inverter",
    "string",
    "yield_kwh",
    "insolation_kwh_m2",
    "pr",
    "expected_kwh",
    "lost_kwh",
    "lost_lkr",
    "low_minutes",
    "worst_ratio",
    "note",
)


def _number(value: float | None, digits: int) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def to_csv(report: PerformanceReport) -> str:
    """One ``plant`` row per day, then one ``string`` row per string that lost energy."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for day in report.days:
        notes = [
            PR_NOTES[day.pr_note] if day.pr_note else "",
            LOSS_NOTES[day.loss_note] if day.loss_note else "",
        ]
        if report.tariff_lkr_per_kwh is None and day.lost_kwh is not None:
            notes.append("tariff not set in Settings")
        writer.writerow(
            (
                day.day.isoformat(),
                "plant",
                "",
                "",
                _number(day.yield_kwh, 1),
                _number(day.insolation_kwh_m2, 3),
                _number(day.pr, 3),
                _number(day.expected_kwh, 1),
                _number(day.lost_kwh, 2),
                _number(day.lost_lkr, 0),
                "",
                "",
                "; ".join(note for note in notes if note),
            )
        )
        for loss in day.strings:
            writer.writerow(
                (
                    day.day.isoformat(),
                    "string",
                    loss.inverter_code,
                    loss.string_code,
                    "",
                    "",
                    "",
                    "",
                    _number(loss.lost_kwh, 2),
                    _number(loss.lost_lkr, 0),
                    _number(loss.low_minutes, 0),
                    _number(loss.worst_ratio, 2),
                    "",
                )
            )
    return buffer.getvalue()


def _cell(value: float | None, digits: int, width: int) -> str:
    text = "-" if value is None else f"{value:,.{digits}f}"
    return text.rjust(width)


def report_lines(report: PerformanceReport) -> list[str]:
    tariff = report.tariff_lkr_per_kwh
    capacity = report.dc_capacity_kwp
    lines = [
        "SolarAIM performance report",
        f"Plant: {report.plant_name}   Time zone: {report.timezone}",
        f"Days: {report.first_day.isoformat()} to "
        f"{(report.end_day - timedelta(days=1)).isoformat()} (plant-local)",
        f"DC capacity: {'not set' if capacity is None else f'{capacity:,.1f} kWp'}   "
        f"Tariff: {'not set' if tariff is None else f'{tariff:,.2f} LKR/kWh'}",
        "",
        "PR = E / (P_dc x H); E = day yield (kWh), P_dc = DC capacity (kWp),",
        "H = plane irradiation (kWh/m2) integrated from plant irradiance.",
        "Lost = sum over low readings (actual/expected < "
        f"{report.low_current_ratio:.2f}) of (expected - actual) A x V x dt.",
        "LKR = kWh lost x tariff.",
        "",
        "Date        Yield kWh  H kWh/m2     PR  Expected kWh  Lost kWh   Lost LKR",
        "-" * 76,
    ]
    for day in report.days:
        lines.append(
            day.day.isoformat().ljust(10)
            + _cell(day.yield_kwh, 1, 11)
            + _cell(day.insolation_kwh_m2, 2, 10)
            + _cell(day.pr, 2, 7)
            + _cell(day.expected_kwh, 1, 14)
            + _cell(day.lost_kwh, 2, 10)
            + _cell(day.lost_lkr, 0, 11)
        )
    notes = []
    for day in report.days:
        reasons = [PR_NOTES[day.pr_note] if day.pr_note else "", LOSS_NOTES[day.loss_note] if day.loss_note else ""]
        reasons = [reason for reason in reasons if reason]
        if reasons:
            notes.append(f"  {day.day.isoformat()}: {'; '.join(reasons)}")
    if notes:
        lines += ["", "Not computed:", *notes]
    if tariff is None:
        lines += ["", "LKR not shown: set tariff_lkr_per_kwh in Settings > Economics."]
    totals: dict[tuple[str, str], list[float]] = {}
    for day in report.days:
        for loss in day.strings:
            entry = totals.setdefault((loss.inverter_code, loss.string_code), [0.0, 0.0])
            entry[0] += loss.lost_kwh
            entry[1] += loss.low_minutes
    lines += ["", "Strings with lost energy (period total)", "Inverter            String              Lost kWh  Low min   Lost LKR", "-" * 68]
    ranked = sorted(totals.items(), key=lambda item: -item[1][0])
    if not ranked:
        lines.append("  none")
    for (inverter, code), (kwh, minutes) in ranked[:40]:
        short = code[len(inverter) + 1 :] if inverter and code.startswith(f"{inverter}-") else code
        lines.append(
            inverter[:19].ljust(20)
            + short[:19].ljust(20)
            + _cell(kwh, 2, 8)
            + _cell(minutes, 0, 9)
            + _cell(None if tariff is None else kwh * tariff, 0, 11)
        )
    if len(ranked) > 40:
        lines.append(f"  ... {len(ranked) - 40} more strings in the CSV")
    return lines


def _escape(text: str) -> str:
    ascii_text = text.encode("ascii", "replace").decode("ascii")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_pdf(lines: list[str], lines_per_page: int = 64) -> bytes:
    """A4 pages of 9 pt Courier text. Built by hand to avoid a PDF dependency."""
    pages = [lines[i : i + lines_per_page] for i in range(0, max(len(lines), 1), lines_per_page)]
    objects: list[bytes] = []
    page_ids = [4 + 2 * index for index in range(len(pages))]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    for number, page in enumerate(pages, start=1):
        commands = ["BT", "/F1 9 Tf", "11 TL", "40 800 Td"]
        for index, line in enumerate(page):
            if index == 0 and number == 1:
                commands += ["/F1 13 Tf", f"({_escape(line)}) Tj", "/F1 9 Tf", "T*"]
            else:
                commands.append(f"({_escape(line)}) '")
        commands += ["ET", "BT", "/F1 8 Tf", f"500 30 Td (Page {number} of {len(pages)}) Tj", "ET"]
        stream = zlib.compress("\n".join(commands).encode("ascii"))
        content_id = page_ids[number - 1] + 1
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode()
        )
        objects.append(
            f"<< /Length {len(stream)} /Filter /FlateDecode >>\nstream\n".encode()
            + stream
            + b"\nendstream"
        )
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def to_pdf(report: PerformanceReport) -> bytes:
    return text_pdf(report_lines(report))
