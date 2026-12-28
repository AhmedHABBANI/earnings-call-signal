"""Replay a monthly rebalanced portfolio day by day, net of costs.

At the close of the last session of the month, the portfolio is chosen with what is known
at that time. It is traded at the close of the next session.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from earnings_signal.evaluation import summarize
from earnings_signal.events import HORIZON
from earnings_signal.portfolio import MIN_DAYS, YEAR, Optimizer, expected_returns, fit_risk


@dataclass
class Market:
    """Everything the backtest needs. Rows are sessions, columns are stocks."""

    returns: pd.DataFrame  # daily returns, NaN when the stock does not trade
    index: pd.Series  # daily returns of the index
    members: pd.DataFrame  # True when the stock belongs to the index
    # One row per call: ticker, known (first session at whose close the score can be used,
    # J+1), score, and the factors to remove as numbers.
    calls: pd.DataFrame
    factors: tuple[str, ...] = ()
    sector: str | None = None


def decision_days(sessions: pd.DatetimeIndex) -> np.ndarray:
    """Positions of the last session of each month, once a year of history is available."""
    months = sessions.to_period("M")
    last = np.flatnonzero(months[:-1] != months[1:])
    return last[last >= YEAR]


def expected_at(market: Market, day: int, volatility: np.ndarray) -> np.ndarray:
    """Expected returns from the latest call of each stock, if it is recent enough."""
    sessions, tickers = market.returns.index, market.returns.columns
    usable = market.calls["known"].between(sessions[max(0, day - HORIZON + 1)], sessions[day])
    latest = market.calls[usable].sort_values("known").drop_duplicates("ticker", keep="last")
    latest = latest.dropna(subset=["score", *market.factors]).set_index("ticker").reindex(tickers)
    known = latest[list(market.factors)].rank().to_numpy(dtype=float)
    if market.sector:
        groups = pd.get_dummies(latest[market.sector]).to_numpy(dtype=float)
        known = np.column_stack([known, groups])
    return expected_returns(latest["score"].to_numpy(dtype=float), volatility, known)


def run(market: Market, strategy: str, cost: float) -> pd.DataFrame:
    """Replay "signal", "no_signal" or "equal". Returns one row per day.

    net: return after costs; cost; traded: bought plus sold, as a share of the portfolio;
    planned: tracking error expected by the risk model.
    """
    returns = market.returns.to_numpy()
    index = market.index.to_numpy()
    members = market.members.to_numpy()
    gaps = returns - index[:, None]
    stocks = returns.shape[1]
    optimizer = Optimizer(stocks, cost) if strategy != "equal" else None

    days = decision_days(market.returns.index)
    weights, target, planned = np.zeros(stocks), None, np.nan
    rows = []
    for day in range(days[0], len(returns)):
        moves = np.nan_to_num(returns[day])
        gross = weights @ moves  # a delisted stock is held as cash until the next trade
        weights = weights * (1 + moves) / (1 + gross)
        traded = 0.0
        if target is not None:
            # Money from a delisted stock is already cash: selling it is not a trade.
            quoted = ~np.isnan(returns[day])
            traded = np.abs(target - weights)[quoted].sum()
            weights, target = target, None
        if day > days[0]:
            paid = cost * traded
            rows.append((day, (1 + gross) * (1 - paid) - 1, paid, traded, planned))
        if day in days and day + 1 < len(returns):
            past = gaps[day - YEAR + 1 : day + 1]
            seen = (~np.isnan(past)).sum(axis=0) >= MIN_DAYS
            allowed = members[day] & seen & ~np.isnan(returns[day])
            if strategy == "equal":
                target = allowed / allowed.sum()
                continue
            risk = fit_risk(np.where(allowed, past, np.nan))
            expected = np.zeros(stocks)
            if strategy == "signal":
                expected = expected_at(market, day, risk.volatility)
            target = optimizer.solve(expected, risk, weights, allowed)
            planned = risk.tracking_error(target)
    table = pd.DataFrame(rows, columns=["day", "net", "cost", "traded", "planned"])
    return table.set_index(market.returns.index[table.pop("day")])


def describe(result: pd.DataFrame, index: pd.Series) -> dict:
    """Yearly figures of one portfolio, compared with the index."""
    net, index = result["net"], index.reindex(result.index)
    years = len(net) / YEAR
    wealth = (1 + net).cumprod()
    gap = net - index
    worst = net.nsmallest(max(1, len(net) // 20))
    tracking = gap.std() * np.sqrt(YEAR)
    return {
        "return": wealth.iloc[-1] ** (1 / years) - 1,
        "volatility": net.std() * np.sqrt(YEAR),
        "return_per_risk": net.mean() / net.std() * np.sqrt(YEAR),
        "excess": gap.mean() * YEAR,
        "tracking_error": tracking,
        "information_ratio": gap.mean() * YEAR / tracking if tracking > 0 else np.nan,
        "worst_fall": (wealth / wealth.cummax().clip(lower=1) - 1).min(),
        "worst_days": worst.mean(),
        "turnover": result["traded"].sum() / 2 / years,
        "costs": result["cost"].sum() / years,
    }


def difference(first: pd.DataFrame, second: pd.DataFrame) -> dict:
    """Test the monthly gap between two portfolios. The mean is given per year."""
    gap = first["net"] - second["net"]
    test = summarize(gap.groupby(gap.index.to_period("M")).sum())
    return {key: test[key] * 12 for key in ("mean", "low", "high")} | {
        "t": test["t"],
        "p": test["p"],
    }
