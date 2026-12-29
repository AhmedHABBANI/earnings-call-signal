"""Download end-of-day prices for historical S&P 500 members from Tiingo.

Resumable: one file per ticker, never overwritten. The free plan allows 500 symbols
per month and 50 requests per hour, so the full universe takes two monthly runs.

Usage: uv run python -m earnings_signal.prices --max 480
"""

import argparse
import csv
import io
import os
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterable
from datetime import date
from pathlib import Path

import pandas as pd

RAW = Path("data/raw")
STUDY_START, STUDY_END = date(2011, 1, 1), date(2024, 12, 31)
# One extra year for risk estimation, six extra months to measure the last returns.
PRICE_START, PRICE_END = date(2010, 1, 1), date(2025, 6, 30)
BENCHMARK = "SPY"
# Tickers taken over by another company, either recycled later or kept by the buyer after a
# merger. Tiingo serves the prices of the last holder for all dates. Only prices from this date
# on belong to the index member (None: none of them). `names.py` looks for such cases.
WRONG_COMPANY = {
    "AA": None,  # Alcoa until its 2016 split, now Howmet; the new Alcoa
    "AGN": "2015-06-15",  # Allergan, until Actavis bought it and took its name
    "BBT": None,  # BB&T, now Truist; the prices are those of a small bank
    "CB": "2016-01-15",  # Chubb Corporation, until ACE bought it and took its name
    "EP": None,  # El Paso, acquired in 2012; Empire Petroleum
    "GAS": "2011-12-12",  # Nicor, until AGL Resources bought it and took the ticker
    "IR": "2020-03-02",  # Ingersoll-Rand, now Trane (TT); Gardner Denver
    "JCI": "2016-09-06",  # Johnson Controls, until its merger with Tyco, whose prices are served
    "LSI": None,  # LSI Corporation, acquired in 2014; Sovran, later Life Storage
    "SUN": None,  # Sunoco, acquired in 2012; Sunoco LP
}

_GITHUB = "https://raw.githubusercontent.com"
SOURCES = {
    # Membership files are pinned to a commit so that the universe is reproducible.
    "membership_snapshots.csv": f"{_GITHUB}/hanshof/sp500_constituents/"
    "a91ef88fad5ace83bed1f3452f451247295bcd18/sp_500_historical_components.csv",
    "membership_intervals.csv": f"{_GITHUB}/unliftedq/index-constitution/"
    "d001634798d547be7b51a260dc46fd2562cc9e97/history/sp500.csv",
    "membership_events.csv": f"{_GITHUB}/unliftedq/index-constitution/"
    "d001634798d547be7b51a260dc46fd2562cc9e97/event/us.csv",
    "tiingo_tickers.zip": "https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip",
}


class QuotaReached(Exception):
    """The API refused to serve more data for now."""


def normalize(ticker: str) -> str:
    """Use Tiingo's convention for share classes (BRK.B -> BRK-B)."""
    return ticker.strip().upper().replace(".", "-")


def members_from_snapshots(rows: Iterable[dict], start: date, end: date) -> set[str]:
    """Tickers present in the index at any time in [start, end], from dated snapshots."""
    before, members = None, set()
    for row in sorted(rows, key=lambda r: r["date"]):
        day = date.fromisoformat(row["date"])
        if day <= start:
            before = row
        elif day <= end:
            members.update(row["tickers"].split(","))
    if before:
        members.update(before["tickers"].split(","))
    return {normalize(t) for t in members if t.strip()}


def members_from_intervals(rows: Iterable[dict], start: date, end: date) -> set[str]:
    """Tickers present in the index at any time in [start, end], from membership intervals."""
    return {
        normalize(r["symbol"])
        for r in rows
        if date.fromisoformat(r["opt_in"]) <= end
        and (not r["opt_out"] or date.fromisoformat(r["opt_out"]) > start)
    }


def served_ranges(rows: Iterable[dict]) -> dict[str, tuple[date, date]]:
    """Price range actually served per ticker, for US stocks.

    When a ticker has been recycled, Tiingo lists every holder but only serves the most
    recent one. A stock whose ticker now belongs to an ETF is therefore unavailable.
    """
    latest: dict[str, tuple[date, date, bool]] = {}
    for r in rows:
        if not r["startDate"] or not r["endDate"]:
            continue
        start, end = date.fromisoformat(r["startDate"]), date.fromisoformat(r["endDate"])
        is_us_stock = r["assetType"] == "Stock" and r["priceCurrency"] == "USD"
        ticker = normalize(r["ticker"])
        if ticker not in latest or end > latest[ticker][1]:
            latest[ticker] = (start, end, is_us_stock)
    return {t: (start, end) for t, (start, end, is_us_stock) in latest.items() if is_us_stock}


def plan(
    members: set[str], ranges: dict[str, tuple[date, date]], start: date, end: date
) -> tuple[list[str], list[str]]:
    """Split members into (to download, unavailable).

    Earliest delistings come first: their history is lost once the ticker is recycled.
    """
    available = {
        t for t in members if t in ranges and ranges[t][0] <= end and ranges[t][1] >= start
    }
    return sorted(available, key=lambda t: (ranges[t][1], t)), sorted(members - available)


def read_api_key(env_file: Path = Path(".env")) -> str:
    key = os.environ.get("TIINGO_API_KEY", "")
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "TIINGO_API_KEY":
                key = value
    key = key.strip().strip("\"'")
    if not key:
        raise SystemExit("Missing key: .env must contain a line TIINGO_API_KEY=your_key")
    return key


def _write_once(path: Path, content: bytes) -> None:
    """Write atomically, so that an interrupted run never leaves a truncated file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(content)
    partial.replace(path)


def download_sources() -> None:
    for name, url in SOURCES.items():
        if not (RAW / name).exists():
            with urllib.request.urlopen(url, timeout=60) as response:
                _write_once(RAW / name, response.read())


def load_sources() -> tuple[set[str], dict[str, tuple[date, date]]]:
    download_sources()

    def rows(name: str) -> list[dict]:
        return list(csv.DictReader(io.StringIO((RAW / name).read_text(encoding="utf-8-sig"))))

    with zipfile.ZipFile(RAW / "tiingo_tickers.zip") as archive:
        text = archive.read(archive.namelist()[0]).decode("utf-8")
    members = members_from_snapshots(rows("membership_snapshots.csv"), STUDY_START, STUDY_END)
    members |= members_from_intervals(rows("membership_intervals.csv"), STUDY_START, STUDY_END)
    return members, served_ranges(csv.DictReader(io.StringIO(text)))


def fetch(ticker: str, key: str) -> bytes | None:
    """Return the price history as CSV, or None when there is no price in the period."""
    request = urllib.request.Request(
        f"https://api.tiingo.com/tiingo/daily/{ticker}/prices"
        f"?startDate={PRICE_START}&endDate={PRICE_END}&format=csv",
        headers={"Authorization": f"Token {key}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise QuotaReached("HTTP 429") from None
        if error.code == 404:
            return None
        raise
    if body.startswith(b"date,"):
        return body if body.count(b"\n") > 1 else None
    if body.strip() in (b"", b"[]"):
        return None
    # Quota messages can come back as plain text with a 200 status.
    raise QuotaReached(body[:200].decode("utf-8", "replace"))


def load_prices(ticker: str, folder: Path = RAW / "prices") -> pd.DataFrame:
    """Read a raw price file, without prices of another company or frozen after a delisting.

    After an acquisition, Tiingo can repeat the last price for months with no volume.
    Kept as is, these rows would look like real days with a zero return.
    """
    prices = pd.read_csv(folder / f"{ticker}.csv", parse_dates=["date"], index_col="date")
    if ticker in WRONG_COMPANY:
        since = WRONG_COMPANY[ticker]
        prices = prices.loc[since:] if since else prices.iloc[:0]
    traded = prices.index[prices["volume"] > 0]
    return prices.loc[: traded[-1]] if len(traded) else prices.iloc[:0]


def remaining() -> tuple[list[str], list[str]]:
    """Tickers still to download, and members without prices at Tiingo."""
    members, ranges = load_sources()
    queue, unavailable = plan(members, ranges, STUDY_START, STUDY_END)
    folder = RAW / "prices"
    # An ".empty" file records a ticker already requested without result.
    todo = [
        t
        for t in [BENCHMARK, *queue]
        if not (folder / f"{t}.csv").exists() and not (folder / f"{t}.empty").exists()
    ]
    return todo, unavailable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max", type=int, default=480, help="symbols to request in this run")
    parser.add_argument("--pause", type=float, default=75, help="seconds between two requests")
    args = parser.parse_args()

    key = read_api_key()
    folder = RAW / "prices"
    todo, unavailable = remaining()
    print(f"{len(unavailable)} members without prices at Tiingo, {len(todo)} to download")

    batch = todo[: args.max]
    for i, ticker in enumerate(batch):
        if i:
            time.sleep(args.pause)
        try:
            content = fetch(ticker, key)
        except QuotaReached as reason:
            print(f"Quota reached at {ticker} ({reason}). Run again later to resume.")
            return
        _write_once(folder / f"{ticker}.{'csv' if content else 'empty'}", content or b"")
        print(f"[{i + 1}/{len(batch)}] {ticker} {'ok' if content else 'no price'}", flush=True)
    print(f"{len(todo) - len(batch)} symbols left for the next run")


if __name__ == "__main__":
    main()
