"""Optional end-to-end checks against an isolated, local-only demo."""

import csv
import json
import os
from decimal import Decimal
from pathlib import Path

import pytest

from stellar_analytics.demo import sample

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture
def browser():
    with playwright.sync_playwright() as driver:
        with driver.chromium.launch() as chrome:
            yield chrome


def test_dashboard(url, browser):
    page = browser.new_page(viewport={"width": 1440, "height": 1024})
    errors, external = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on(
        "request", lambda r: external.append(r.url) if not r.url.startswith(url + "/") else None
    )
    page.goto(url)
    page.wait_for_selector("#history tr", timeout=5000)
    assert page.locator("#row-count").inner_text() == "226"
    if os.environ.get("UPDATE_SCREENSHOT") == "1":
        page.screenshot(path="docs/dashboard.png")
    page.click("#bar")
    assert page.locator("#plot rect").count() == 60
    page.click("#line")
    page.locator("#plot").press("ArrowRight")
    assert page.locator(".tip").is_visible()
    page.click("#next")
    assert page.locator("#showing").inner_text().startswith("11")
    page.click("#prev")
    page.click("[data-direction=outgoing]")
    assert page.locator("#history .side.incoming").count() == 0
    page.click("#sort-amount")
    page.locator("#history button").first.click()
    assert "Transaction hash" in page.locator("#fields").inner_text()
    page.click("#detail .cancel")
    page.click("#asset")
    page.locator(".asset-row").filter(has_text="USDC").click()
    page.wait_for_selector("#history td.amount:has-text('USDC')")
    page.click("#range")
    page.fill("#start", "2026-12-01")
    page.click("#dates .primary")
    assert page.locator("#date-error").inner_text()
    page.click("[data-days='7']")
    page.click("#dates .primary")
    page.wait_for_selector("#range:has-text('Nov 24')")
    exports = {}
    for fmt in ("csv", "json"):
        page.click("#export")
        with page.expect_download() as download:
            page.click("#" + fmt)
        exports[fmt] = Path(download.value.path()).read_text(encoding="utf-8")
    report = json.loads(exports["json"])
    records = list(csv.DictReader(exports["csv"].splitlines()))
    assert len(records) == len(report["rows"]) == int(page.inner_text("#row-count")) > 0
    assert {r["asset_code"] for r in records} == {"USDC"}
    assert all("2026-11-24" <= r["timestamp_utc"][:10] <= "2026-11-30" for r in records)
    assert Decimal(report["incoming"]) == sum(
        Decimal(r["amount"]) for r in records if r["direction"] == "incoming"
    )
    page.click("#range")
    page.fill("#start", "2026-12-01")
    page.fill("#end", "2026-12-02")
    page.click("#dates .primary")
    page.wait_for_selector("#empty")
    page.click("#live")
    page.fill("#account-input", "G" * 56)
    page.click("#load")
    page.wait_for_selector("#lookup-error:not(:empty)")
    page.click("#connect .cancel")
    page.click("#demo")
    page.wait_for_selector("#history tr")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if os.environ.get("UPDATE_SCREENSHOT") == "1":
        page.screenshot(path="work/mobile.png", full_page=True)
    assert not errors
    assert not external


def test_live_controls_with_stub(url, browser, monkeypatch):
    from dataclasses import replace

    snapshot = replace(sample(), demo=False, truncated=True)
    monkeypatch.setattr("stellar_analytics.horizon.fetch", lambda address, pages: snapshot)
    page = browser.new_page()
    page.goto(url)
    page.wait_for_selector("#history tr")
    page.click("#live")
    page.fill("#account-input", snapshot.address)
    page.click("#load")
    page.wait_for_selector("#warning")
    assert page.inner_text("#source") == "Public account"
    page.click("#refresh")
    page.wait_for_selector("#refresh:enabled")
    page.click("#demo")
    page.wait_for_selector("#warning", state="hidden")
