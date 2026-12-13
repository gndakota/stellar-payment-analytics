import pytest

from stellar_analytics.demo import synthetic_address
from stellar_analytics.model import decimal_text, parse_payment, public_address, units

ME = synthetic_address("owner")
PEER = synthetic_address("peer")
ISSUER = synthetic_address("issuer")


def payment(**changes):
    return {
        "from": ME,
        "to": PEER,
        "created_at": "2026-03-01T00:01:00+02:00",
        "type": "payment",
        "id": "9007199254740993",
        "transaction_successful": True,
        "amount": "1.2000001",
        "asset_type": "native",
        "transaction_hash": "d" * 64,
        **changes,
    }


def test_public_address():
    zero = "G" + "A" * 52 + "WHF"
    assert public_address(zero) == zero
    for value in (zero[:-1] + "A", "S" * 56, "M" * 69, "G" * 56, "", None):
        with pytest.raises(ValueError):
            public_address(value)


@pytest.mark.parametrize(
    "value", ["-1", "0", "nan", "0.00000001", "1e2", "922337203685.4775808", 0.1]
)
def test_bad_precision_or_range(value):
    with pytest.raises(ValueError):
        units(value)


def test_amounts():
    assert units("922337203685.4775807") == 2**63 - 1
    assert decimal_text(units("0.1") + units("0.2")) == "0.3000000"
    assert decimal_text(-1) == "-0.0000001"


def test_payment_from_both_sides():
    out = parse_payment(payment(), ME)
    assert (out.counterparty, out.direction, out.asset, out.amount) == (
        PEER,
        "outgoing",
        "XLM",
        12000001,
    )
    assert out.export()["timestamp_utc"] == "2026-02-28T22:01:00Z"
    assert parse_payment(payment(), PEER).direction == "incoming"


@pytest.mark.parametrize("kind", ["path_payment_strict_receive", "path_payment_strict_send"])
def test_account_side_of_path_payment(kind):
    record = payment(
        type=kind,
        source_amount="3.25",
        source_asset_type="credit_alphanum4",
        source_asset_code="USD",
        source_asset_issuer=ISSUER,
        source_max="5.20",
        destination_min="0.9",
    )
    debit, credit = parse_payment(record, ME), parse_payment(record, PEER)
    assert debit.asset == "USD:" + ISSUER
    assert debit.amount == units("3.25")
    assert credit.asset == "XLM"
    assert credit.amount == units("1.2000001")


def test_exclusions():
    assert parse_payment(payment(to=ME), ME) is None
    assert parse_payment(payment(transaction_successful=False), ME) is None
    assert parse_payment(payment(), ISSUER) is None
    for kind in ("account_merge", "create_account", "invoke_host_function"):
        assert parse_payment({"type": kind}, ME) is None


def test_reject_invalid_issued_asset():
    with pytest.raises(ValueError):
        parse_payment(payment(asset_type="credit_alphanum4", asset_code="=1", asset_issuer=ME), ME)
