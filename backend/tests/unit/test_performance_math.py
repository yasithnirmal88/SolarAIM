import re
import zlib
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import ValidationError
from app.services.economics.config import prepare_economics_value
from app.services.reports.export import text_pdf
from app.services.reports.performance import insolation_kwh_m2, performance_ratio

_T0 = datetime(2026, 1, 15, 6, tzinfo=UTC)


def test_insolation_is_a_trapezoid_in_kwh_per_m2() -> None:
    points = [
        (_T0 + timedelta(minutes=10 * step), value)
        for step, value in enumerate([0.0, 1000.0, 1000.0, 0.0])
    ]
    assert insolation_kwh_m2(points) == pytest.approx((500 + 1000 + 500) / 6 / 1000)


def test_insolation_skips_gaps_and_missing_values() -> None:
    points = [
        (_T0, 500.0),
        (_T0 + timedelta(minutes=10), 500.0),
        (_T0 + timedelta(minutes=50), 500.0),  # 40-minute gap: not joined
        (_T0 + timedelta(minutes=55), None),
    ]
    assert insolation_kwh_m2(points) == pytest.approx(500 * (10 / 60) / 1000)
    assert insolation_kwh_m2([(_T0, 800.0)]) is None
    assert insolation_kwh_m2([]) is None


def test_performance_ratio_and_reasons() -> None:
    assert performance_ratio(4000.0, 1000.0, 5.0) == (pytest.approx(0.8), None)
    assert performance_ratio(4000.0, None, 5.0) == (None, "capacity_unset")
    assert performance_ratio(None, 1000.0, 5.0) == (None, "no_yield")
    assert performance_ratio(4000.0, 1000.0, None) == (None, "no_irradiance")
    assert performance_ratio(4000.0, 1000.0, 0.0) == (None, "no_irradiance")


@pytest.mark.parametrize("value", [0, -2, float("nan"), float("inf"), "1", True, 1e9])
def test_economics_values_reject(value: object) -> None:
    with pytest.raises(ValidationError):
        prepare_economics_value("tariff_lkr_per_kwh", value)


def test_economics_values_accept() -> None:
    assert prepare_economics_value("tariff_lkr_per_kwh", 42) == 42.0
    assert prepare_economics_value("dc_capacity_kwp", None) is None


def test_text_pdf_is_well_formed_and_paginated() -> None:
    pdf = text_pdf([f"line (n) {i}" for i in range(100)], lines_per_page=64)
    assert pdf.startswith(b"%PDF-1.4")
    assert b"/Count 2" in pdf
    xref = int(re.search(rb"startxref\n(\d+)", pdf).group(1))  # type: ignore[union-attr]
    assert pdf[xref:].startswith(b"xref")
    streams = re.findall(rb"stream\n(.*?)\nendstream", pdf, re.S)
    text = zlib.decompress(streams[0]).decode()
    assert "(line \\(n\\) 0) Tj" in text
    assert "(line \\(n\\) 1) '" in text
