"""Run the whole study on the development period: signal test, then portfolio.

Everything follows the rules fixed beforehand in docs/signal.md and docs/portfolio.md. The
program refuses to start while prices are missing, because the companies downloaded first
are those that left the index. It never reads a price of the final test period.

Writes results/development.md, which only contains aggregates.

Usage: uv run python -m earnings_signal.study
"""

import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from earnings_signal import backtest, evaluation, events, names, prices
from earnings_signal.events import FINAL_TEST_START

OUTPUT = Path("results/development.md")
INTERIM = Path("data/interim")
SOURCES = {"dictionary": "tone.parquet", "finbert": "finbert_tone.parquet"}
# The 12 variants, in the order of the log in docs/signal.md.
VARIANTS = [
    f"{source}_{words}_{kind}"
    for source in SOURCES
    for kind in ("tone", "change")
    for words in ("management", "prepared", "answers")
]
MAIN = VARIANTS[0]
FACTORS = ("reaction_excess", "past_return", "beta", "dollar_volume")
COSTS = (0.001, 0.002)
STRATEGIES = ("signal", "no_signal", "equal")
SUB_PERIODS = {"2011-2013": 2013, "2014-2016": 2016, "2017-2019": 2019}
# A sector has too few companies for the usual minimum of 50 calls per quarter.
SECTOR_MIN_CALLS = 20
# An index member trading less than this is probably another company with the same ticker.
SMALL = 10e6  # dollars a day
CHECKED = {"TIE"}  # Titanium Metals: right company, really that small


def load_calls() -> pd.DataFrame:
    """Calls by index members, with the 12 scores and what was known on the day."""
    calls = pd.read_parquet(events.OUTPUT)
    for source, name in SOURCES.items():
        columns = [v.removeprefix(f"{source}_") for v in VARIANTS if v.startswith(source)]
        scores = pd.read_parquet(INTERIM / name, columns=["symbol", "date", *columns])
        scores = scores.rename(columns={c: f"{source}_{c}" for c in columns})
        calls = calls.merge(scores, on=["symbol", "date"], how="left", validate="1:1")
    return calls[calls["member_sources"] > 0].reset_index(drop=True)


def same_stock(returns: pd.DataFrame) -> dict[str, str]:
    """Tickers with the prices of another one: {ticker to drop: ticker to keep}.

    A company that changed its ticker can be served under both. Two share classes of a
    company move differently enough to be left alone.
    """
    links = returns.corr(min_periods=60).to_numpy()
    days = returns.notna().sum()
    replaced = {}
    for a, b in zip(*np.nonzero(np.triu(np.nan_to_num(links) > 0.999, k=1)), strict=True):
        drop, keep = sorted((returns.columns[a], returns.columns[b]), key=lambda t: days[t])
        replaced.setdefault(drop, keep)
    return replaced


def load_market(calls: pd.DataFrame) -> tuple[backtest.Market, list[str]]:
    """Daily data for the portfolio, cut before the final test, and tickers to check."""
    index = prices.load_prices(prices.BENCHMARK)["adjClose"]
    index = index[index.index < FINAL_TEST_START]
    close, traded = {}, {}
    for path in sorted((prices.RAW / "prices").glob("*.csv")):
        stock = prices.load_prices(path.stem)
        stock = stock[stock.index < FINAL_TEST_START]
        if path.stem != prices.BENCHMARK and len(stock):
            close[path.stem] = events.clean_close(stock, index.index)
            traded[path.stem] = (stock["close"] * stock["volume"]).reindex(index.index)
    returns = pd.DataFrame(close).pct_change(fill_method=None).iloc[1:]

    pairs = returns.columns.repeat(len(returns)), np.tile(returns.index, returns.shape[1])
    pairs = pd.DataFrame({"ticker": pairs[0], "date": pairs[1]})
    listed = events.membership_sources(pairs).to_numpy() > 0
    members = pd.DataFrame(
        listed.reshape(returns.shape[::-1]).T, index=returns.index, columns=returns.columns
    )
    usual = pd.DataFrame(traded).reindex_like(members).where(members).median()
    to_check = sorted(set(usual.index[usual < SMALL]) - CHECKED)

    replaced = same_stock(returns)
    for drop, keep in replaced.items():
        members[keep] |= members[drop]
    kept = [t for t in returns.columns if t not in replaced]

    usable = calls[(calls["known"] < FINAL_TEST_START) & (calls["status"] == "ok")]
    usable = usable.assign(ticker=usable["ticker"].replace(replaced), score=usable[MAIN])
    market = backtest.Market(
        returns=returns[kept],
        index=index.pct_change().iloc[1:],
        members=members[kept],
        calls=usable[["ticker", "known", "score", "sector", *FACTORS]],
        factors=FACTORS,
        sector="sector",
    )
    return market, to_check


def coverage(calls: pd.DataFrame, market: backtest.Market) -> pd.DataFrame:
    """What the results rest on, year by year."""
    year = calls["date"].dt.year
    usable = calls[["forward_excess", MAIN, "sector", *FACTORS]].notna().all(axis=1)
    priced = market.members & market.returns.notna()
    return pd.DataFrame(
        {
            "calls by members": calls.groupby(year).size(),
            "used in the signal test": usable.groupby(year).sum(),
            "members with prices, average": priced.sum(axis=1).groupby(priced.index.year).mean(),
        }
    ).loc[2011 : FINAL_TEST_START.year - 1]


def signal_tables(panel: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The main variant alone, the 11 others corrected for their number, then stability."""
    options = {"controls": FACTORS, "sector": "sector"}
    main = evaluation.compare(panel, [MAIN], **options)
    # Alone, it needs no correction: the column only repeats p.
    main["p_corrected"] = np.nan
    others = evaluation.compare(panel, VARIANTS[1:], **options)
    year = panel["session"].dt.year
    period = pd.cut(year, [2010, *SUB_PERIODS.values()], labels=list(SUB_PERIODS)).astype(str)
    fifths = evaluation.quarterly(panel, MAIN, **options).filter(regex=r"^q\d$").mean()
    return {
        "variants": pd.concat([main, others]),
        "fifths": fifths.to_frame("return in excess of the index, 60 sessions"),
        "sub-periods": evaluation.breakdown(panel.assign(period=period), MAIN, "period", **options),
        "sectors": evaluation.breakdown(
            panel, MAIN, "sector", controls=FACTORS, min_calls=SECTOR_MIN_CALLS
        ),
    }


def portfolio_tables(market: backtest.Market, workers: int) -> dict[str, pd.DataFrame]:
    tasks = [(strategy, cost) for cost in COSTS for strategy in STRATEGIES]
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            started = {task: pool.submit(backtest.run, market, *task) for task in tasks}
            results = {task: job.result() for task, job in started.items()}
    else:
        results = {task: backtest.run(market, *task) for task in tasks}
    figures, gains = {}, {}
    for (strategy, cost), result in results.items():
        label = f"{strategy.replace('_', ' ')}, costs {cost:.2%}"
        planned = result["planned"].mean()
        figures[label] = backtest.describe(result, market.index) | {"planned_tracking": planned}
        if strategy == "signal":
            gains[f"costs {cost:.2%}"] = backtest.difference(result, results["no_signal", cost])
    return {
        "portfolios": pd.DataFrame.from_dict(figures, orient="index"),
        "gains": pd.DataFrame.from_dict(gains, orient="index"),
    }


def verdict(row: pd.Series) -> str:
    """State the conclusion with the rule fixed beforehand: p under 5%."""
    if not row["p"] < 0.05:
        return "No signal found. This rules out neither a weak signal nor another measure."
    way = "higher" if row["ic_after"] > 0 else "lower"
    return f"Signal found: a more positive tone is followed by {way} returns."


def _table(data: pd.DataFrame, digits: int = 3) -> str:
    def show(column: pd.Series) -> pd.Series:
        whole = (column.dropna() % 1 == 0).all()
        shown = column.map(lambda v: f"{v:,.{0 if whole else digits}f}").astype(object)
        return shown.where(column.notna(), "")

    cells = data.apply(show)
    lines = [["", *cells.columns], ["---"] * (cells.shape[1] + 1)]
    lines += [[str(name), *row] for name, row in zip(cells.index, cells.to_numpy(), strict=True)]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def write_report(found: dict[str, pd.DataFrame], title: str) -> str:
    main = found["variants"].loc[MAIN]
    result = (
        f"Correlation once the known factors are removed: {main['ic_after']:.3f} (95% interval "
        f"{main['low']:.3f} to {main['high']:.3f}, p = {main['p']:.3f}, "
        f"{main['quarters']:.0f} quarters)."
    )
    parts = [
        f"# {title}",
        "Definitions and rules, fixed before any result: docs/signal.md and docs/portfolio.md.",
        "## Data used",
        _table(found["coverage"], 0),
        "## Main hypothesis",
        f"**{verdict(main)}** {result}",
        "Average return by fifth of tone, from the most negative (q1) to the most positive (q5):",
        _table(found["fifths"], 4),
        "## All variants",
        "The first is judged alone. The 11 others are judged on `p_corrected`.",
        _table(found["variants"]),
        "## Stability of the main variant",
        _table(found["sub-periods"]),
        _table(found["sectors"]),
        "## Portfolio",
        _table(found["portfolios"], 4),
        "Yearly gain of the portfolio with signal over the one without, net of costs:",
        _table(found["gains"], 4),
    ]
    return "\n\n".join(parts) + "\n"


def run(title: str, workers: int = 1) -> tuple[dict[str, pd.DataFrame], str]:
    """Run every step from the raw files of the current folder."""
    missing, _ = prices.remaining()
    if missing:
        raise SystemExit(
            f"{len(missing)} price files are still missing: results would be biased. "
            "Run first: uv run python -m earnings_signal.prices"
        )
    doubtful = names.to_check()
    if len(doubtful):
        raise SystemExit(f"Prices that may belong to another company:\n{doubtful.to_string()}")
    events.build().to_parquet(events.OUTPUT)
    calls = load_calls()
    market, to_check = load_market(calls)
    if to_check:
        raise SystemExit(
            f"Very little trading for index members: {', '.join(to_check)}. Check that the prices "
            "belong to the right company, then update WRONG_COMPANY (prices.py) or CHECKED."
        )
    found = {"coverage": coverage(calls, market)}
    found |= signal_tables(calls[calls["period"] == "development"])
    found |= portfolio_tables(market, workers)
    report = write_report(found, title)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(report, encoding="utf-8", newline="\n")
    return found, report


def main() -> None:
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    _, report = run("Results on the development period, 2011-2019", min(6, os.cpu_count() or 1))
    print(report)


if __name__ == "__main__":
    main()
