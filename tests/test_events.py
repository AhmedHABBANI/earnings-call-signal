import numpy as np
import pandas as pd
import pytest

from earnings_signal import events

SESSIONS = pd.bdate_range("2015-01-01", periods=120)


def quotes(close, sessions=SESSIONS):
    return pd.DataFrame({"adjClose": close, "adjVolume": 100.0}, index=sessions)


def one(day, stock):
    placed = events.place_in_calendar(pd.Series([pd.Timestamp(day)]), SESSIONS)
    return placed.join(events.align(placed["j"], stock, quotes(np.full(120, 50.0)))).iloc[0]


def test_reaction_stops_at_j1_and_forward_return_starts_after_it():
    close = np.full(120, 100.0)
    j = 30
    close[j + 1 :] = 110.0  # the market reacts on J+1
    close[j + 2 :] = 121.0  # first day of the return to predict
    close[j + 1 + events.HORIZON + 1 :] = 500.0  # after the window: must not matter
    row = one(SESSIONS[j] + pd.Timedelta(hours=17), quotes(close))
    assert row["reaction"] == pytest.approx(0.10)
    assert row["forward"] == pytest.approx(0.10)


def test_weekend_call_moves_to_the_next_session():
    saturday = next(d for d in pd.date_range(SESSIONS[20], periods=7) if d.day_of_week == 5)
    row = one(saturday, quotes(np.full(120, 100.0)))
    assert row["session"] == saturday + pd.Timedelta(days=2)


def test_delisted_stock_stops_on_its_last_day():
    close = np.linspace(100, 110, 50)
    row = one(SESSIONS[30], quotes(close, SESSIONS[:50]))
    assert row["days_held"] == 49 - 31
    assert row["forward"] == pytest.approx(close[49] / close[31] - 1)


def test_call_after_delisting_has_no_price():
    assert one(SESSIONS[40], quotes(np.full(30, 100.0), SESSIONS[:30]))["status"] == "no_price"


def test_final_test_returns_are_hidden_and_overlapping_windows_purged():
    calls = pd.DataFrame(
        {
            "date": pd.to_datetime(["2019-04-20", "2019-11-01", "2020-01-20"]),
            "known": pd.to_datetime(["2019-04-22", "2019-11-04", "2020-01-21"]),
            "window_end": pd.to_datetime(["2019-07-20", "2020-01-30", "2020-04-20"]),
            **{name: 0.1 for name in events.RETURNS},
        }
    )
    calls["period"] = events.assign_period(calls)
    assert list(calls["period"]) == ["development", "purged", "final_test"]
    hidden = events.hide_final_test(calls)
    assert list(hidden["forward"].notna()) == [True, False, False]
    assert list(hidden["reaction"].notna()) == [True, True, False]


def test_repeated_texts_keep_latest_date_or_most_traded_stock():
    calls = pd.DataFrame(
        {
            "ticker": ["GOOG", "GOOGL", "CSGP", "CSGP"],
            "date": pd.to_datetime(["2020-02-03", "2020-02-03", "2024-02-20", "2024-03-04"]),
            "text_hash": ["a", "a", "b", "b"],
            "status": "ok",
            "dollar_volume": [1.0, 2.0, 9.0, 5.0],
        }
    )
    kept = events.drop_repeated_texts(calls)
    assert list(zip(kept["ticker"], kept["date"].dt.month, strict=True)) == [
        ("GOOGL", 2),
        ("CSGP", 3),
    ]


def test_calendar_must_cover_the_whole_window():
    with pytest.raises(ValueError, match="does not cover"):
        events.place_in_calendar(pd.Series([SESSIONS[100]]), SESSIONS)


def test_past_performance_and_beta_ignore_the_call_and_what_follows():
    rng = np.random.default_rng(0)
    market = rng.normal(0, 0.01, 400)
    index = np.exp(np.cumsum(market))
    close = np.exp(np.cumsum(1.5 * market))
    j = 300
    known = events.known_before(j, close, index)
    assert known["beta"] == pytest.approx(1.5)
    assert known["past_return"] == pytest.approx(close[j - 21] / close[j - 252] - 1)
    close[j:] = 1000.0
    index[j:] = 1.0
    assert events.known_before(j, close, index) == known
    assert np.isnan(events.known_before(100, close, index)["past_return"])
