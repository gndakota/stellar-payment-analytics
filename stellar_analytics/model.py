"""Convert successful external payment operations to exact account-side amounts."""

import base64
import binascii
import re
from dataclasses import dataclass
from datetime import UTC, datetime

SCALE = 10_000_000
TYPES = {"payment", "path_payment_strict_send", "path_payment_strict_receive"}


def public_address(value: str) -> str:
    """Check the account StrKey version, payload length and little-endian CRC16-XModem."""
    message = "Enter a valid 56-character Stellar public address beginning with G."
    if not isinstance(value, str) or not re.fullmatch("[G][A-Z2-7]{55}", value):
        raise ValueError(message)
    raw = base64.b32decode(value)
    if raw[0] != 48 or binascii.crc_hqx(raw[:-2], 0) != int.from_bytes(raw[-2:], "little"):
        raise ValueError(message)
    return value


def units(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,7})?", value):
        raise ValueError("Invalid payment precision")
    whole, _, fraction = value.partition(".")
    amount = int(whole) * SCALE + int(fraction.ljust(7, "0"))
    if not 0 < amount < 2**63:
        raise ValueError("Invalid payment amount")
    return amount


def decimal_text(amount: int) -> str:
    whole, fraction = divmod(abs(amount), SCALE)
    return f"{'-' if amount < 0 else ''}{whole}.{fraction:07d}"


@dataclass(frozen=True, slots=True)
class Payment:
    operation_id: str
    timestamp: datetime
    kind: str
    direction: str
    counterparty: str
    asset: str
    amount: int
    transaction_hash: str

    def export(self) -> dict[str, str]:
        code, _, issuer = self.asset.partition(":")
        return {
            "operation_id": self.operation_id,
            "timestamp_utc": self.timestamp.isoformat().replace("+00:00", "Z"),
            "type": self.kind,
            "direction": self.direction,
            "counterparty": self.counterparty,
            "asset_code": code,
            "asset_issuer": issuer,
            "amount": decimal_text(self.amount),
            "transaction_hash": self.transaction_hash,
        }


def asset_id(record: dict, prefix: str) -> str:
    kind = record[prefix + "asset_type"]
    if kind == "native":
        return "XLM"
    code = record[prefix + "asset_code"]
    if kind not in {"credit_alphanum4", "credit_alphanum12"} or not re.fullmatch(
        "[A-Za-z0-9]{1,12}", code
    ):
        raise ValueError("Unknown asset")
    return f"{code}:{public_address(record[prefix + 'asset_issuer'])}"


def parse_payment(record: dict, account: str) -> Payment | None:
    kind = record["type"]
    if kind not in TYPES or record["transaction_successful"] is False:
        return None
    if record["transaction_successful"] is not True:
        raise ValueError("Missing transaction status")
    sender, recipient = public_address(record["from"]), public_address(record["to"])
    if sender == recipient or account not in (sender, recipient):
        return None
    outgoing = sender == account
    prefix = "source_" if outgoing and kind != "payment" else ""
    timestamp = datetime.fromisoformat(record["created_at"])
    if timestamp.tzinfo is None or not re.fullmatch("[0-9a-f]{64}", record["transaction_hash"]):
        raise ValueError("Invalid operation metadata")
    if not re.fullmatch("[0-9]{1,20}", record["id"]):
        raise ValueError("Invalid operation ID")
    return Payment(
        record["id"],
        timestamp.astimezone(UTC),
        kind,
        "outgoing" if outgoing else "incoming",
        recipient if outgoing else sender,
        asset_id(record, prefix),
        units(record[prefix + "amount"]),
        record["transaction_hash"],
    )


@dataclass(frozen=True, slots=True)
class Snapshot:
    address: str
    payments: tuple[Payment, ...]
    scanned: int
    truncated: bool = False
    demo: bool = False
