"""Align each call with prices and index membership, using only trading days.

    J-1          J            J+1                              J+1+HORIZON
     |--- immediate reaction ---|------- return to predict --------|

J is the day of the call, or the next trading day. Calls held after the close only move
prices on J+1, so the reaction always runs until the close of J+1, whatever the hour.

Writes data/interim/events.parquet, one row per call.

Usage: uv run python -m earnings_signal.events
"""

from pathlib import Path

import numpy as np
import pandas as pd

from earnings_signal import prices, sectors

OUTPUT = Path("data/interim/events.parquet")
# Stops just before the next quarterly announcement, usually 63 trading days later.
HORIZON = 60
FINAL_TEST_START = pd.Timestamp("2020-01-01")
FORWARD = ["forward", "forward_excess"]
# Past performance is hidden too: in the final test, it shows the returns of earlier calls.
RETURNS = ["reaction", "reaction_excess", *FORWARD, "past_return"]
YEAR, MONTH = 252, 21  # in sessions
MIN_BETA_DAYS = 120


def membership_sources(calls: pd.DataFrame) -> pd.Series:
    """Number of membership sources (0 to 2) listing the ticker on the day of the call."""
    intervals = pd.read_csv(
        prices.RAW / "membership_intervals.csv", parse_dates=["opt_in", "opt_out"]
    )
    spans: dict[str, list] = {}
    for r in intervals.itertuples():
        spans.setdefault(prices.normalize(r.symbol), []).append((r.opt_in, r.opt_out))

    changes = pd.read_csv(prices.RAW / "membership_events.csv")
    changes = changes[changes["event_type"] == "ticker_change"].dropna(subset=["new_symbol"])
    renamed = {
        prices.normalize(r.old_symbol): prices.normalize(r.new_symbol) for r in changes.itertuples()
    }
    snapshots = pd.read_csv(prices.RAW / "membership_snapshots.csv", parse_dates=["date"])
    snapshots = snapshots.sort_values("date")
    listed = []
    for tickers in snapshots["tickers"]:
        names = {prices.normalize(t) for t in tickers.split(",")}
        listed.append(names | {renamed[t] for t in names if t in renamed})

    days = calls["date"].dt.normalize()
    positions = snapshots["date"].searchsorted(days, side="right") - 1
    counts = [
        any(start <= day and (pd.isna(end) or day < end) for start, end in spans.get(ticker, []))
        + (ticker in listed[position])
        for ticker, day, position in zip(calls["ticker"], days, positions, strict=True)
    ]
    return pd.Series(counts, index=calls.index)


def place_in_calendar(days: pd.Series, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """Find J and the end of the return window, which do not depend on the stock."""
    j = sessions.searchsorted(days.dt.normalize())
    if len(j) and (j.min() < 1 or j.max() + 1 + HORIZON >= len(sessions)):
        raise ValueError("The benchmark does not cover every call and its return window")
    return pd.DataFrame(
        {
            "j": j,
            "session": sessions[j],
            "known": sessions[j + 1],
            "window_end": sessions[j + 1 + HORIZON],
        },
        index=days.index,
    )


def known_before(j: int, close: np.ndarray, index: np.ndarray) -> dict:
    """Describe a stock before the call, with prices up to the close of J-1 only.

    past_return: return over the past year, leaving out the last month as is usual.
    beta: sensitivity to the index over the past year.
    """
    first = max(0, j - YEAR)
    stock = np.diff(np.log(close[first:j]))
    market = np.diff(np.log(index[first:j]))
    seen = ~np.isnan(stock)
    beta = np.nan
    if seen.sum() >= MIN_BETA_DAYS:
        beta = np.cov(stock[seen], market[seen])[0, 1] / market[seen].var(ddof=1)
    past = close[j - MONTH] / close[j - YEAR] - 1 if j >= YEAR else np.nan
    return {"past_return": past, "beta": beta}


def clean_close(stock: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.Series:
    """Adjusted close on each session.

    A short trading halt keeps the previous price; a delisted stock has no price.
    """
    close = stock["adjClose"].reindex(sessions)
    return close.ffill(limit=5).where(close.bfill().notna())


def align(positions: pd.Series, stock: pd.DataFrame, benchmark: pd.DataFrame) -> pd.DataFrame:
    """Measure the reaction and the following return of one stock after each call."""
    sessions = benchmark.index
    quotes = stock.reindex(sessions)
    traded = np.flatnonzero(quotes["adjClose"].notna())
    last = traded[-1] if len(traded) else -1
    close = clean_close(stock, sessions).to_numpy()
    volume = quotes["adjVolume"].to_numpy()
    index = benchmark["adjClose"].to_numpy()

    rows = []
    for j in positions:
        row = {"status": "no_price"}
        rows.append(row)
        if np.isnan(close[j - 1]) or np.isnan(close[j + 1]):
            continue
        # When the stock is delisted during the window, both returns stop on its last day.
        end = min(j + 1 + HORIZON, last)
        recent = volume[max(0, j - 21) : j - 1]
        usual = np.nanmedian(recent) if j > 5 and not np.isnan(recent).all() else np.nan
        reaction, forward = close[j + 1] / close[j - 1] - 1, close[end] / close[j + 1] - 1
        row |= {
            "status": "ok",
            "reaction": reaction,
            "reaction_excess": reaction - (index[j + 1] / index[j - 1] - 1),
            "forward": forward,
            "forward_excess": forward - (index[end] / index[j + 1] - 1),
            "days_held": end - (j + 1),
            "volume_j": volume[j] / usual if usual else np.nan,
            "volume_j1": volume[j + 1] / usual if usual else np.nan,
            "dollar_volume": usual * close[j - 1],
        } | known_before(j, close, index)
    return pd.DataFrame(rows, index=positions.index)


def drop_repeated_texts(events: pd.DataFrame) -> pd.DataFrame:
    """Keep one row per text.

    The same text under one ticker keeps its latest date, the safe choice. Under several
    tickers (share classes, misfiled calls) it keeps the most traded usable stock.
    """
    ranked = events.assign(usable=events["status"] == "ok").sort_values(
        ["usable", "dollar_volume", "date"], na_position="first"
    )
    same_ticker = ranked.sort_values("date").duplicated(["ticker", "text_hash"], keep="last")
    ranked = ranked[~same_ticker.reindex(ranked.index)]
    repeated = ranked["text_hash"].notna() & ranked.duplicated("text_hash", keep="last")
    return ranked[~repeated].drop(columns="usable").sort_values(["date", "ticker"])


def assign_period(events: pd.DataFrame) -> pd.Series:
    """Split calls so that no development return overlaps the final test period."""
    period = pd.Series("development", index=events.index)
    period[events["window_end"] >= FINAL_TEST_START] = "purged"
    period[events["date"] >= FINAL_TEST_START] = "final_test"
    return period


def hide_final_test(events: pd.DataFrame) -> pd.DataFrame:
    """Remove every return that uses a price of the final test period.

    The reaction to a call of late 2019 stays: the portfolio of that time could see it.
    """
    events = events.copy()
    events.loc[events["period"] != "development", FORWARD] = np.nan
    events.loc[events["known"] >= FINAL_TEST_START, RETURNS] = np.nan
    return events


def build(unlock_final_test: bool = False) -> pd.DataFrame:
    """Build all events. The final test must be unlocked once, with explicit approval."""
    prices.download_sources()
    calls = pd.read_parquet("data/interim/calls.parquet", columns=["symbol", "date", "text_hash"])
    calls = calls[calls["date"].dt.year.between(2011, 2024)].copy()
    calls["ticker"] = calls["symbol"].map(prices.normalize)
    calls["member_sources"] = membership_sources(calls)

    benchmark = prices.load_prices(prices.BENCHMARK)
    calls = calls.join(place_in_calendar(calls["date"], benchmark.index))
    aligned = []
    for ticker, group in calls.groupby("ticker"):
        if (prices.RAW / "prices" / f"{ticker}.csv").exists():
            aligned.append(align(group["j"], prices.load_prices(ticker), benchmark))
        else:
            aligned.append(pd.DataFrame({"status": "no_file"}, index=group.index))
    events = drop_repeated_texts(calls.drop(columns="j").join(pd.concat(aligned)))
    events["period"] = assign_period(events)
    sectors.download()
    events["sector"] = sectors.assign(events, sectors.add_other_names(sectors.load()))
    return events if unlock_final_test else hide_final_test(events)


def main() -> None:
    events = build()
    events.to_parquet(OUTPUT)
    members = events[events["member_sources"] > 0]
    print(f"{len(events)} calls, {len(members)} by index members")
    print(pd.crosstab(members["date"].dt.year, members["status"]).to_string())
    print(members["period"].value_counts().to_string())


if __name__ == "__main__":
    main()
