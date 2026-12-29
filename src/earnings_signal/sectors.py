"""Find the sector of each company as it was known on the day of the call.

The Wikipedia list of S&P 500 companies gives the GICS sector of each member. Its past
versions, one per quarter, also cover the members that have left the index since.

Usage: uv run python -m earnings_signal.sectors
"""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

from earnings_signal import prices

FOLDER = prices.RAW / "sectors"
DATES = pd.date_range("2010-10-01", "2024-10-01", freq="QS")
API = "https://en.wikipedia.org/w/api.php?"
# Old ticker: later ticker, for companies that no SEC identifier links.
RENAMED = {
    "CDAY": "DAY",  # Ceridian, Dayforce
    "DV": "ATGE",  # DeVry, Adtalem
    "ERTS": "EA",  # Electronic Arts
    "FBHS": "FBIN",  # Fortune Brands
    "FII": "FHI",  # Federated Investors, Federated Hermes
    "FLT": "CPAY",  # Fleetcor, Corpay
    "FO": "BEAM",  # Fortune Brands, Beam
    "JDSU": "VIAV",  # JDS Uniphase, Viavi
    "KFT": "MDLZ",  # Kraft Foods, Mondelez
    "LTD": "BBWI",  # Limited Brands, Bath & Body Works
    "MHP": "SPGI",  # McGraw-Hill, S&P Global
    "MYL": "VTRS",  # Mylan, Viatris
    "PCS": "TMUS",  # MetroPCS, T-Mobile US
    "PEAK": "DOC",  # Healthpeak
    "SAI": "LDOS",  # SAIC, Leidos
    "VIA-B": "VIAB",  # Viacom
}
PAUSE = 3  # seconds between two pages
SECTORS = (
    "Communication Services",
    "Consumer Discretionary",
    "Consumer Staples",
    "Energy",
    "Financials",
    "Health Care",
    "Industrials",
    "Information Technology",
    "Materials",
    "Real Estate",
    "Telecommunication Services",
    "Utilities",
)
# Spellings found in past versions.
_SPELLINGS = {name.lower(): name for name in SECTORS} | {
    "telecommunications services": "Telecommunication Services",
    "consumer discretion": "Consumer Discretionary",
}
# {{NyseSymbol|MMM}} or [https://... MMM]. Share classes appear as BRK.B, BRK.b or BRKb.
_TICKER = re.compile(
    r"(?:\{\{[^{}|]*\|\s*|\[https?://\S+\s+)([A-Z]+)(?:[.\-]?([a-z])|[.\-]([A-Z]))?\s*[|}\]]"
)
_CIK = re.compile(r"\b000\d{7}\b")
# A sector stays valid for a year after the last version listing the company. A company
# that has just joined the index takes the sector of the next version.
PAST, NEXT = pd.Timedelta(days=400), pd.Timedelta(days=100)


def _fetch(request: urllib.request.Request) -> bytes:
    """Read a page, waiting as long as Wikipedia asks when it limits the pace."""
    for _ in range(5):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise
            wait = error.headers.get("Retry-After", "")
            time.sleep(min(int(wait) if wait.isdigit() else 30, 120))
    raise RuntimeError("Wikipedia keeps limiting the pace: run again later to resume")


def download() -> None:
    """Save the version of the page that was online at the start of each quarter."""
    for day in DATES:
        path = FOLDER / f"{day:%Y-%m-%d}.json"
        if path.exists():
            continue
        query = {
            "action": "query",
            "prop": "revisions",
            "titles": "List of S&P 500 companies",
            "rvstart": f"{day:%Y-%m-%d}T00:00:00Z",
            "rvdir": "older",
            "rvlimit": 1,
            "rvprop": "ids|timestamp|content",
            "rvslots": "main",
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
        }
        request = urllib.request.Request(
            API + urllib.parse.urlencode(query),
            headers={"User-Agent": "earnings-call-research/0.1 (python-urllib)"},
        )
        page = _fetch(request)
        json.loads(page)["query"]["pages"][0]["revisions"][0]  # fails if the page is missing
        prices._write_once(path, page)
        time.sleep(PAUSE)


def parse_page(text: str) -> dict[str, tuple[str, str | None, str | None]]:
    """Read {ticker: (sector, SEC identifier, company name)} from the wikitext of the page."""
    table = re.sub(r"<!--.*?-->", "", text[text.index("{|") :], flags=re.DOTALL)
    table = table[: table.index("\n|}")]
    companies = {}
    for row in re.split(r"\n\|-", table)[1:]:
        ticker = _TICKER.search(row)
        cells = [c.strip(" []\t\n") for c in re.split(r"\|\||\n\|", row)]
        sector = next((_SPELLINGS[c.lower()] for c in cells if c.lower() in _SPELLINGS), None)
        if ticker and sector:
            share_class = ticker[2] or ticker[3]
            symbol = "-".join(filter(None, [ticker[1], (share_class or "").upper()]))
            identifier = _CIK.search(row)
            # The company is in the cell that follows the ticker, except in one version.
            after = (c.strip(" []{}\t\n") for c in re.split(r"\|\||\n\|", row[ticker.end() :]))
            name = next(filter(None, after), None)
            if name and name.startswith("http"):
                name = None
            companies[symbol] = (sector, identifier and identifier[0], name)
    return companies


def load() -> pd.DataFrame:
    """One row per company and version: ticker, sector, cik, name, listed_on."""
    rows = []
    for path in sorted(FOLDER.glob("*.json")):
        revision = json.loads(path.read_text(encoding="utf-8"))["query"]["pages"][0]["revisions"][0]
        page = parse_page(revision["slots"]["main"]["content"])
        day = pd.Timestamp(path.stem)
        rows += [(ticker, *known, day) for ticker, known in page.items()]
    return pd.DataFrame(rows, columns=["ticker", "sector", "cik", "name", "listed_on"])


def add_other_names(listed: pd.DataFrame) -> pd.DataFrame:
    """List each company under all its tickers, past and future.

    Some sources use the latest ticker for all dates. The SEC identifier, given by the page
    since 2014, links the tickers of a same company.
    """
    names = listed.dropna(subset=["cik"])[["cik", "ticker"]].drop_duplicates()
    pairs = names.merge(names, on="cik", suffixes=("", "_other"))[["ticker", "ticker_other"]]
    by_hand = pd.DataFrame(RENAMED.items(), columns=["ticker", "ticker_other"], dtype="str")
    pairs = pd.concat([pairs, by_hand]).query("ticker != ticker_other").drop_duplicates()
    others = listed.merge(pairs, on="ticker").assign(ticker=lambda d: d["ticker_other"])
    everything = pd.concat([listed, others[listed.columns]])
    return everything.drop_duplicates(["ticker", "listed_on"], keep="first")


def assign(calls: pd.DataFrame, listed: pd.DataFrame) -> pd.Series:
    """Give each call (ticker, session) the sector known on that day."""
    left = calls[["ticker", "session"]].reset_index(names="row").sort_values("session")
    right = (
        listed[["ticker", "sector", "listed_on"]]
        .astype({"listed_on": left["session"].dtype})
        .sort_values("listed_on")
    )
    found = [
        pd.merge_asof(
            left,
            right,
            left_on="session",
            right_on="listed_on",
            by="ticker",
            direction=direction,
            tolerance=tolerance,
        ).set_index("row")["sector"]
        for direction, tolerance in (("backward", PAST), ("forward", NEXT))
    ]
    return found[0].fillna(found[1]).reindex(calls.index)


if __name__ == "__main__":
    download()
    print(load().groupby("listed_on").size().to_string())
