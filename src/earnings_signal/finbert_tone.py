"""Turn the FinBERT sums computed on Colab into tone scores, and compare with the dictionary.

Reads data/interim/finbert.parquet and writes data/interim/finbert_tone.parquet, with the
same column names as tone.parquet. Uses no return.

Usage: uv run python -m earnings_signal.finbert_tone
"""

from pathlib import Path

import pandas as pd

from earnings_signal.tone import add_change

SOURCE = Path("data/interim/finbert.parquet")
OUTPUT = Path("data/interim/finbert_tone.parquet")
NAMES = ("management", "prepared", "answers")
MIN_SENTENCES = 10  # about 200 words, the minimum of the dictionary tone


def add_tone(sums: pd.DataFrame) -> pd.DataFrame:
    """Average over sentences of (positive - negative) probability, for each section."""
    calls = sums.assign(date=pd.to_datetime(sums["date"]))
    for part in ("sentences", "p_positive", "p_negative"):
        calls[f"management_{part}"] = calls[f"prepared_{part}"] + calls[f"answers_{part}"]
    for name in NAMES:
        sentences = calls[f"{name}_sentences"]
        balance = calls[f"{name}_p_positive"] - calls[f"{name}_p_negative"]
        calls[f"{name}_tone"] = (balance / sentences).where(sentences >= MIN_SENTENCES)
    return calls


def main() -> None:
    calls = add_change(add_tone(pd.read_parquet(SOURCE)), NAMES)
    calls.to_parquet(OUTPUT)

    scores = [f"{name}_{kind}" for kind in ("tone", "change") for name in NAMES]
    dictionary = pd.read_parquet("data/interim/tone.parquet", columns=["symbol", "date", *scores])
    both = calls.merge(dictionary, on=["symbol", "date"], suffixes=("", "_dictionary"))
    quarter = both["date"].dt.to_period("Q")
    print(f"{len(calls)} calls, {len(both)} also scored with the dictionary")
    print("Scored calls and average rank correlation with the dictionary, within quarters:")
    for name in scores:
        pairs = both[[name, f"{name}_dictionary"]]
        ranks = pairs.dropna().groupby(quarter).rank()
        link = ranks.groupby(quarter).corr().iloc[0::2, 1].mean()
        print(f"  {name:18} {calls[name].notna().sum():6} {link:.2f}")
    print("Average by quarter:")
    print(both.groupby(quarter)[[f"{name}_tone" for name in NAMES]].mean().round(3).to_string())


if __name__ == "__main__":
    main()
