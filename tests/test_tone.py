import pandas as pd
import pytest

from earnings_signal import tone

POSITIVE, NEGATIVE = frozenset({"GOOD", "STRONG"}), frozenset({"LOSS", "DECLINE"})


def count(text):
    return tone.count_words(text, POSITIVE, NEGATIVE)[1:]


def test_counts_positive_and_negative_words():
    assert count("Strong growth, despite a loss and a decline.") == (1, 2)


def test_negated_positive_words_are_ignored_but_negative_words_still_count():
    assert count("This was not a strong quarter") == (0, 0)
    assert count("It wasn\u2019t good") == (0, 0)
    assert count("There was no loss") == (0, 1)


def test_courtesy_phrases_are_ignored():
    assert count("Good morning. That is a good question. Results are good.") == (1, 0)


def test_dictionary_keeps_only_words_known_before_the_study(tmp_path):
    path = tmp_path / "lm.csv"
    path.write_text(
        "Word,Positive,Negative\nGOOD,2009,0\nBEST,2012,0\nGREAT,-2020,0\n"
        "LOSS,0,2009\nCYBERATTACK,0,2014\nQUESTION,0,2009\nTABLE,0,0\n"
    )
    assert tone.read_dictionary(path) == ({"GOOD", "GREAT"}, {"LOSS"})


def test_only_management_words_are_scored_and_short_sections_have_no_tone():
    content = (
        "Operator: Welcome.\nJane Doe: " + "Strong results. " * 150 + "One loss.\n"
        "Operator: First question from Sam Poe.\nSam Poe: Why the decline?\nJane Doe: Good demand."
    )
    row = {"symbol": "ACM", "year": 2015, "quarter": 1, "date": "2015-04-20", "content": content}
    scores = tone.add_tone(pd.DataFrame([tone.score_call(row, POSITIVE, NEGATIVE)])).iloc[0]
    assert scores["prepared_tone"] == pytest.approx(149 / 151)
    assert scores["management_negative"] == 1
    assert pd.isna(scores["answers_tone"])


def test_change_needs_a_call_about_one_quarter_earlier():
    calls = pd.DataFrame(
        {
            "symbol": ["A", "A", "A", "B"],
            "date": pd.to_datetime(["2015-04-20", "2015-01-20", "2017-01-20", "2015-07-20"]),
            **{f"{name}_tone": [0.5, 0.2, 0.9, 0.1] for name in tone.TONES},
        }
    )
    change = tone.add_change(calls)["management_change"]
    assert change.iloc[1] == pytest.approx(0.3)
    assert change.iloc[[0, 2, 3]].isna().all()
