"""Choose the weights of a long-only portfolio that follows the index, with or without signal.

    maximize   expected excess return - risk aversion / 2 x tracking error^2 - trading costs
    subject to weights >= 0, sum = 1, weight <= 10%, tracking error <= 3% a year

Without signal, expected excess returns are zero: the portfolio only tries to follow the
index cheaply. Everything else is identical, so the difference measures the signal alone.

Index weights are not needed. As the portfolio is always fully invested, its gap with the
index is the weighted average of the gaps of its stocks.
"""

import warnings
from dataclasses import dataclass

import cvxpy as cp
import numpy as np
from scipy.stats import norm, rankdata

from earnings_signal.events import HORIZON

YEAR = 252
MAX_TRACKING_ERROR = 0.03
MAX_WEIGHT = 0.10
# With this value, a manager who earns 0.5 of excess return per unit of tracking error
# would choose a tracking error close to the 3% limit.
RISK_AVERSION = 15.0
# Assumed link between the score and the next 60 sessions: deliberately modest, fixed
# before looking at any return, and never adjusted to the results.
ASSUMED_IC = 0.02
FACTORS = 15  # the average gap, then statistical factors
MIN_DAYS = 120


@dataclass
class RiskModel:
    """Yearly risk of the gaps with the index: common factors plus a part of each stock."""

    factors: np.ndarray  # (FACTORS, stocks)
    specific: np.ndarray  # (stocks,)

    def tracking_error(self, weights: np.ndarray) -> float:
        common = self.factors @ weights
        return float(np.sqrt(common @ common + ((self.specific * weights) ** 2).sum()))

    @property
    def volatility(self) -> np.ndarray:
        return np.sqrt((self.factors**2).sum(axis=0) + self.specific**2)


def fit_risk(gaps: np.ndarray) -> RiskModel:
    """Estimate risk from past daily gaps with the index (days x stocks, NaN if missing).

    Stocks without any value are left out of the estimation and get no risk.
    """
    present = ~np.isnan(gaps).all(axis=0)
    if not present.all():
        known = fit_risk(gaps[:, present])
        factors, specific = np.zeros((FACTORS, len(present))), np.zeros(len(present))
        factors[:, present], specific[present] = known.factors, known.specific
        return RiskModel(factors, specific)
    days = (~np.isnan(gaps)).sum(axis=0)
    centered = np.nan_to_num(gaps - np.nansum(gaps, axis=0) / days)
    # Scaled so that the squares add up to a yearly variance, whatever the missing days.
    scaled = centered * np.sqrt(YEAR / days)
    # The average gap is small for each stock but shared by all, so it cannot be diversified.
    # Measured exposures to it are noisy, and an optimizer picks the stocks whose exposure is
    # underestimated by chance: they are pulled towards 1, their average (Vasicek).
    average = scaled.mean(axis=1)
    size = average @ average + 1e-12
    exposure = average @ scaled / size
    noise = ((scaled - np.outer(average, exposure)) ** 2).sum(axis=0) / days / size
    spread = exposure.var() + 1e-12
    exposure = 1 + max(0.0, 1 - noise.mean() / spread) * (exposure - 1)
    rest = scaled - np.outer(average, exposure)
    _, sizes, directions = np.linalg.svd(rest, full_matrices=False)
    others = sizes[: FACTORS - 1, None] * directions[: FACTORS - 1]
    specific = (rest**2).sum(axis=0) - (others**2).sum(axis=0)
    specific = np.maximum(specific, 1e-6)
    # The average also contains a little noise of each stock, already counted as specific.
    shared = max(0.0, size - specific.sum() / len(specific) ** 2)
    return RiskModel(np.vstack([np.sqrt(shared) * exposure, others]), np.sqrt(specific))


def expected_returns(
    score: np.ndarray, volatility: np.ndarray, known: np.ndarray | None = None
) -> np.ndarray:
    """Turn scores into expected excess returns over the next 60 sessions.

    Scores are ranked between stocks of the same date. The part explained by `known`
    (sectors and other factors) is removed. A stock without score gets zero.
    """
    expected = np.zeros(len(score))
    scored = ~np.isnan(score)
    n = scored.sum()
    if n < 50:
        return expected
    z = norm.ppf((rankdata(score[scored]) - 0.5) / n)
    others = np.ones((n, 1)) if known is None else np.column_stack([np.ones(n), known[scored]])
    z = z - others @ np.linalg.lstsq(others, z, rcond=None)[0]
    if z.std() < 1e-9:  # every score is the same once the known factors are removed
        return expected
    z /= z.std()
    expected[scored] = ASSUMED_IC * z * volatility[scored] * np.sqrt(HORIZON / YEAR)
    return expected


class Optimizer:
    """The problem is built once, then solved again at each date with new numbers."""

    def __init__(self, stocks: int, cost: float, max_tracking_error: float = MAX_TRACKING_ERROR):
        self.weights = cp.Variable(stocks, nonneg=True)
        self.expected = cp.Parameter(stocks)
        self.previous = cp.Parameter(stocks, nonneg=True)
        self.largest = cp.Parameter(stocks, nonneg=True)
        self.factors = cp.Parameter((FACTORS, stocks))
        self.specific = cp.Parameter(stocks, nonneg=True)
        common = cp.Variable(FACTORS)
        own = cp.multiply(self.specific, self.weights)
        period = HORIZON / YEAR
        risk = cp.sum_squares(common) + cp.sum_squares(own)
        objective = (
            self.expected @ self.weights
            - RISK_AVERSION / 2 * period * risk
            - cost * cp.norm1(self.weights - self.previous)
        )
        self.problem = cp.Problem(
            cp.Maximize(objective),
            [
                common == self.factors @ self.weights,
                cp.sum(self.weights) == 1,
                self.weights <= self.largest,
                cp.norm(cp.hstack([common, own])) <= max_tracking_error,
            ],
        )

    def solve(
        self, expected: np.ndarray, risk: RiskModel, previous: np.ndarray, allowed: np.ndarray
    ) -> np.ndarray:
        """Return the new weights. Fails loudly if the limits cannot all be met."""
        self.expected.value = np.where(allowed, expected, 0.0)
        self.previous.value = np.maximum(previous, 0.0)
        self.largest.value = np.where(allowed, MAX_WEIGHT, 0.0)
        self.factors.value = np.where(allowed, risk.factors, 0.0)
        self.specific.value = np.where(allowed, risk.specific, 0.0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            self.problem.solve(solver=cp.CLARABEL)
        if self.problem.status not in ("optimal", "optimal_inaccurate"):
            raise RuntimeError(f"No portfolio meets every limit: {self.problem.status}")
        weights = np.where(self.weights.value > 1e-5, self.weights.value, 0.0)
        return weights / weights.sum()
