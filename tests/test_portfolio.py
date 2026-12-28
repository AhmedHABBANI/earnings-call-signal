import numpy as np
import pandas as pd
import pytest

from earnings_signal import backtest, portfolio
from earnings_signal.portfolio_simulation import simulate


@pytest.fixture(scope="module")
def market():
    return simulate(0, signal=0.1, companies=150, quarters=5)


def test_weights_respect_every_limit():
    rng = np.random.default_rng(0)
    risk = portfolio.fit_risk(rng.normal(0, 0.015, (252, 100)))
    allowed = np.arange(100) >= 10
    expected = rng.normal(0, 0.05, 100)
    weights = portfolio.Optimizer(100, 0.001).solve(expected, risk, np.zeros(100), allowed)
    assert weights.sum() == pytest.approx(1)
    assert weights.min() >= 0 and weights.max() <= portfolio.MAX_WEIGHT + 1e-4
    assert weights[:10].sum() == 0
    assert risk.tracking_error(weights) <= portfolio.MAX_TRACKING_ERROR + 1e-4


def test_one_very_attractive_stock_stops_at_the_cap():
    risk = portfolio.fit_risk(np.random.default_rng(0).normal(0, 0.004, (252, 100)))
    expected = np.where(np.arange(100) == 0, 1.0, 0.0)
    weights = portfolio.Optimizer(100, 0.0).solve(expected, risk, np.zeros(100), np.ones(100, bool))
    assert weights[0] == pytest.approx(0.10, abs=1e-3)


def test_impossible_limits_fail_loudly():
    risk = portfolio.fit_risk(np.random.default_rng(0).normal(0, 0.05, (252, 30)))
    with pytest.raises(RuntimeError):
        portfolio.Optimizer(30, 0.001).solve(np.zeros(30), risk, np.zeros(30), np.ones(30, bool))


def test_planned_risk_of_an_optimized_portfolio_is_close_to_its_true_risk():
    # An optimizer looks for the blind spots of the risk model. Without the shared gap in the
    # model, the true risk was well above the planned one.
    ratios = []
    for seed in range(4):
        rng = np.random.default_rng(seed)
        volatility = rng.uniform(0.010, 0.020, 300)
        gaps = rng.normal(0, 0.0008, (252, 1)) + rng.normal(0, volatility, (252, 300))
        risk = portfolio.fit_risk(gaps)
        weights = portfolio.Optimizer(300, 0.0).solve(
            np.zeros(300), risk, np.zeros(300), np.ones(300, bool)
        )
        true = np.sqrt(252 * (0.0008**2 + ((weights * volatility) ** 2).sum()))
        ratios.append(true / risk.tracking_error(weights))
    assert np.mean(ratios) == pytest.approx(1, abs=0.1)


def test_stocks_outside_the_index_do_not_change_the_risk_of_the_others():
    gaps = np.random.default_rng(3).normal(0, 0.015, (252, 100))
    wider = np.column_stack([np.full((252, 50), np.nan), gaps])
    alone, among = portfolio.fit_risk(gaps), portfolio.fit_risk(wider)
    assert among.volatility[50:] == pytest.approx(alone.volatility)
    assert (among.volatility[:50] == 0).all()


def test_equal_scores_give_no_expected_return():
    assert (portfolio.expected_returns(np.ones(100), np.full(100, 0.3)) == 0).all()


def test_expected_returns_ignore_known_factors_and_missing_scores():
    rng = np.random.default_rng(2)
    sector = np.eye(4)[np.arange(200) % 4]
    score = rng.normal(size=200) + 3 * sector[:, 0]
    score[:5] = np.nan
    expected = portfolio.expected_returns(score, np.full(200, 0.3), sector)
    assert (expected[:5] == 0).all()
    assert expected[5:] @ sector[5:] == pytest.approx(0)
    assert np.corrcoef(expected[5:], score[5:])[0, 1] > 0.5


def test_nothing_after_a_date_changes_the_portfolio_before_it(market):
    day = market.returns.index[400]
    future = market.returns.index > day
    # Another future: the same days in reverse order.
    order = np.r_[np.flatnonzero(~future), np.flatnonzero(future)[::-1]]
    changed = backtest.Market(
        returns=market.returns.iloc[order].set_axis(market.returns.index),
        index=market.index.iloc[order].set_axis(market.index.index),
        members=market.members,
        calls=market.calls.assign(
            score=market.calls["score"].where(market.calls["known"] <= day, 99.0)
        ),
        sector="sector",
    )
    before = backtest.run(market, "signal", 0.001).loc[:day]
    after = backtest.run(changed, "signal", 0.001).loc[:day]
    assert before["traded"].gt(0).sum() >= 5
    pd.testing.assert_frame_equal(before, after)


def test_scores_only_matter_with_signal(market):
    shuffled = backtest.Market(
        market.returns,
        market.index,
        market.members,
        market.calls.assign(score=-market.calls["score"]),
        sector="sector",
    )
    usual, other = (backtest.run(m, "no_signal", 0.001) for m in (market, shuffled))
    pd.testing.assert_frame_equal(usual, other)
    better, worse = (backtest.run(m, "signal", 0.001) for m in (market, shuffled))
    assert better["net"].sum() > usual["net"].sum() > worse["net"].sum()


def tiny_market(days=300):
    """Two stocks: one rises by 1% a day, the other is delisted during the holding period."""
    sessions = pd.bdate_range("2015-01-01", periods=days)
    returns = pd.DataFrame({"A": 0.01, "B": 0.0}, index=sessions)
    return backtest.Market(
        returns=returns,
        index=pd.Series(0.0, index=sessions),
        members=pd.DataFrame(True, index=sessions, columns=["A", "B"]),
        calls=pd.DataFrame(),
    )


def test_trades_are_made_the_day_after_the_decision_and_costs_are_paid():
    market = tiny_market()
    decision = backtest.decision_days(market.returns.index)[0]
    result = backtest.run(market, "equal", 0.001)
    sessions = market.returns.index
    assert result.index[0] == sessions[decision + 1]
    assert result["net"].iloc[0] == pytest.approx(-0.001)  # everything is bought at the close
    assert result["net"].iloc[1] == pytest.approx(0.005)  # first day with half in each stock
    assert result["net"].iloc[2] == pytest.approx((0.505 * 0.01) / 1.005)  # weights drift


def test_delisted_stock_becomes_cash_without_trading_cost():
    market = tiny_market()
    decision = backtest.decision_days(market.returns.index)[0]
    market.returns.iloc[decision + 5 :, 1] = np.nan
    result = backtest.run(market, "equal", 0.001)
    second = np.flatnonzero(result["traded"])[1]
    held_a = 0.5 * 1.01**second / (0.5 * 1.01**second + 0.5)
    assert result["net"].notna().all()
    assert result["traded"].iloc[second] == pytest.approx(1 - held_a)  # only A is bought


def test_description_of_a_known_path():
    days = pd.bdate_range("2015-01-01", periods=252)
    net = pd.Series(0.0, index=days)
    net.iloc[10], net.iloc[20] = -0.5, 0.5
    table = pd.DataFrame({"net": net, "cost": 0.0, "traded": 0.0})
    figures = backtest.describe(table, pd.Series(0.0, index=days))
    assert figures["worst_fall"] == pytest.approx(-0.5)
    assert figures["return"] == pytest.approx(-0.25)
