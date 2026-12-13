# Stellar Payment Analytics

[![CI](https://github.com/gndakota/stellar-payment-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/gndakota/stellar-payment-analytics/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-356b9a)
![Version 0.1.0](https://img.shields.io/badge/version-0.1.0-5847db)

Explore incoming and outgoing Stellar payments for a public account. Compare flows over time, inspect individual operations and export the underlying records. The dashboard runs locally using the Python standard library and browser-native SVG.

![Offline demo showing XLM flows, asset mix and recent payments for November 2026](docs/dashboard.png)

## Run the offline demo

With Python 3.11 or newer installed, run the following commands.

```bash
git clone https://github.com/gndakota/stellar-payment-analytics.git
cd stellar-payment-analytics
python -m stellar_analytics
```

Open [127.0.0.1:8765](http://127.0.0.1:8765) in a modern browser. Use `--port 9000` to choose another port. Stop the local server with Ctrl+C.

The demo needs no network access after download. It generates 1,179 synthetic payments across 90 days. All demo addresses, issuers, hashes and amounts are synthetic. The opening view covers November 2026.

**Try it in a minute**

1. Select **USDC** in the asset mix. The amounts and history switch to that issuer.
2. Open the date picker, choose **7 days** and apply. Toggle the bar chart or focus the plot and use the arrow keys to inspect each interval.
3. Sort by amount and open a payment for its full counterparty, operation ID and transaction hash.
4. Choose **Export** and download the selected asset and dates as CSV or JSON.

## Analyze a public address

Select **Live network**, enter a public Stellar account address beginning with `G` and choose a scan limit. The server validates the StrKey version and checksum before sending a read-only HTTPS request to [Stellar Horizon](https://developers.stellar.org/docs/data/apis/horizon/api-reference/resources/accounts). It never requests signing credentials or submits transactions. Never enter a secret key.

- **Coverage.** A scan starts at the newest operation and reads up to 200, 1,000 or 4,000 records. Each [page](https://developers.stellar.org/docs/data/apis/horizon/api-reference/structure/pagination/page-arguments) uses the last paging token as its cursor. Duplicate operation IDs are ignored. A full final page triggers a visible warning that older payments may be missing.
- **Dates.** Filters apply to the loaded snapshot. Both endpoints are inclusive UTC calendar dates. Presets end on the latest loaded payment. Changing filters makes no additional Horizon requests. Refresh starts a new scan. Horizon can retain [limited history](https://developers.stellar.org/docs/data/apis/horizon/api-reference/errors/http-status-codes/horizon-specific/before-history).
- **Failures.** Each page allows up to three attempts with a 10-second socket timeout and bounded backoff for transient failures. A long [rate limit](https://developers.stellar.org/docs/data/apis/horizon/api-reference/structure/rate-limiting) delay stops the scan. A failed page or stalled cursor discards the new scan and leaves the prior view intact.
- **Privacy.** Live mode sends the public address to Horizon. The server binds to loopback, disables request logging and keeps up to eight live snapshots in memory until eviction or shutdown. Downloaded files contain public account and transaction identifiers. Keep them out of source control.

## How to read the numbers

| Measure | Interpretation |
| --- | --- |
| Incoming | Amount received in the selected asset |
| Outgoing | Amount spent in the selected asset |
| Net flow | Incoming minus outgoing, excluding fees |
| Payments | Count of supported operations in the selected asset |
| Asset mix | Share of payment count across all assets in the chosen dates |

The unit of analysis is a successful payment operation between different base accounts. Multiple operations can share a transaction hash. Native XLM has its own identity. Every issued asset is identified by its case-sensitive code and issuer. No prices or exchange rates are assumed.

For a **path payment**, the sender's side uses `source_amount` and the source asset. The recipient's side uses `amount` and the destination asset. For example, sending 5 XLM to deliver 0.6 USD records 5 XLM outgoing for the sender and 0.6 USD incoming for the recipient.

The dashboard covers classic payments and both strict-send and strict-receive path payments. It excludes self-transfers, failed operations, account creation and merges, trades, smart-contract events and fees. Muxed subaccounts are grouped under their base G address. Net flow therefore cannot be used to reconstruct an account balance.

### Precision and exports

Amounts are parsed as integers in units of 10⁻⁷. Python sums those integers separately for every asset. The summary cards round amounts of at least one unit to two decimals. Hover over a total for its exact value. Chart coordinates use approximations for plotting only. Longer ranges are grouped into at most 60 intervals, including empty days.

The history direction switch, sorting and pagination affect the table only. Both exports include every matching row for **both directions** within the selected asset and dates.

- **CSV** includes source, account, scan-limit flag, operation ID, UTC timestamp, type, direction, counterparty, asset code, issuer, amount and transaction hash. Import IDs and amounts as text in spreadsheet software to preserve every digit.
- **JSON** includes the selected rows, exact totals, chart intervals, asset counts, filters and scan metadata. Amounts are fixed-point strings with seven decimals. Row amounts are unsigned and the direction is a separate field.

## Development

Use a virtual environment for the optional test tools.

```bash
python -m venv .venv
# macOS or Linux
source .venv/bin/activate
# Windows PowerShell
# .\.venv\Scripts\Activate.ps1

python -m pip install -e ".[dev]"
python -m pytest -q --ignore=tests/test_browser.py
ruff check stellar_analytics tests
ruff format --check stellar_analytics tests
```

The optional Chromium suite verifies filtering, chart controls, mobile layout, validation, live mode with a stub, and downloaded file contents.

```bash
python -m pip install -e ".[dev,browser]"
python -m playwright install chromium --only-shell
python -m pytest -q
```

Set `UPDATE_SCREENSHOT=1` when running the browser tests to regenerate the README screenshot from the deterministic demo. CI checks Python 3.11–3.14, installed package assets and the Chromium suite. Tests never require a live account.

| Module | Responsibility |
| --- | --- |
| [horizon.py](stellar_analytics/horizon.py) | Read-only requests, retries, pagination and deduplication |
| [model.py](stellar_analytics/model.py) | Address validation, operation semantics and fixed-point conversion |
| [analytics.py](stellar_analytics/analytics.py) | Filtering, exact totals, time series and CSV serialization |
| [server.py](stellar_analytics/server.py) | Local HTTP endpoints and bounded in-memory snapshots |
| [static/](stellar_analytics/static/) | Responsive UI, SVG charts and report downloads |

This is a local analytics tool. Keep the server on loopback. It is designed for a single user and has no authentication or public hosting configuration.
