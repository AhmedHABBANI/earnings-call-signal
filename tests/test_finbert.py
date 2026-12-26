import pytest

from earnings_signal import finbert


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
