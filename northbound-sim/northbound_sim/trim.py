"""Copy FusionSolar xlsx reports, keeping only rows inside a date range.

    python -m northbound_sim.trim SRC_DIR DST_DIR --from 2025-12-01 --to 2026-01-01

``--from`` is inclusive and ``--to`` exclusive (plant-local dates). Rows 1-4
(title, time range, blank, headers) are kept; row 1's time range and the file
name's start/end stamps become the original range clipped to the dates, so the
copy is still a valid report for the mock and the simulator. Workbooks are
streamed, so a full-year export does not have to fit in memory. Files with no
rows in range are skipped. Nothing in SRC_DIR is modified.
"""

import argparse
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook, load_workbook

from northbound_sim.loader.headers import normalise_header
from northbound_sim.loader.xlsx import SHEET_NAME

_HEADER_ROW = 4
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_RANGE = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} - \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
_STAMP = re.compile(r"_(\d{14})_(\d{14})$")


def trim_file(src: Path, dst_dir: Path, start: date, end: date) -> tuple[Path | None, int]:
    workbook = load_workbook(src, read_only=True, data_only=True)
    if SHEET_NAME not in workbook.sheetnames:
        workbook.close()
        raise ValueError(f"{src.name}: sheet {SHEET_NAME!r} not found")
    sheet_in = workbook[SHEET_NAME]
    # FusionSolar exports declare a wrong sheet dimension (A1:A1); streaming
    # mode trusts it unless the dimensions are reset.
    sheet_in.reset_dimensions()
    rows = sheet_in.iter_rows(values_only=True)
    head = [list(next(rows, ())) for _ in range(_HEADER_ROW)]
    headers = [normalise_header(str(h)) if h is not None else "" for h in head[-1]]
    if "start time" not in headers:
        workbook.close()
        raise ValueError(f"{src.name}: no Start Time column in row 4")
    column = headers.index("start time")
    lo = start.strftime("%Y-%m-%d")
    hi = end.strftime("%Y-%m-%d")
    kept: list[tuple[object, ...]] = []
    for row in rows:
        if not row or row[column] is None:
            continue
        day = str(row[column]).strip()[:10]
        if lo <= day < hi:
            kept.append(row)
    workbook.close()
    if not kept:
        return None, 0

    # The new range is the original range clipped to [start, end), so two
    # date-split exports of one device keep distinct names and ranges.
    lo_dt = datetime.combine(start, datetime.min.time())
    hi_dt = datetime.combine(end, datetime.min.time()) - timedelta(seconds=1)
    text = " ".join(str(v) for v in head[0] if v is not None)
    found = _RANGE.search(text)
    if found is not None:
        first_text, last_text = found.group(0).split(" - ")
        lo_dt = max(lo_dt, datetime.strptime(first_text, _TIME_FORMAT))
        hi_dt = min(hi_dt, datetime.strptime(last_text, _TIME_FORMAT))
    new_range = f"{lo_dt:{_TIME_FORMAT}} - {hi_dt:{_TIME_FORMAT}}"
    head[0] = [_RANGE.sub(new_range, v) if isinstance(v, str) else v for v in head[0]]
    stem = _STAMP.sub(f"_{lo_dt:%Y%m%d%H%M%S}_{hi_dt:%Y%m%d%H%M%S}", src.stem)
    out = Workbook(write_only=True)
    sheet = out.create_sheet(SHEET_NAME)
    for line in head:
        sheet.append(line)
    for row in kept:
        sheet.append(list(row))
    dst_dir.mkdir(parents=True, exist_ok=True)
    target = dst_dir / f"{stem}{src.suffix}"
    out.save(target)
    return target, len(kept)


def _date(text: str) -> date:
    return datetime.strptime(text, "%Y-%m-%d").date()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("src", type=Path)
    parser.add_argument("dst", type=Path)
    parser.add_argument("--from", dest="start", type=_date, required=True)
    parser.add_argument("--to", dest="end", type=_date, required=True)
    args = parser.parse_args(argv)
    if args.end <= args.start:
        parser.error("--to must be after --from")
    if args.dst.resolve() == args.src.resolve():
        parser.error("DST must differ from SRC")
    sources = sorted(p for p in args.src.rglob("*.xlsx") if not p.name.startswith("~$"))
    for src in sources:
        rel = src.parent.relative_to(args.src)
        target, count = trim_file(src, args.dst / rel, args.start, args.end)
        status = f"{count} rows -> {target.relative_to(args.dst)}" if target else "no rows in range, skipped"
        print(f"{src.relative_to(args.src)}: {status}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
