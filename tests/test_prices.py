from datetime import date

import pytest

from earnings_signal import prices

START, END = date(2011, 1, 1), date(2024, 12, 31)


def listing(ticker, start, end, kind="Stock"):
    return {
        "ticker": ticker,
        "assetType": kind,
        "priceCurrency": "USD",
        "startDate": start,
        "endDate": end,
    }


def test_snapshots_keep_members_already_in_the_index_at_start():
    rows = [
        {"date": "2005-01-01", "tickers": "OLD"},
        {"date": "2010-06-01", "tickers": "AAA,BRK.B"},
        {"date": "2015-01-01", "tickers": "AAA,NEW"},
        {"date": "2025-02-01", "tickers": "LATE"},
    ]
    assert prices.members_from_snapshots(rows, START, END) == {"AAA", "BRK-B", "NEW"}


def test_intervals_exclude_members_gone_before_start_or_added_after_end():
    rows = [
        {"symbol": "GONE", "opt_in": "2000-01-01", "opt_out": "2010-12-31"},
        {"symbol": "LEFT", "opt_in": "2000-01-01", "opt_out": "2012-01-01"},
        {"symbol": "STAYS", "opt_in": "2000-01-01", "opt_out": ""},
        {"symbol": "LATE", "opt_in": "2025-01-01", "opt_out": ""},
    ]
    assert prices.members_from_intervals(rows, START, END) == {"LEFT", "STAYS"}


def test_recycled_ticker_is_unavailable_and_delisted_come_first():
    ranges = prices.served_ranges(
        [
            listing("SNDK", "1995-11-08", "2016-05-20"),
            listing("SNDK", "2025-02-24", "2026-12-25"),
            listing("AAPL", "1980-12-12", "2026-12-25"),
            listing("AET", "1977-01-03", "2018-11-28"),
            listing("GENZ", "2011-01-01", "2026-12-25", kind="ETF"),
        ]
    )
    todo, missing = prices.plan({"SNDK", "AAPL", "AET", "GENZ"}, ranges, START, END)
    assert todo == ["AET", "AAPL"]
    assert missing == ["GENZ", "SNDK"]


def test_api_key_needs_its_name_and_the_error_does_not_leak_it(tmp_path, monkeypatch):
    monkeypatch.delenv("TIINGO_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("TIINGO_API_KEY='abc'\n")
    assert prices.read_api_key(env) == "abc"
    env.write_text("secret-value")
    with pytest.raises(SystemExit) as error:
        prices.read_api_key(env)
    assert "secret-value" not in str(error.value)
