import numpy as np
import pandas as pd
import pytest

from earnings_signal import evaluation, simulation


def average(name, runs=12, **world):
    return np.mean([simulation.one_run(seed, **world)[f"{name}_mean"] for seed in range(runs)])


def small_panel(returns, quarter="2015-02-02", reaction=None):
    n = len(returns)
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {
            "session": pd.Timestamp(quarter),
            "tone": np.arange(n, dtype=float),
            "forward_excess": returns,
            "reaction_excess": rng.normal(size=n) if reaction is None else reaction,
        }
    )


def test_perfect_order_gives_full_correlation_and_known_spread():
    row = evaluation.quarterly(small_panel(np.arange(100) / 100), "tone").iloc[0]
    assert row["ic"] == pytest.approx(1)
    assert row["ic_after"] == pytest.approx(1)
    assert row["spread"] == pytest.approx(0.80)  # mean of 0.80-0.99 minus mean of 0.00-0.19


def test_companies_are_never_compared_across_quarters():
    # Within each quarter the order is reversed; only the level rises between quarters.
    low, high = small_panel(-np.arange(60.0)), small_panel(1000 - np.arange(60.0), "2015-05-04")
    high["tone"] += 1000
    table = evaluation.quarterly(pd.concat([low, high]), "tone")
    assert table["ic"].tolist() == pytest.approx([-1, -1])


def test_row_order_does_not_matter():
    panel = simulation.simulate(4)
    shuffled = evaluation.quarterly(panel.sample(frac=1, random_state=0), "tone")
    pd.testing.assert_frame_equal(shuffled, evaluation.quarterly(panel, "tone"))


def test_hidden_returns_and_small_quarters_are_left_out():
    panel = small_panel(np.arange(60.0))
    panel.loc[:14, "forward_excess"] = np.nan
    assert evaluation.quarterly(panel, "tone").empty


def test_link_fully_explained_by_the_reaction_disappears():
    rng = np.random.default_rng(1)
    reaction = np.arange(400) + rng.normal(0, 60, 400)
    panel = small_panel(reaction + rng.normal(0, 60, 400), reaction=reaction)
    row = evaluation.quarterly(panel, "tone").iloc[0]
    assert row["ic"] > 0.7
    assert abs(row["ic_after"]) < 0.15


def test_holm_correction():
    corrected = evaluation.holm(pd.Series({"a": 0.04, "b": 0.01, "c": 0.03}))
    assert corrected.to_dict() == pytest.approx({"a": 0.06, "b": 0.03, "c": 0.06})


def test_summary_matches_a_plain_t_test_without_overlap(monkeypatch):
    values = pd.Series(np.random.default_rng(2).normal(0.1, 1, 35))
    monkeypatch.setattr(evaluation, "LAGS", 0)
    expected = values.mean() / (values.std() / np.sqrt(35))
    assert evaluation.summarize(values)["t"] == pytest.approx(expected)


def test_simulation_finds_a_planted_signal_with_the_right_sign():
    assert average("ic_after", signal=0.05) == pytest.approx(0.05, abs=0.015)
    assert average("ic_after", signal=-0.05) == pytest.approx(-0.05, abs=0.015)
    assert average("ic_after") == pytest.approx(0, abs=0.015)


def test_simulation_avoids_both_traps():
    assert average("ic", drift=0.2) > 0.02
    assert average("ic_after", drift=0.2) == pytest.approx(0, abs=0.015)
    assert average("ic_after", sector_trap=0.02) > 0.02
    assert average("ic_after", sector_trap=0.02, sector="sector") == pytest.approx(0, abs=0.015)


def test_compare_and_breakdown():
    panel = simulation.simulate(3, signal=0.08)
    panel["noise"] = np.random.default_rng(3).normal(size=len(panel))
    table = evaluation.compare(panel, ["tone", "noise"])
    assert table.loc["tone", "p_corrected"] < 0.01 < table.loc["noise", "p_corrected"]
    panel["years"] = np.where(panel["session"].dt.year < 2017, "2011-2016", "2017-2019")
    assert evaluation.breakdown(panel, "tone", "years")["quarters"].to_list() == [24, 11]
