"""Test whether a score predicts returns, one quarter at a time.

Companies are only compared with each other within the quarter of their call. Each quarter
gives one value per measure, and the statistics are computed on these quarterly values:

- ic: rank correlation between the score and the return that follows;
- ic_after: the same, once the immediate reaction (and sectors, if given) is accounted for;
- spread: average return of the top fifth of scores minus that of the bottom fifth.

The main measure, fixed before looking at any return, is ic_after. Its p-values are
corrected for the number of variants tried (Holm).
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.stats import rankdata, t

RETURN = "forward_excess"
CONTROLS = ("reaction_excess",)
BUCKETS = 5
MIN_CALLS = 50
# A 60-day return window only overlaps those of the next quarter.
LAGS = 1


def _correlation(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    scale = np.sqrt((a @ a) * (b @ b))
    return float(a @ b / scale) if scale > 1e-9 else np.nan


def quarterly(
    panel: pd.DataFrame,
    score: str,
    controls: Sequence[str] = CONTROLS,
    sector: str | None = None,
    min_calls: int = MIN_CALLS,
) -> pd.DataFrame:
    """Measure the link between a score and returns in each quarter.

    `panel` has one row per call: session, forward_excess, the score and the controls.
    All measures use the same calls. Quarters with too few calls are left out.
    """
    used = [score, RETURN, *controls] + ([sector] if sector else [])
    complete = panel.dropna(subset=used)
    # Plain arrays: this loop runs thousands of times in the simulation.
    values = complete[[score, RETURN, *controls]].to_numpy(dtype=float)
    groups = pd.get_dummies(complete[sector]).to_numpy(dtype=float) if sector else None
    quarters = complete.groupby(complete["session"].dt.to_period("Q")).indices
    rows = {}
    for quarter, members in quarters.items():
        n = len(members)
        if n < min_calls:
            continue
        returns = values[members, 1]
        ranks = rankdata(values[members], axis=0)
        known = [np.ones((n, 1)), ranks[:, 2:]] + ([groups[members]] if sector else [])
        known = np.column_stack(known)
        left = ranks[:, :2] - known @ np.linalg.lstsq(known, ranks[:, :2], rcond=None)[0]
        bucket = np.ceil(ranks[:, 0] / n * BUCKETS).astype(int)
        means = {f"q{b}": returns[bucket == b].mean() for b in range(1, BUCKETS + 1)}
        rows[quarter] = {
            "calls": n,
            "ic": _correlation(ranks[:, 0], ranks[:, 1]),
            "ic_after": _correlation(left[:, 0], left[:, 1]),
            "spread": means[f"q{BUCKETS}"] - means["q1"],
            **means,
        }
    # The error calculation needs quarters in chronological order.
    return pd.DataFrame.from_dict(rows, orient="index").sort_index()


def summarize(values: pd.Series) -> dict:
    """Average of quarterly values, with a t-test allowing for overlapping windows."""
    x = values.dropna().to_numpy(dtype=float)
    n = len(x)
    if n < 8:
        return {"quarters": n, "mean": x.mean() if n else np.nan}
    gaps = x - x.mean()
    variance = gaps @ gaps / n
    for lag in range(1, LAGS + 1):  # Newey-West
        variance += 2 * (1 - lag / (LAGS + 1)) * (gaps[lag:] @ gaps[:-lag]) / n
    error = np.sqrt(variance / (n - 1))
    ratio = x.mean() / error
    margin = t.ppf(0.975, n - 1) * error
    return {
        "quarters": n,
        "mean": x.mean(),
        "low": x.mean() - margin,
        "high": x.mean() + margin,
        "t": ratio,
        "p": 2 * t.sf(abs(ratio), n - 1),
        "positive": (x > 0).mean(),
    }


def holm(p_values: pd.Series) -> pd.Series:
    """Correct p-values for the number of tests, whatever the links between them."""
    ordered = p_values.sort_values()
    factors = np.arange(len(ordered), 0, -1)
    return (ordered * factors).cummax().clip(upper=1).reindex(p_values.index)


def compare(panel: pd.DataFrame, scores: Sequence[str], **options) -> pd.DataFrame:
    """Test every variant and correct the main p-value for their number."""
    rows = {}
    for score in scores:
        table = quarterly(panel, score, **options)
        after = summarize(table["ic_after"])
        rows[score] = {
            "quarters": after["quarters"],
            "ic": table["ic"].mean(),
            "ic_after": after["mean"],
            "low": after["low"],
            "high": after["high"],
            "t": after["t"],
            "p": after["p"],
            "spread": table["spread"].mean(),
        }
    result = pd.DataFrame.from_dict(rows, orient="index")
    result["p_corrected"] = holm(result["p"])
    return result


def breakdown(panel: pd.DataFrame, score: str, by: str, **options) -> pd.DataFrame:
    """Repeat the main test in each group: sub-period or sector."""
    rows = {}
    for name, group in panel.groupby(by):
        table = quarterly(group, score, **options)
        rows[name] = summarize(table["ic_after"]) if len(table) else {"quarters": 0}
    return pd.DataFrame.from_dict(rows, orient="index")
