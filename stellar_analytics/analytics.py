"""Build the chart, breakdown, totals and export rows from the same snapshot."""

import csv
import io
import math
from collections import Counter
from datetime import UTC, date, datetime, timedelta

from .model import Snapshot, decimal_text


def report(snapshot: Snapshot, asset=None, start=None, end=None) -> dict:
    rows = snapshot.payments
    latest = max((p.timestamp.date() for p in rows), default=datetime.now(UTC).date())
    earliest = min((p.timestamp.date() for p in rows), default=latest)
    right = date.fromisoformat(end) if end else latest
    left = (
        date.fromisoformat(start)
        if start
        else (right - timedelta(days=29) if snapshot.demo else min(earliest, right))
    )
    if left > right:
        raise ValueError("Start date must be on or before end date.")
    if left.year < 1900 or right.year > 9998:
        raise ValueError("Date outside supported range.")
    counts = Counter(p.asset for p in rows)
    available = [key for key, _ in counts.most_common()] or ["XLM"]
    if asset is None:
        asset = available[0]
    if asset not in available:
        raise ValueError("Choose an asset in this account.")

    # Use at most 60 points, with inclusive UTC calendar dates even on quiet days.
    days = (right - left).days + 1
    step = math.ceil(days / 60)
    buckets = [[0, 0, 0] for _ in range(math.ceil(days / step))]
    mix = Counter()
    selected = []
    incoming = outgoing = received_count = 0
    for p in rows:
        day = p.timestamp.date()
        if not left <= day <= right:
            continue
        mix[p.asset] += 1
        if p.asset != asset:
            continue
        selected.append(p.export())
        bucket = buckets[(day - left).days // step]
        bucket[2] += 1
        if p.direction == "incoming":
            incoming += p.amount
            received_count += 1
            bucket[0] += p.amount
        else:
            outgoing += p.amount
            bucket[1] += p.amount

    timeline = []
    for i, (credit, debit, count) in enumerate(buckets):
        day = left + timedelta(days=i * step)
        last = day + timedelta(days=min(step - 1, (right - day).days))
        timeline.append(
            {
                "from": day.isoformat(),
                "to": last.isoformat(),
                "incoming": decimal_text(credit),
                "outgoing": decimal_text(debit),
                "count": count,
            }
        )
    return {
        "source": "demo" if snapshot.demo else "horizon",
        "address": snapshot.address,
        "scanned": snapshot.scanned,
        "truncated": snapshot.truncated,
        "earliest": earliest.isoformat(),
        "latest": latest.isoformat(),
        "start": left.isoformat(),
        "end": right.isoformat(),
        "asset": asset,
        "mix": [{"asset": key, "count": mix[key]} for key in available],
        "incoming": decimal_text(incoming),
        "outgoing": decimal_text(outgoing),
        "net": decimal_text(incoming - outgoing),
        "received_count": received_count,
        "timeline": timeline,
        "rows": selected,
    }


def csv_export(data: dict) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(
        stream,
        fieldnames=[
            "source",
            "address",
            "truncated",
            "operation_id",
            "timestamp_utc",
            "type",
            "direction",
            "counterparty",
            "asset_code",
            "asset_issuer",
            "amount",
            "transaction_hash",
        ],
    )
    writer.writeheader()
    context = {key: data[key] for key in ("source", "address", "truncated")}
    for row in data["rows"]:
        writer.writerow({**context, **row})
    return stream.getvalue().encode("utf-8")
