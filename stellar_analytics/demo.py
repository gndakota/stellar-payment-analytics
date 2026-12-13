"""Deterministic sample. No network calls, secrets or production records."""

import base64
import binascii
import hashlib
import random
from datetime import UTC, datetime, timedelta

from .model import Payment, Snapshot


def synthetic_address(label: str) -> str:
    payload = bytes([48]) + hashlib.sha256(("demo:" + label).encode()).digest()
    return base64.b32encode(payload + binascii.crc_hqx(payload, 0).to_bytes(2, "little")).decode()


def sample() -> Snapshot:
    rng = random.Random(901)
    peers = [synthetic_address(str(i)) for i in range(26)]
    assets = ["XLM", "USDC:" + synthetic_address("usd"), "EURC:" + synthetic_address("eur")]
    start = datetime(2026, 9, 2, tzinfo=UTC)
    rows = []
    for day in range(90):
        for index, asset in enumerate(assets):
            for side in ("incoming", "outgoing"):
                count = rng.randint(2, 6) if not index else rng.randint(0, 4 - index)
                for _ in range(count):
                    timestamp = start + timedelta(days=day, seconds=rng.randrange(86400))
                    cents = rng.randint(4200, 138000 if side == "incoming" else 98000)
                    amount = cents * 100_000
                    if rng.random() < 0.1:
                        amount += rng.randint(1, 99999)
                    kind = rng.choice(["payment"] * 8 + ["path_payment_strict_send"])
                    serial = str(10_000_000 + len(rows))
                    rows.append(
                        Payment(
                            serial,
                            timestamp,
                            kind,
                            side,
                            rng.choice(peers),
                            asset,
                            amount,
                            hashlib.sha256(("demo:" + serial).encode()).hexdigest(),
                        )
                    )
    rows.sort(key=lambda row: row.timestamp, reverse=True)
    return Snapshot(synthetic_address("portfolio"), tuple(rows), len(rows), demo=True)
