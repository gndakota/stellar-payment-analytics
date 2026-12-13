"""Bounded read-only access to the public network's Horizon server."""

import json
import re
import time
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import __version__
from .model import Snapshot, parse_payment, public_address

BASE = "https://horizon.stellar.org"
PAGE_SIZE = 200
MAX_PAGES = 20
MAX_BYTES = 8 * 1024 * 1024


class HorizonError(Exception):
    """Safe to display, never includes a URL or upstream response body."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _page(url: str) -> list[dict]:
    request = Request(
        url, headers={"Accept": "application/json", "User-Agent": f"StellarAnalytics/{__version__}"}
    )
    for attempt in range(3):
        wait = 0.5 * 2**attempt
        try:
            with build_opener(_NoRedirect).open(request, timeout=10) as response:
                data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise HorizonError("Horizon returned an oversized page.")
            records = json.loads(data)["_embedded"]["records"]
            if not isinstance(records, list) or len(records) > PAGE_SIZE:
                raise ValueError
            return records
        except HTTPError as exc:
            exc.close()
            if exc.code == 404:
                raise HorizonError("Account not found on the public network.") from None
            if exc.code == 410:
                raise HorizonError("This history is no longer available on Horizon.") from None
            if exc.code not in {429, 500, 502, 503, 504}:
                raise HorizonError(f"Horizon rejected the request (HTTP {exc.code}).") from None
            if exc.code == 429:
                message = "Horizon rate limit reached. Try again later."
                retry = exc.headers.get("Retry-After", "1")
                if retry not in {"0", "1", "2", "3"}:
                    raise HorizonError(message) from None
                wait = max(wait, int(retry))
            else:
                message = "Horizon is temporarily unavailable. Try again later."
        except (URLError, OSError, HTTPException):
            message = "Cannot reach Horizon. Check your connection and try again."
        except (ValueError, KeyError, TypeError):
            raise HorizonError("Unexpected response from Horizon.") from None
        if attempt < 2:
            time.sleep(wait)
    raise HorizonError(message)


def fetch(address: str, pages: int = 5) -> Snapshot:
    address = public_address(address)
    if type(pages) is not int or not 1 <= pages <= MAX_PAGES:
        raise ValueError(f"Choose between 1 and {MAX_PAGES} pages.")
    query = {"order": "desc", "limit": PAGE_SIZE, "include_failed": "false"}
    seen = set()
    payments = []
    deadline = time.monotonic() + 60
    for _ in range(pages):
        if time.monotonic() > deadline:
            raise HorizonError("Scan timed out. Try fewer pages.")
        records = _page(f"{BASE}/accounts/{address}/payments?{urlencode(query)}")
        try:
            for record in records:
                if not isinstance(record, dict):
                    raise ValueError
                if record["id"] in seen:
                    continue
                seen.add(record["id"])
                payment = parse_payment(record, address)
                if payment is not None:
                    payments.append(payment)
            if len(records) < PAGE_SIZE:
                return Snapshot(address, tuple(payments), len(seen))
            # Never follow links embedded in untrusted responses.
            token = records[-1]["paging_token"]
            if not re.fullmatch("[0-9]{1,20}", token) or (
                "cursor" in query and int(token) >= int(query["cursor"])
            ):
                raise ValueError
            query["cursor"] = token
        except (ValueError, TypeError, KeyError, OverflowError):
            raise HorizonError("Invalid payment data or stalled pagination from Horizon.") from None
    return Snapshot(address, tuple(payments), len(seen), truncated=True)
