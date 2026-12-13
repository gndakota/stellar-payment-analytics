import csv
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from stellar_analytics.analytics import csv_export, report
from stellar_analytics.demo import sample, synthetic_address
from stellar_analytics.model import Payment, Snapshot

OWNER = synthetic_address("owner")
DOLLAR = "USD:" + synthetic_address("issuer")
OTHER = "USD:" + synthetic_address("second")
ROW = Payment(
    "999999999999999999",
    datetime(2026, 1, 1, tzinfo=UTC),
    "payment",
    "incoming",
    synthetic_address("peer"),
    DOLLAR,
    2**63 - 1,
    "b" * 64,
)


def test_totals_do_not_mix_assets_or_round_large_amounts():
    rows = (
        ROW,
        replace(ROW, operation_id="2"),
        replace(ROW, operation_id="3", amount=1, direction="outgoing"),
        replace(ROW, operation_id="4", asset=OTHER),
        replace(ROW, operation_id="5", asset="XLM"),
    )
    data = report(Snapshot(OWNER, rows, 5), asset=DOLLAR)
    assert data["incoming"] == "1844674407370.9551614"
    assert data["outgoing"] == "0.0000001"
    assert data["net"] == "1844674407370.9551613"
    assert len(data["mix"]) == 3 and len(data["rows"]) == 3
    records = list(csv.DictReader(csv_export(data).decode().splitlines()))
    assert records[0]["amount"] == "922337203685.4775807"
    assert records[0]["operation_id"] == ROW.operation_id
    assert {r["asset_issuer"] for r in records} == {DOLLAR.split(":")[1]}


def test_inclusive_utc_days():
    rows = (
        ROW,
        replace(ROW, timestamp=ROW.timestamp.replace(day=3, hour=23, minute=59, second=59)),
        replace(ROW, timestamp=ROW.timestamp.replace(day=4)),
    )
    data = report(Snapshot(OWNER, rows, 3), start="2026-01-01", end="2026-01-03")
    assert [d["count"] for d in data["timeline"]] == [1, 0, 1]
    assert len(data["rows"]) == 2


def test_empty_result():
    data = report(Snapshot(OWNER, (), 1))
    assert data["rows"] == [] and data["net"] == "0.0000000"
    assert len(csv_export(data).splitlines()) == 1


def test_long_range_and_validation():
    snapshot = sample()
    assert snapshot == sample()
    data = report(snapshot, start="2024-01-01", end="2026-11-30")
    assert len(data["timeline"]) <= 60
    assert sum(v["count"] for v in data["timeline"]) == len(data["rows"])
    assert data["timeline"][-1]["to"] == "2026-11-30"
    with pytest.raises(ValueError):
        report(snapshot, start="2026-12-01", end="2026-11-30")
    with pytest.raises(ValueError):
        report(snapshot, asset="UNKNOWN")
