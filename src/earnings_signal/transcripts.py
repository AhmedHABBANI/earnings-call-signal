"""Split raw transcripts into speaker turns, sections and roles.

The dataset ships its own split (`structured_content`), but it drops text whenever a
sentence containing a colon is mistaken for a speaker name. We parse `content` instead.
"""

import re
from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

SOURCE = Path("data/raw/transcripts.parquet")
WORKERS = 6

PREPARED, QA = "prepared", "qa"
MANAGEMENT, ANALYST, OPERATOR = "management", "analyst", "operator"

_LABEL = re.compile(r"^([A-Z][^:\n]{0,79}):(?:\s|$)")
_OPERATOR = re.compile(r"\b(operator|moderator|coordinator)\b", re.IGNORECASE)
_HEADER = re.compile(
    r"^(executives?|analysts?|company participants|conference call participants)$", re.IGNORECASE
)
_TITLE = re.compile(r"\([A-Z.\-]+(?::[A-Z.\-]+)?\)$")
_UNNAMED_ANALYST = re.compile(r"\banalyst\b", re.IGNORECASE)
_QUESTION = re.compile(r"\bquestions?\b|\bQ\s?&\s?A\b", re.IGNORECASE)
_PARTICLES = {
    "de",
    "da",
    "del",
    "der",
    "den",
    "di",
    "du",
    "la",
    "le",
    "van",
    "von",
    "of",
    "and",
    "the",
}
_AFFILIATION = re.compile(r"\s+[-\u2013\u2014\ufffd]+\s+.*$")


@dataclass
class Turn:
    speaker: str
    text: str
    section: str = PREPARED
    role: str = MANAGEMENT


def is_speaker_label(label: str) -> bool:
    """Tell a name ("A. Hennington") from the start of a sentence ("Consider this")."""
    if _HEADER.match(label) or _TITLE.search(label):
        return True
    name = _AFFILIATION.sub("", label).strip()
    words = name.split()
    if not 1 <= len(words) <= 6 or re.search(r"[?!;\"$%]|\d", name):
        return False
    return all(w[0].isupper() or w.lower() in _PARTICLES or not w[0].isalpha() for w in words)


def split_turns(content: str) -> list[Turn]:
    """Cut the raw text into speaker turns, without losing any text."""
    turns: list[Turn] = []
    for line in content.split("\n"):
        line = line.strip()
        match = _LABEL.match(line)
        if match and is_speaker_label(match.group(1)):
            turns.append(Turn(match.group(1).strip(), line[match.end() :].strip()))
        elif line and turns:
            turns[-1].text = f"{turns[-1].text} {line}".strip()
        elif line:
            turns.append(Turn("", line))
    return turns


def _name(speaker: str) -> str:
    return _AFFILIATION.sub("", speaker).strip().lower()


def annotate(turns: Iterable[Turn]) -> list[Turn]:
    """Drop headers, then assign a section and a role to each turn.

    Q&A starts at the first operator turn that mentions questions once somebody else
    has spoken. In Q&A, a speaker is an analyst when the operator introduced them and
    they did not take part in the prepared remarks.
    """
    turns = [t for t in turns if not (_HEADER.match(t.speaker) or _TITLE.search(t.speaker))]
    section, prepared_speakers, announced = PREPARED, set(), []
    for t in turns:
        is_operator = bool(_OPERATOR.search(t.speaker))
        if is_operator and section == PREPARED and prepared_speakers and _QUESTION.search(t.text):
            section = QA
        t.section = section
        if is_operator:
            t.role = OPERATOR
            if section == QA:
                announced.append(t.text.lower())
        elif section == PREPARED:
            prepared_speakers.add(_name(t.speaker))
    introductions = " ".join(announced)
    for t in turns:
        if t.role == OPERATOR or t.section == PREPARED:
            continue
        name = _name(t.speaker)
        surname = name.split()[-1] if name else ""
        introduced = bool(surname) and re.search(rf"\b{re.escape(surname)}\b", introductions)
        if name not in prepared_speakers and (introduced or _UNNAMED_ANALYST.search(t.speaker)):
            t.role = ANALYST
    return turns


def parse(content: str) -> list[Turn]:
    return annotate(split_turns(content))


def listed_participants(content: str) -> dict[str, str]:
    """Roles printed in the header of some transcripts, used only to check `annotate`."""
    roles = {}
    for t in split_turns(content[:20000]):
        if re.match(r"executives?$|company participants$", t.speaker, re.IGNORECASE):
            roles[MANAGEMENT] = t.text.lower()
        elif re.match(r"analysts?$|conference call participants$", t.speaker, re.IGNORECASE):
            roles[ANALYST] = t.text.lower()
    return roles


def _map_batch(function: Callable[[dict], dict], batch: pa.RecordBatch) -> list[dict]:
    return [function(row) for row in batch.to_pylist()]


def map_calls(function: Callable[[dict], dict], columns: list[str]) -> list[dict]:
    """Apply a function to every call, in parallel and in the order of the file."""
    rows, pending = [], deque()
    with ProcessPoolExecutor(WORKERS) as pool:
        for batch in pq.ParquetFile(SOURCE).iter_batches(batch_size=200, columns=columns):
            pending.append(pool.submit(_map_batch, function, batch))
            # Keep few batches in flight: the texts do not all fit in memory.
            if len(pending) > 2 * WORKERS:
                rows.extend(pending.popleft().result())
        while pending:
            rows.extend(pending.popleft().result())
    return rows
