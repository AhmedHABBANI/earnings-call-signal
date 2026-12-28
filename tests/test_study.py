import contextlib

import numpy as np
import pandas as pd
import pytest

from earnings_signal import events, prices, rehearsal, study


@pytest.fixture(scope="module")
def folders(tmp_path_factory):
    """The same invented world twice, with different prices in the final test period."""
    found = []
    for shock in (0, 0.05):
        folder = tmp_path_factory.mktemp("world")
        rehearsal.write_files(folder, 0, signal=0.3, companies=130, shock=shock)
        found.append(folder)
    return found


@pytest.fixture(scope="module")
def worlds(folders):
    """Calls, daily data and tickers to check, for each of the two worlds."""
    found = []
    for folder in folders:
        with contextlib.chdir(folder):
            events.build().to_parquet(events.OUTPUT)
            calls = study.load_calls()
            found.append((calls, *study.load_market(calls)))
    return found


def test_prices_of_the_final_test_change_nothing(worlds):
    (calls, market, _), (other_calls, other_market, _) = worlds
    development = calls["period"] == "development"
    assert development.sum() > 1000 and (calls["period"] == "final_test").any()
    pd.testing.assert_frame_equal(calls[development], other_calls[development])
    pd.testing.assert_frame_equal(calls[events.RETURNS], other_calls[events.RETURNS])
    pd.testing.assert_frame_equal(market.returns, other_market.returns)
    pd.testing.assert_frame_equal(market.calls, other_market.calls)
    assert market.returns.index.max() < events.FINAL_TEST_START
    assert market.calls["known"].max() < events.FINAL_TEST_START


def test_signal_and_portfolio_measure_the_same_returns(worlds):
    calls, market, _ = worlds[0]
    usable = calls[(calls["period"] == "development") & calls["ticker"].isin(market.returns)]
    for call in usable.sample(20, random_state=0).itertuples():
        first = market.returns.index.get_loc(call.known) + 1
        window = slice(first, first + int(call.days_held))
        stock = (1 + market.returns[call.ticker].iloc[window]).prod()
        index = (1 + market.index.iloc[window]).prod()
        assert stock - index == pytest.approx(call.forward_excess)


def test_known_defects_of_the_files_are_handled(worlds):
    _, market, to_check = worlds[0]
    # One column for the company served under two tickers, with its calls and its sector.
    pair = {rehearsal.RENAMED, rehearsal.NEW_NAME}
    (kept,) = pair & set(market.returns.columns)
    theirs = market.calls[market.calls["ticker"] == kept]
    assert len(theirs) > 20 and theirs["sector"].notna().all()
    # Prices repeated after a delisting are not returns.
    assert market.returns.loc[rehearsal.DELISTED_ON :, rehearsal.DELISTED].iloc[1:].isna().all()
    # The stock outside the index can never be bought.
    assert not market.members[rehearsal.OUTSIDER].any()
    assert rehearsal.OUTSIDER not in set(market.calls["ticker"])
    assert to_check == []


def test_the_whole_study_runs_and_finds_the_hidden_signal(folders, monkeypatch):
    monkeypatch.chdir(folders[0])
    found, report = study.run("INVENTED DATA")
    main = found["variants"].loc[study.MAIN]
    assert main["ic_after"] == pytest.approx(0.3, abs=0.06)
    assert len(found["variants"]) == 12
    assert found["variants"]["p_corrected"].notna().sum() == 11
    assert "Signal found: a more positive tone is followed by higher returns" in report
    assert (folders[0] / study.OUTPUT).read_text(encoding="utf-8") == report


def test_study_refuses_to_start_when_prices_are_missing(folders, monkeypatch):
    monkeypatch.chdir(folders[0])
    monkeypatch.setattr(prices, "remaining", lambda: (["ZZZ"], []))
    with pytest.raises(SystemExit, match="1 price files are still missing"):
        study.run("INVENTED DATA")


def test_member_with_very_little_trading_is_reported(folders, worlds, monkeypatch):
    monkeypatch.chdir(folders[0])
    monkeypatch.setattr(study, "SMALL", 1e12)
    _, to_check = study.load_market(worlds[0][0])
    assert len(to_check) > 50


def test_verdict_follows_the_rule():
    row = pd.Series({"ic_after": -0.04, "p": 0.01})
    assert "lower returns" in study.verdict(row)
    assert "No signal" in study.verdict(pd.Series({"ic_after": 0.02, "p": 0.06}))
    assert "No signal" in study.verdict(pd.Series({"ic_after": 0.02, "p": np.nan}))


def test_prices_of_another_company_are_dropped(tmp_path):
    days = pd.date_range("2011-12-01", periods=30)
    quotes = pd.DataFrame({"adjClose": 10.0, "volume": 100}, index=days)
    for ticker in ("LSI", "GAS", "ABC"):
        quotes.to_csv(tmp_path / f"{ticker}.csv", index_label="date")
    assert prices.load_prices("LSI", tmp_path).empty
    assert prices.load_prices("GAS", tmp_path).index[0] == pd.Timestamp("2011-12-12")
    assert len(prices.load_prices("ABC", tmp_path)) == 30
