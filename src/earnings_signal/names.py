"""Check that the prices served by Tiingo belong to the right company.

Tiingo files prices by ticker and serves the last holder of the ticker for all dates. For
each index member, two signs of another company are looked for while prices are available:

- the name given by Tiingo differs from the one on the Wikipedia page of the time;
- the SEC identifier on these pages changes, as when a buyer takes the name it bought.

A case is then settled by hand: WRONG_COMPANY in prices.py, or CHECKED below.

Usage: uv run python -m earnings_signal.names
"""

import json
import re
import urllib.request

import pandas as pd

from earnings_signal import prices, sectors

SOURCE = prices.RAW / "tiingo_names.json"
URL = "https://api.tiingo.com/tiingo/fundamentals/meta?columns=ticker,name"
# Same company, checked one by one on 2026-12-30.
_CHECKED = {
    "The company changed its name, or the page shortens it": (
        "ADM ADP AIG AMD APA ATI AVGO BXP CNX CPAY CPWR FIS FTI GE GOOGL HPQ IBM IFF K LOW NOV ODP "
        "OI PHM RTX SLB UAL UNH USB WAB WEC"
    ),
    # AGN is here for its change of 2018: its earlier prices are dropped in prices.py.
    "The identifier changed with the legal form or because of the page, not the prices": (
        "AGN BG CI DD DIS EVHC FOXA GGP HBI JKHY KHC MDT MYL NAVI URI WBA WRK XRX"
    ),
    "Another company once had the ticker, but dates or prices are those of the member": (
        "COR CTRA DOC HAR IPG LH PARA WBD"
    ),
    "No name at Tiingo, but dates or prices are those of the member": (
        "ANR CMCSK DISCK DPS FOX GOOG JDSU NWS UA UA-C WYN"
    ),
}
CHECKED = {ticker for tickers in _CHECKED.values() for ticker in tickers.split()}
_LEGAL = re.compile(
    r"\b(inc|incorporated|corp|corporation|co|company|companies|cos|ltd|limited|plc|llc|lp|nv|sa|ag"
    r"|se|the|of|and|class|a|b|c|new|com)\b"
)
# Words that do not tell two companies apart.
_COMMON = re.compile(
    r"group|holdings?|trust|international|technologies|industries|financial|energy|resources"
    r"|services|systems|partners|us|usa|american|united|national|general"
)


def download() -> None:
    """Save Tiingo's list of companies: one request, whatever the number of tickers."""
    if SOURCE.exists():
        return
    request = urllib.request.Request(
        URL, headers={"Authorization": f"Token {prices.read_api_key()}"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        content = response.read()
    if len(json.loads(content)) < 1000:
        raise RuntimeError("Tiingo did not return its list of companies")
    prices._write_once(SOURCE, content)


def load() -> dict[str, list[str]]:
    """Names of every company known under each ticker."""
    names: dict[str, list[str]] = {}
    for company in json.loads(SOURCE.read_text(encoding="utf-8")):
        names.setdefault(prices.normalize(company["ticker"]), []).append(company["name"] or "")
    return names


def same_name(first: str, second: str) -> bool:
    """True when two names share a meaningful word, or start alike once put together."""

    def words(name: str) -> list[str]:
        plain = re.sub(r"[^a-z0-9 ]", " ", re.sub(r"['.`]", "", name.lower()))
        return _LEGAL.sub(" ", plain).split()

    a, b = words(first), words(second)
    if not a or not b:
        return False
    own_a, own_b = ([w for w in name if not _COMMON.fullmatch(w)] for name in (a, b))
    if own_a and own_b:
        return bool(set(own_a) & set(own_b)) or "".join(own_a)[:6] == "".join(own_b)[:6]
    # Only common words, as in "United Technologies": one name must contain the other.
    return set(a) <= set(b) or set(b) <= set(a)


def differences(
    pages: pd.DataFrame, names: dict[str, list[str]], ranges: dict[str, tuple]
) -> pd.DataFrame:
    """Members whose name or identifier does not match, on dates when prices are used."""
    rows = []
    for ticker, listed in pages.groupby("ticker"):
        since = prices.WRONG_COMPANY.get(ticker, "1900-01-01")
        if ticker not in ranges or since is None:
            continue
        first, last = (pd.Timestamp(d) for d in ranges[ticker])
        # A version of the page can be a few weeks late on a change of company.
        first = max(first, pd.Timestamp(since) + pd.Timedelta(days=100))
        listed = listed[listed["listed_on"].between(first, last)]
        found = names.get(ticker, [""])
        # With several holders of a ticker, all must match: which one is served is unknown.
        for name in listed["name"].dropna().unique():
            if not all(same_name(name, other) for other in found):
                rows.append((ticker, "name", name, " / ".join(found)))
        if listed["cik"].nunique() > 1:
            rows.append((ticker, "identifier", listed["name"].iloc[-1], " / ".join(found)))
    return pd.DataFrame(rows, columns=["ticker", "sign", "on the page", "at Tiingo"])


def to_check() -> pd.DataFrame:
    download()
    found = differences(sectors.load(), load(), prices.load_sources()[1])
    return found[~found["ticker"].isin(CHECKED)].drop_duplicates(["ticker", "sign"])


if __name__ == "__main__":
    doubtful = to_check()
    print(f"{len(CHECKED)} cases already checked, {len(doubtful)} left")
    if len(doubtful):
        print(doubtful.to_string(index=False))
