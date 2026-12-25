"""Measure the quality of the transcripts, before any tone is computed.

Writes one row per call to data/interim/calls.parquet (no text) and prints a summary.

Usage: uv run python -m earnings_signal.quality
"""

import hashlib
import re
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from earnings_signal.transcripts import (
    ANALYST,
    MANAGEMENT,
    PREPARED,
    QA,
    listed_participants,
    parse,
)

SOURCE = Path("data/raw/transcripts.parquet")
OUTPUT = Path("data/interim/calls.parquet")
COLUMNS = ["symbol", "year", "quarter", "date", "content", "structured_content"]
WORKERS = 6


def _words(text: str) -> int:
    return len(text.split())


def describe(row: dict) -> dict:
    content = row["content"] or ""
    turns = parse(content)
    counts = {(s, r): 0 for s in (PREPARED, QA) for r in (MANAGEMENT, ANALYST)}
    for t in turns:
        if (t.section, t.role) in counts:
            counts[t.section, t.role] += _words(t.text)

    # Words of Q&A speakers whose role is also printed in the transcript header.
    checked = agreed = 0
    listed = listed_participants(content)
    if len(listed) == 2:
        for t in turns:
            name = re.sub(r"\s+[-\u2013\u2014\ufffd]+\s+.*$", "", t.speaker).lower()
            truth = [role for role, names in listed.items() if name and name in names]
            if t.section == QA and t.role in (MANAGEMENT, ANALYST) and len(truth) == 1:
                checked += _words(t.text)
                agreed += _words(t.text) * (truth[0] == t.role)

    provided = sum(len(s["text"] or "") for s in row["structured_content"] or [])
    return {
        "symbol": row["symbol"],
        "year": row["year"],
        "quarter": row["quarter"],
        "date": row["date"],
        "words": _words(content),
        "turns": len(turns),
        "parsed_share": sum(len(t.text) for t in turns) / len(content) if content else None,
        "provided_share": provided / len(content) if content else None,
        "has_qa": any(t.section == QA for t in turns),
        "prepared_words": counts[PREPARED, MANAGEMENT],
        "qa_management_words": counts[QA, MANAGEMENT],
        "qa_analyst_words": counts[QA, ANALYST],
        "role_checked_words": checked,
        "role_agreed_words": agreed,
        "text_hash": hashlib.md5(content.encode()).hexdigest() if content else None,
    }


def _describe_batch(batch: pa.RecordBatch) -> list[dict]:
    return [describe(row) for row in batch.to_pylist()]


def build() -> pd.DataFrame:
    batches = pq.ParquetFile(SOURCE).iter_batches(batch_size=200, columns=COLUMNS)
    rows, pending = [], deque()
    with ProcessPoolExecutor(WORKERS) as pool:
        for batch in batches:
            pending.append(pool.submit(_describe_batch, batch))
            # Keep few batches in flight: the texts do not all fit in memory.
            if len(pending) > 2 * WORKERS:
                rows.extend(pending.popleft().result())
        while pending:
            rows.extend(pending.popleft().result())
    calls = pd.DataFrame(rows)
    calls["date"] = pd.to_datetime(calls["date"])
    return calls


def summarize(calls: pd.DataFrame) -> pd.DataFrame:
    calls = calls.assign(
        call_year=calls["date"].dt.year,
        short=calls["words"] < 1000,
        truncated_split=calls["provided_share"] < 0.8,
        both_sections=(calls["prepared_words"] >= 200) & (calls["qa_management_words"] >= 200),
    )
    return calls.groupby("call_year").agg(
        calls=("symbol", "size"),
        median_words=("words", "median"),
        short=("short", "mean"),
        truncated_split=("truncated_split", "mean"),
        has_qa=("has_qa", "mean"),
        both_sections=("both_sections", "mean"),
    )


def main() -> None:
    calls = build()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    calls.to_parquet(OUTPUT)
    print(summarize(calls).round(3).to_string())
    study = calls[calls["date"].dt.year.between(2011, 2024)]
    print(f"\n2011-2024: {len(study)} calls, {study['symbol'].nunique()} tickers")
    print(f"empty: {(study['words'] == 0).sum()}")
    print(f"same text used twice: {study['text_hash'].dropna().duplicated().sum()}")
    print(f"characters kept, provided split: {study['provided_share'].median():.3f} (median)")
    print(f"characters kept, our split: {study['parsed_share'].median():.3f} (median)")
    checked = study["role_checked_words"].sum()
    calls_checked = (study["role_checked_words"] > 0).sum()
    print(
        f"role agreement: {study['role_agreed_words'].sum() / checked:.3f} ({calls_checked} calls)"
    )


if __name__ == "__main__":
    main()
