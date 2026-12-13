import io
import json
from unittest.mock import Mock
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

import pytest

from stellar_analytics import horizon
from stellar_analytics.demo import synthetic_address

ADDRESS = synthetic_address("target")


def record(i):
    return {
        "id": str(i),
        "paging_token": str(i),
        "from": synthetic_address("sender"),
        "to": ADDRESS,
        "type": "payment",
        "created_at": "2026-01-30T00:00:00Z",
        "transaction_successful": True,
        "asset_type": "native",
        "amount": "0.0000001",
        "transaction_hash": "e" * 64,
    }


def response(*rows):
    return io.BytesIO(
        json.dumps(
            {
                "_embedded": {"records": rows},
                "_links": {"next": {"href": "https://example.invalid"}},
            }
        ).encode()
    )


@pytest.fixture
def upstream(monkeypatch):
    client = Mock()
    monkeypatch.setattr(horizon, "build_opener", lambda *_: client)
    monkeypatch.setattr(horizon.time, "sleep", lambda _: None)
    monkeypatch.setattr(horizon, "PAGE_SIZE", 2)
    return client.open


def test_cursor_deduplication_and_terminal_page(upstream):
    upstream.side_effect = [
        response(record(9), record(8)),
        response(record(8), record(7)),
        response(),
    ]
    snapshot = horizon.fetch(ADDRESS)
    assert [p.operation_id for p in snapshot.payments] == ["9", "8", "7"]
    assert snapshot.scanned == 3 and not snapshot.truncated
    for call, cursor in zip(upstream.call_args_list, [None, ["8"], ["7"]], strict=True):
        request = call.args[0]
        url = urlparse(request.full_url)
        assert request.get_method() == "GET"
        assert url.scheme == "https" and url.netloc == "horizon.stellar.org"
        assert url.path == f"/accounts/{ADDRESS}/payments"
        query = parse_qs(url.query)
        assert query.get("cursor") == cursor
        assert query["order"] == ["desc"] and query["include_failed"] == ["false"]


def test_stalled_cursor(upstream):
    upstream.side_effect = [response(record(2), record(1)) for _ in range(2)]
    with pytest.raises(horizon.HorizonError, match="stalled"):
        horizon.fetch(ADDRESS)


def test_bounded_scan(upstream):
    upstream.return_value = response(record(9), record(8))
    assert horizon.fetch(ADDRESS, 1).truncated
    assert upstream.call_count == 1


def test_invalid_inputs_never_reach_horizon(upstream):
    for address, pages in [("S" * 56, 1), (ADDRESS, 0), (ADDRESS, 21), (ADDRESS, True)]:
        with pytest.raises(ValueError):
            horizon.fetch(address, pages)
    upstream.assert_not_called()


def http_error(status, delay="1"):
    return HTTPError(
        "https://example.invalid", status, "private response", {"Retry-After": delay}, None
    )


@pytest.mark.parametrize("status", [400, 404, 410, 429])
def test_http_errors(upstream, status):
    upstream.side_effect = http_error(status, "60")
    with pytest.raises(horizon.HorizonError) as exc:
        horizon.fetch(ADDRESS)
    assert "private" not in str(exc.value)
    assert upstream.call_count == 1


def test_recover_after_transient_errors(upstream):
    upstream.side_effect = [http_error(429), http_error(503), response(record(4))]
    assert horizon.fetch(ADDRESS).scanned == 1
    assert upstream.call_count == 3


def test_network_failure_does_not_return_partial_results(upstream):
    upstream.side_effect = [response(record(9), record(8))] + [URLError("timeout")] * 3
    with pytest.raises(horizon.HorizonError, match="reach"):
        horizon.fetch(ADDRESS)
    assert upstream.call_count == 4


@pytest.mark.parametrize("payload", [b"{}", b"html", b'{"_embedded":{"records":null}}'])
def test_bad_response(upstream, payload):
    upstream.return_value = io.BytesIO(payload)
    with pytest.raises(horizon.HorizonError, match="Unexpected"):
        horizon.fetch(ADDRESS)


def test_malformed_payment(upstream):
    upstream.return_value = response({**record(9), "amount": "NaN"})
    with pytest.raises(horizon.HorizonError, match="Invalid payment"):
        horizon.fetch(ADDRESS)
