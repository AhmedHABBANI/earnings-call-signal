"""Score management tone with FinBERT, sentence by sentence. Needs a GPU (see notebooks/).

Each batch of calls is saved as soon as it is done, so an interrupted run resumes where it
stopped. Only sums per call are saved, never any text.

Usage: python -m earnings_signal.finbert --source transcripts.parquet --output parts/
"""

import argparse
import re
import time
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from earnings_signal.transcripts import MANAGEMENT, PREPARED, QA, parse

MODEL = "ProsusAI/finbert"
REVISION = "0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031"
LABELS = {0: "positive", 1: "negative", 2: "neutral"}
SECTIONS = {PREPARED: "prepared", QA: "answers"}
# One quarter before the study, to compute the first changes in tone.
FIRST_DAY, LAST_DAY = "2010-10-01", "2024-12-31 23:59:59"
MIN_SENTENCE_WORDS = 5
MAX_TOKENS = 128
CALLS_PER_PART = 200

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'\u201c])")


def split_sentences(text: str) -> list[str]:
    """Cut a speech into sentences. Very short ones ("Good morning.") are dropped."""
    return [s for s in _SENTENCE_END.split(text) if len(s.split()) >= MIN_SENTENCE_WORDS]


def management_sentences(content: str) -> list[tuple[str, str]]:
    """List (section, sentence) for everything management says."""
    return [
        (SECTIONS[turn.section], sentence)
        for turn in parse(content or "")
        if turn.role == MANAGEMENT
        for sentence in split_sentences(turn.text)
    ]


class Classifier:
    def __init__(self, batch_size: int = 256):
        # Imported here: the rest of the project does not need these heavy packages.
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.batch_size = batch_size
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
        model = AutoModelForSequenceClassification.from_pretrained(MODEL, revision=REVISION)
        if model.config.id2label != LABELS:
            raise ValueError(f"Unexpected labels: {model.config.id2label}")
        self.model = (model.half() if self.device == "cuda" else model).to(self.device).eval()

    def __call__(self, sentences: list[str]) -> list[list[float]]:
        """Return the (positive, negative, neutral) probabilities of each sentence."""
        # Sentences of similar length go together, to limit padding.
        order = sorted(range(len(sentences)), key=lambda i: len(sentences[i]))
        scores: list[list[float]] = [[]] * len(sentences)
        with self.torch.inference_mode():
            for start in range(0, len(order), self.batch_size):
                chosen = order[start : start + self.batch_size]
                tokens = self.tokenizer(
                    [sentences[i] for i in chosen],
                    padding=True,
                    truncation=True,
                    max_length=MAX_TOKENS,
                    return_tensors="pt",
                ).to(self.device)
                output = self.model(**tokens).logits.float().softmax(-1).cpu().tolist()
                for i, probabilities in zip(chosen, output, strict=True):
                    scores[i] = probabilities
        return scores


def score_calls(rows: list[dict], classify) -> pd.DataFrame:
    """Sum the probabilities of each call and section."""
    calls = [{key: row[key] for key in ("symbol", "date")} for row in rows]
    for call in calls:
        for section in SECTIONS.values():
            call |= {f"{section}_{name}": 0.0 for name in ("sentences", "p_positive", "p_negative")}
    owners, sentences = [], []
    for call, row in zip(calls, rows, strict=True):
        for section, sentence in management_sentences(row["content"]):
            owners.append((call, section))
            sentences.append(sentence)
    for (call, section), scores in zip(owners, classify(sentences), strict=True):
        call[f"{section}_sentences"] += 1
        call[f"{section}_p_positive"] += scores[0]
        call[f"{section}_p_negative"] += scores[1]
    return pd.DataFrame(calls)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=Path("data/raw/transcripts.parquet"))
    parser.add_argument("--output", type=Path, default=Path("data/interim/finbert_parts"))
    parser.add_argument("--max-parts", type=int, help="stop after this many new parts")
    parser.add_argument("--calls-per-part", type=int, default=CALLS_PER_PART)
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    source = pq.ParquetFile(args.source)
    total = -(-source.metadata.num_rows // args.calls_per_part)
    classify, new = None, 0
    batches = source.iter_batches(args.calls_per_part, columns=["symbol", "date", "content"])
    for number, batch in enumerate(batches):
        path = args.output / f"part-{args.calls_per_part}-{number:04d}.parquet"
        if path.exists():
            continue
        if args.max_parts is not None and new >= args.max_parts:
            break
        rows = [r for r in batch.to_pylist() if FIRST_DAY <= r["date"] <= LAST_DAY]
        classify = classify or Classifier()
        start = time.time()
        scores = score_calls(rows, classify) if rows else pd.DataFrame()
        partial = path.with_suffix(".tmp")
        scores.to_parquet(partial)
        partial.replace(path)
        new += 1
        count = int(scores.filter(like="_sentences").to_numpy().sum()) if rows else 0
        seconds = time.time() - start
        print(
            f"part {number + 1}/{total}: {len(rows)} calls, {count} sentences, "
            f"{seconds:.0f} s on {classify.device}",
            flush=True,
        )


if __name__ == "__main__":
    main()
