import pandas as pd
import pytest

from earnings_signal import finbert, finbert_tone
from earnings_signal.tone import add_change


def test_sentences_are_split_and_short_ones_dropped():
    text = "Good morning. Revenue grew 3.5 percent this quarter. Margins fell in the U.S. market."
    assert finbert.split_sentences(text) == [
        "Revenue grew 3.5 percent this quarter.",
        "Margins fell in the U.S. market.",
    ]


def test_scores_are_summed_by_call_and_section_without_analysts():
    content = (
        "Operator: Welcome to the call today everyone.\n"
        "Jane Doe: Revenue grew strongly again this quarter. Margins fell a little bit too.\n"
        "Operator: Our first question comes from Sam Poe.\n"
        "Sam Poe: Why did your margins fall so much?\n"
        "Jane Doe: Costs were higher than we expected."
    )
    rows = [
        {"symbol": "ACM", "date": "2015-01-20 10:00:00", "content": content},
        {"symbol": "NIL", "date": "2015-01-21 10:00:00", "content": None},
    ]
    scores = finbert.score_calls(rows, lambda sentences: [[0.6, 0.3, 0.1]] * len(sentences))
    acme, empty = scores.to_dict("records")
    assert acme["prepared_sentences"] == 2
    assert acme["answers_sentences"] == 1
    assert acme["prepared_p_positive"] == pytest.approx(1.2)
    assert acme["answers_p_negative"] == pytest.approx(0.3)
    assert empty["prepared_sentences"] == 0


def test_tone_and_change_from_sums():
    sums = pd.DataFrame(
        {
            "symbol": "A",
            "date": ["2015-01-20 10:00:00", "2015-04-20 10:00:00"],
            "prepared_sentences": [20.0, 20.0],
            "prepared_p_positive": [10.0, 14.0],
            "prepared_p_negative": [4.0, 2.0],
            "answers_sentences": [5.0, 20.0],  # the first one is too short
            "answers_p_positive": [1.0, 4.0],
            "answers_p_negative": [1.0, 8.0],
        }
    )
    calls = add_change(finbert_tone.add_tone(sums), finbert_tone.NAMES)
    assert calls["prepared_tone"].tolist() == pytest.approx([0.3, 0.6])
    assert calls["prepared_change"].iloc[1] == pytest.approx(0.3)
    assert calls["answers_tone"].isna().tolist() == [True, False]
    assert calls["answers_change"].isna().all()
    assert calls["management_tone"].tolist() == pytest.approx([6 / 25, 8 / 40])
