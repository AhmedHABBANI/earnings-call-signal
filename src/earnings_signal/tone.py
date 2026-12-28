"""Score the tone of each call with the Loughran-McDonald dictionary.

Tone = (positive - negative) / (positive + negative), from -1 to 1. It is computed on
management's words only, separately for the prepared remarks and the answers.

Writes data/interim/tone.parquet, one row per call, without any text.

Usage: uv run python -m earnings_signal.tone
"""

import csv
import re
from collections.abc import Iterable
from functools import partial
from pathlib import Path

import pandas as pd

from earnings_signal.transcripts import ANALYST, MANAGEMENT, PREPARED, QA, map_calls, parse

DICTIONARY = Path("data/raw/Loughran-McDonald_MasterDictionary_1993-2025.csv")
OUTPUT = Path("data/interim/tone.parquet")

# The study starts in 2011: only words published before that date are used. Words
# removed in 2020 were still in the lists at that time.
KNOWN_BEFORE_STUDY = {"2009", "-2020"}

# Fixed by reading texts from the development period, before looking at any return.
CALL_VOCABULARY = {"QUESTION", "QUESTIONS"}
_COURTESY = re.compile(
    r"\b(?:GOOD|GREAT|EXCELLENT)\s+(?:MORNING|AFTERNOON|EVENING|DAY|QUESTIONS?)\b"
)
_WORD = re.compile(r"[A-Z]+(?:'[A-Z]+)?")
_NEGATIONS = {"NO", "NOT", "NONE", "NEITHER", "NEVER", "NOBODY", "CANNOT"}

MIN_WORDS = 200
SECTIONS = {
    "prepared": (PREPARED, MANAGEMENT),
    "answers": (QA, MANAGEMENT),
    "analysts": (QA, ANALYST),
}
TONES = ("management", *SECTIONS)
QUARTER_DAYS = (45, 150)


def read_dictionary(path: Path = DICTIONARY) -> tuple[frozenset[str], frozenset[str]]:
    """Return the (positive, negative) words known before the study."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    positive, negative = (
        frozenset(r["Word"] for r in rows if r[column] in KNOWN_BEFORE_STUDY) - CALL_VOCABULARY
        for column in ("Positive", "Negative")
    )
    return positive, negative


def count_words(
    text: str, positive: frozenset[str], negative: frozenset[str]
) -> tuple[int, int, int]:
    """Count (words, positive, negative). A negated positive word is ignored."""
    text = _COURTESY.sub(" ", text.upper().replace("\u2019", "'"))
    words = _WORD.findall(text)
    n_negative = sum(map(negative.__contains__, words))
    n_positive = 0
    for i in [i for i, word in enumerate(words) if word in positive]:
        before = words[max(0, i - 3) : i]
        n_positive += not any(w in _NEGATIONS or w.endswith("N'T") for w in before)
    return len(words), n_positive, n_negative


def score_call(row: dict, positive: frozenset[str], negative: frozenset[str]) -> dict:
    totals = {name: [0, 0, 0] for name in SECTIONS}
    names = {key: name for name, key in SECTIONS.items()}
    for turn in parse(row["content"] or ""):
        name = names.get((turn.section, turn.role))
        if name:
            for i, n in enumerate(count_words(turn.text, positive, negative)):
                totals[name][i] += n
    scores = {key: row[key] for key in ("symbol", "year", "quarter", "date")}
    for name, (words, pos, neg) in totals.items():
        scores |= {f"{name}_words": words, f"{name}_positive": pos, f"{name}_negative": neg}
    return scores


def add_tone(calls: pd.DataFrame) -> pd.DataFrame:
    """Add the tone of each section. Too short a section gets no score."""
    calls = calls.copy()
    for part in ("words", "positive", "negative"):
        calls[f"management_{part}"] = calls[f"prepared_{part}"] + calls[f"answers_{part}"]
    for name in TONES:
        pos, neg = calls[f"{name}_positive"], calls[f"{name}_negative"]
        tone = (pos - neg) / (pos + neg)
        calls[f"{name}_tone"] = tone.where(calls[f"{name}_words"] >= MIN_WORDS)
    return calls


def add_change(calls: pd.DataFrame, names: Iterable[str] = TONES) -> pd.DataFrame:
    """Add the change in tone since the company's previous quarterly call.

    No change is computed when the previous call is not about one quarter earlier, which
    also avoids comparing two companies that used the same ticker years apart.
    """
    calls = calls.sort_values(["symbol", "date"]).reset_index(drop=True)
    by_company = calls.groupby("symbol")
    is_next_quarter = by_company["date"].diff().dt.days.between(*QUARTER_DAYS)
    for name in names:
        change = by_company[f"{name}_tone"].diff()
        calls[f"{name}_change"] = change.where(is_next_quarter)
    return calls


def main() -> None:
    positive, negative = read_dictionary()
    print(f"{len(positive)} positive words, {len(negative)} negative words")
    score = partial(score_call, positive=positive, negative=negative)
    calls = pd.DataFrame(map_calls(score, ["symbol", "year", "quarter", "date", "content"]))
    calls["date"] = pd.to_datetime(calls["date"])
    calls = add_change(add_tone(calls))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    calls.to_parquet(OUTPUT)
    tones = [c for c in calls if c.endswith(("_tone", "_change"))]
    print(calls[tones].describe().round(3).to_string())


if __name__ == "__main__":
    main()
