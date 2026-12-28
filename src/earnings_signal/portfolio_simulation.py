"""Check the portfolio on invented data, where the value of the signal is known.

No real return is used.

Usage: uv run python -m earnings_signal.portfolio_simulation
"""

import os
from concurrent.futures import ProcessPoolExecutor
from itertools import product

import numpy as np
import pandas as pd

from earnings_signal import backtest
from earnings_signal.events import HORIZON
from earnings_signal.portfolio import YEAR
from earnings_signal.simulation import PERSISTENCE, SECTORS, SESSIONS_PER_QUARTER

RUNS = 24


def simulate(seed: int, signal: float = 0.0, companies: int = 450, quarters: int = 35):
    """Invent daily prices, an index weighted by size, and calls with a persistent tone.

    signal: correlation between tone and the return over the 60 sessions after J+1.
    """
    rng = np.random.default_rng(seed)
    days = YEAR + quarters * SESSIONS_PER_QUARTER
    sector = np.arange(companies) % SECTORS
    volatility = rng.uniform(0.010, 0.020, companies)
    market = 0.0004 + 0.010 * rng.normal(size=days)
    sectors = 0.006 * rng.normal(size=(days, SECTORS))
    own = volatility * rng.standard_t(4, (days, companies)) / np.sqrt(2)
    returns = rng.normal(1, 0.3, companies) * market[:, None] + sectors[:, sector] + own

    habit, news = rng.normal(size=companies), rng.normal(size=(quarters, companies))
    tone = np.sqrt(PERSISTENCE) * habit + np.sqrt(1 - PERSISTENCE) * news
    start = YEAR + np.arange(quarters)[:, None] * SESSIONS_PER_QUARTER
    known = start + rng.integers(1, 40, (quarters, companies))
    for quarter, stock in product(range(quarters), range(companies)):
        first = known[quarter, stock] + 1
        size = volatility[stock] * np.sqrt(HORIZON) / HORIZON
        returns[first : first + HORIZON, stock] += signal * size * tone[quarter, stock]

    sessions = pd.bdate_range("2010-01-04", periods=days)
    tickers = [f"S{i:03}" for i in range(companies)]
    index_weights = rng.lognormal(0, 1, companies)
    index_weights /= index_weights.sum()
    keep = known.ravel() < days
    calls = pd.DataFrame(
        {
            "ticker": np.tile(tickers, quarters)[keep],
            "known": sessions[known.ravel()[keep]],
            "score": tone.ravel()[keep],
            "sector": np.tile(sector, quarters)[keep],
        }
    )
    return backtest.Market(
        returns=pd.DataFrame(returns, index=sessions, columns=tickers),
        index=pd.Series(returns @ index_weights, index=sessions),
        members=pd.DataFrame(True, index=sessions, columns=tickers),
        calls=calls,
        sector="sector",
    )


def one_run(task: tuple[float, float, int]) -> list[dict]:
    signal, cost, seed = task
    market = simulate(seed, signal)
    results = {name: backtest.run(market, name, cost) for name in ("equal", "no_signal", "signal")}
    label = {"signal": signal, "cost": cost}
    rows = [
        label | {"portfolio": name} | backtest.describe(result, market.index)
        for name, result in results.items()
    ]
    rows[-1] |= {
        f"gain_{key}": value
        for key, value in backtest.difference(results["signal"], results["no_signal"]).items()
    }
    return rows


def main() -> None:
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    worlds = [(0.0, 0.001), (0.02, 0.001), (0.05, 0.001), (0.05, 0.002)]
    tasks = [(*world, seed) for world, seed in product(worlds, range(RUNS))]
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        rows = pd.DataFrame([row for rows in pool.map(one_run, tasks) for row in rows])
    rows["gain_found"] = (rows["gain_p"] < 0.05).where(rows["gain_p"].notna())
    keys = ["signal", "cost", "portfolio"]
    shown = ["excess", "tracking_error", "information_ratio", "worst_fall", "turnover", "costs"]
    shown += ["gain_mean", "gain_found"]
    print(f"{RUNS} invented histories per line")
    print(rows.groupby(keys)[shown].mean().astype(float).round(4).to_string())


if __name__ == "__main__":
    main()
