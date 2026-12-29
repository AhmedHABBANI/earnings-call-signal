"""Rehearse the whole study on invented files with the same format as the real ones.

The invented files are written in a temporary folder, from which the study is run as it will
be on real data. No real price or score is read. Some known defects of the real files are
reproduced: a delisted stock whose last price is repeated, a company served under two
tickers, and a stock outside the index with absurd returns.

Usage: uv run python -m earnings_signal.rehearsal
"""

import contextlib
import json
import os
import string
import tempfile
import zipfile
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from earnings_signal import events, prices, sectors, study
from earnings_signal import names as tiingo_names
from earnings_signal.portfolio_simulation import simulate

QUARTERS = 42  # until early 2021, so that the final test period exists and must stay hidden
DELISTED, RENAMED, OUTSIDER, NEW_NAME = "XXAAB", "XXAAC", "XXAAD", "XXNEW"
DELISTED_ON, RENAMED_ON = pd.Timestamp("2015-06-30"), pd.Timestamp("2014-07-01")
WORLDS = {"no signal": 0.0, "signal of 0.05": 0.05}


def write_files(folder: Path, seed: int, signal: float, companies: int, shock: float = 0) -> None:
    """Invent every input of the study. `shock` only changes prices of the final test period."""
    raw, interim = folder / prices.RAW, folder / study.INTERIM
    for path in (raw / "prices", folder / sectors.FOLDER, interim):
        path.mkdir(parents=True)
    market = simulate(seed, signal, companies, QUARTERS)
    rng = np.random.default_rng(seed + 10_000)
    sessions = market.returns.index
    letters = product("X", "X", *[string.ascii_uppercase] * 3)
    names = {t: "".join(next(letters)) for t in market.returns.columns}
    returns = market.returns.rename(columns=names).assign(**{prices.BENCHMARK: market.index})

    returns[OUTSIDER] = rng.normal(0, 0.3, len(returns)).clip(-0.6, 0.6)
    late = sessions >= events.FINAL_TEST_START
    returns.loc[late] += shock * rng.normal(size=(late.sum(), returns.shape[1]))
    close = 50 * (1 + returns).cumprod()
    volume = rng.uniform(5e7, 15e7, close.shape) / close  # in shares, for 50 to 150 M$ a day
    gone = sessions > DELISTED_ON
    close.loc[gone, DELISTED] = close.loc[~gone, DELISTED].iloc[-1]
    volume.loc[gone, DELISTED] = 0
    close, volume = (t.assign(**{NEW_NAME: t[RENAMED]}) for t in (close.copy(), volume.copy()))
    for ticker in close:
        quotes = pd.DataFrame({"close": close[ticker], "volume": volume[ticker]})
        quotes = quotes.assign(adjClose=quotes["close"], adjVolume=quotes["volume"])
        quotes.to_csv(raw / "prices" / f"{ticker}.csv", index_label="date")

    members = [t for t in names.values() if t != OUTSIDER]
    pd.DataFrame({"date": ["2009-12-31"], "tickers": [",".join(members)]}).to_csv(
        raw / "membership_snapshots.csv", index=False
    )
    pd.DataFrame({"symbol": members, "opt_in": "2009-12-31", "opt_out": None}).to_csv(
        raw / "membership_intervals.csv", index=False
    )
    change = {"event_type": "ticker_change", "old_symbol": RENAMED, "new_symbol": NEW_NAME}
    pd.DataFrame([change]).to_csv(raw / "membership_events.csv", index=False)
    served = pd.DataFrame({"ticker": close.columns, "assetType": "Stock", "priceCurrency": "USD"})
    served = served.assign(startDate="2010-01-04", endDate=f"{sessions[-1]:%Y-%m-%d}")
    with zipfile.ZipFile(raw / "tiingo_tickers.zip", "w") as archive:
        archive.writestr("supported_tickers.csv", served.to_csv(index=False))

    known = [
        {"ticker": t.lower(), "name": f"Company {RENAMED if t == NEW_NAME else t} Inc"}
        for t in close
    ]
    (folder / tiingo_names.SOURCE).write_text(json.dumps(known), encoding="utf-8")

    for day in sectors.DATES:
        rows = [
            f"|{{{{NyseSymbol|{NEW_NAME if t == RENAMED and day >= RENAMED_ON else t}}}}}"
            f" || [[Company {t}]] || {sectors.SECTORS[i % 10]} || {i + 1:010}"
            for i, t in enumerate(names.values())
        ]
        page = '{| class="wikitable"\n|-\n' + "\n|-\n".join(rows) + "\n|}"
        content = {"query": {"pages": [{"revisions": [{"slots": {"main": {"content": page}}}]}]}}
        path = folder / sectors.FOLDER / f"{day:%Y-%m-%d}.json"
        path.write_text(json.dumps(content), encoding="utf-8")

    # The invented score is known at the close of J+1: the call is held on J, after the close.
    positions = sessions.get_indexer(market.calls["known"])
    calls = market.calls[positions + events.HORIZON < len(sessions)]
    date = sessions[sessions.get_indexer(calls["known"]) - 1] + pd.Timedelta(hours=17)
    # As in the real transcripts, a company appears under its latest ticker at all dates.
    symbol = calls["ticker"].map(names).replace({RENAMED: NEW_NAME})
    calls = pd.DataFrame({"symbol": symbol, "date": date, "score": calls["score"]})
    calls = calls.reset_index(drop=True)
    calls.assign(text_hash=calls.index.astype(str))[["symbol", "date", "text_hash"]].to_parquet(
        interim / "calls.parquet"
    )
    # Only the main variant is the invented score: the others are noisy copies.
    for source, name in study.SOURCES.items():
        table = calls[["symbol", "date"]].copy()
        for variant in study.VARIANTS:
            if variant.startswith(source):
                noise = 0 if variant == study.MAIN else rng.normal(size=len(calls))
                table[variant.removeprefix(f"{source}_")] = calls["score"] + noise
        table.to_parquet(interim / name)


def main() -> None:
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    for seed, (name, signal) in enumerate(WORLDS.items()):
        with tempfile.TemporaryDirectory() as folder:
            write_files(Path(folder), seed, signal, companies=450)
            with contextlib.chdir(folder):
                _, report = study.run(f"INVENTED DATA, {name}", min(6, os.cpu_count() or 1))
        print(report)


if __name__ == "__main__":
    main()
