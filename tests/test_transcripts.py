from earnings_signal.transcripts import ANALYST, MANAGEMENT, OPERATOR, PREPARED, QA, parse

CALL = """Acme Corp. (ACM):
Executives: Jane Doe - CEO
Analysts: Sam Poe - Big Bank
Operator: Welcome. There will be a question-and-answer session. Over to Jane Doe.
Jane Doe: Good morning. We had a strong quarter.
 While it hurt results, it was the right path. Consider the alternative: we would have lost share.
 Outlook is good.
Operator: Our first question comes from Sam Poe with Big Bank.
Sam Poe - Big Bank: How are margins?
Jane Doe: Improving.
Bob Roe: I would add that costs are down.
Operator: That was the last question. Back to Jane Doe.
Jane Doe: Thank you."""


def test_sections_and_roles():
    got = [(t.speaker, t.section, t.role) for t in parse(CALL)]
    assert got == [
        ("Operator", PREPARED, OPERATOR),
        ("Jane Doe", PREPARED, MANAGEMENT),
        ("Operator", QA, OPERATOR),
        ("Sam Poe - Big Bank", QA, ANALYST),
        ("Jane Doe", QA, MANAGEMENT),
        ("Bob Roe", QA, MANAGEMENT),
        ("Operator", QA, OPERATOR),
        ("Jane Doe", QA, MANAGEMENT),
    ]


def test_a_sentence_with_a_colon_does_not_lose_text():
    speech = parse(CALL)[1].text
    assert "Consider the alternative: we would have lost share. Outlook is good." in speech


def test_call_without_questions_stays_prepared():
    turns = parse("Operator: Welcome.\nJane Doe: Results are fine.")
    assert {t.section for t in turns} == {PREPARED}


def test_empty_transcript():
    assert parse("") == []
