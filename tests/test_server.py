import json
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import pytest

from stellar_analytics import horizon
from stellar_analytics.demo import sample

# Keep all loopback requests local even on machines with an HTTP proxy.
local_open = build_opener(ProxyHandler({})).open


def post(url, params, origin=None):
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = origin
    request = Request(url, data=json.dumps(params).encode(), headers=headers)
    return local_open(request, timeout=3)


def test_static_allowlist(url):
    with local_open(url + "/", timeout=2) as res:
        assert b"Stellar Payment Analytics" in res.read()
        assert "frame-ancestors 'none'" in res.headers["Content-Security-Policy"]
    with pytest.raises(HTTPError) as error:
        local_open(url + "/.git/config", timeout=2)
    assert error.value.code == 404


def test_foreign_origin_and_invalid_address_rejected(url, monkeypatch):
    monkeypatch.setattr(horizon, "fetch", lambda *_: pytest.fail("Unexpected upstream call"))
    with pytest.raises(HTTPError) as error:
        post(url + "/api/load", {"address": sample().address}, "https://example.invalid")
    assert error.value.code == 403
    with pytest.raises(HTTPError) as error:
        post(url + "/api/load", {"address": "S" * 56})
    assert error.value.code == 400
    assert b"S" * 56 not in error.value.read()


def test_single_load_supports_repeated_filters_and_export(url, monkeypatch):
    snapshot = sample()
    monkeypatch.setattr(horizon, "fetch", lambda *_: snapshot)
    with post(url + "/api/load", {"address": snapshot.address}) as res:
        key = json.load(res)["snapshot"]
    monkeypatch.setattr(horizon, "fetch", lambda *_: pytest.fail("Unexpected refetch"))
    params = {"snapshot": key, "start": "2026-11-30", "end": "2026-11-30", "asset": "XLM"}
    with post(url + "/api/report", params) as res:
        assert res.headers["Cache-Control"] == "no-store"
        rows = json.load(res)["rows"]
        assert rows
    with post(url + "/api/csv", params) as res:
        assert len(res.read().splitlines()) == len(rows) + 1
    with pytest.raises(HTTPError) as error:
        post(url + "/api/report", {"snapshot": "missing"})
    assert error.value.code == 410


def test_load_error(url, monkeypatch):
    def offline(*_):
        raise horizon.HorizonError("Cannot reach Horizon")

    monkeypatch.setattr(horizon, "fetch", offline)
    with pytest.raises(HTTPError) as error:
        post(url + "/api/load", {"address": sample().address})
    assert error.value.code == 502
    assert json.load(error.value)["error"] == "Cannot reach Horizon"
