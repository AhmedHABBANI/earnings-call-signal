"""Check the signal test on invented data, where the right answer is known.

No real return is used. Invented companies have a persistent tone, fat-tailed returns that
overlap from one quarter to the next, and common sector movements.

Usage: uv run python -m earnings_signal.simulation
"""

import os
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import numpy as np
import pandas as pd

from earnings_signal.evaluation import quarterly, summarize
from earnings_signal.events import HORIZON

QUARTERS = 35  # 2011 to the third quarter of 2019
COMPANIES = 450
SECTORS = 10
SESSIONS_PER_QUARTER = 63
PERSISTENCE = 0.7  # close to the 0.71 measured on real transcripts
RUNS = 1000


def simulate(
    seed: int,
    signal: float = 0.0,
    drift: float = 0.0,
    sector_trap: float = 0.0,
) -> pd.DataFrame:
    """Invent a panel of calls.

    signal: correlation between tone and the return that follows, all else equal.
    drift: correlation between the immediate reaction and the return that follows. Tone
        moves the reaction, so drift alone makes tone look useful when it adds nothing.
    sector_trap: extra return per quarter of the sectors where tone is the most positive.
    """
    rng = np.random.default_rng(seed)
    shape = (QUARTERS, COMPANIES)
    sector = np.arange(COMPANIES) % SECTORS

    # Tone: company habit + sector habit + news of the quarter + common level.
    habit = rng.normal(size=COMPANIES)
    sector_tone = np.linspace(-1, 1, SECTORS)
    news = rng.normal(size=shape)
    own = np.sqrt(PERSISTENCE) * habit + np.sqrt(1 - PERSISTENCE) * news
    tone = own + 0.5 * sector_tone[sector] + rng.normal(size=(QUARTERS, 1))

    fat = partial(rng.standard_t, 4)
    reaction = 0.3 * news + np.sqrt(1 - 0.3**2) * fat(shape) / np.sqrt(2)

    # Daily sector and market movements, shared by overlapping windows.
    start = np.arange(QUARTERS)[:, None] * SESSIONS_PER_QUARTER + rng.integers(8, 45, shape)
    days = (QUARTERS + 2) * SESSIONS_PER_QUARTER
    sector_path = np.cumsum(0.006 * rng.normal(size=(days, SECTORS)), axis=0)
    market_path = np.cumsum(0.010 * rng.normal(size=days))
    common = sector_path[start + HORIZON, sector] - sector_path[start, sector]
    beta_gap = rng.normal(0, 0.3, COMPANIES)
    common += beta_gap * (market_path[start + HORIZON] - market_path[start])

    noise = 0.12 * fat(shape) / np.sqrt(2)
    size = 0.13  # typical spread of returns between companies over the window
    forward = common + noise + size * (signal * own + drift * reaction)
    forward += sector_trap * sector_tone[sector]

    sessions = pd.bdate_range("2011-01-03", periods=QUARTERS * 66)
    quarter_starts = pd.period_range("2011Q1", periods=QUARTERS, freq="Q").start_time
    first = sessions.searchsorted(quarter_starts)[:, None]
    offset = start - np.arange(QUARTERS)[:, None] * SESSIONS_PER_QUARTER
    return pd.DataFrame(
        {
            "ticker": np.tile(np.arange(COMPANIES), QUARTERS),
            "session": sessions[(first + offset).ravel()],
            "sector": np.tile(sector, QUARTERS),
            "tone": tone.ravel(),
            "reaction_excess": 0.05 * reaction.ravel(),
            "forward_excess": forward.ravel(),
        }
    )


def one_run(seed: int, sector: str | None = None, **world) -> dict:
    table = quarterly(simulate(seed, **world), "tone", sector=sector)
    return {
        f"{name}_{key}": summarize(table[name])[key]
        for name in ("ic", "ic_after", "spread")
        for key in ("mean", "p")
    }


SCENARIOS = {
    "No signal": {},
    "Signal 0.01": {"signal": 0.01},
    "Signal 0.02": {"signal": 0.02},
    "Signal 0.03": {"signal": 0.03},
    "Signal 0.05": {"signal": 0.05},
    "Trap: tone only moves the reaction": {"drift": 0.10},
    "Trap: good sectors, not adjusted": {"sector_trap": 0.01},
    "Trap: good sectors, adjusted": {"sector_trap": 0.01, "sector": "sector"},
}


def main() -> None:
    variants = 12  # size of the variants log: Holm's first threshold is 0.05 / 12
    rows = {}
    # One thread per process: small matrices are slower when every process uses all cores.
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        started = {
            name: pool.map(partial(one_run, **world), range(RUNS), chunksize=50)
            for name, world in SCENARIOS.items()
        }
        for name, results in started.items():
            runs = pd.DataFrame(results)
            rows[name] = {
                "ic": runs["ic_mean"].mean(),
                "ic_after": runs["ic_after_mean"].mean(),
                "spread_%": 100 * runs["spread_mean"].mean(),
                "found_ic_%": 100 * (runs["ic_p"] < 0.05).mean(),
                "found_after_%": 100 * (runs["ic_after_p"] < 0.05).mean(),
                "found_corrected_%": 100 * (runs["ic_after_p"] < 0.05 / variants).mean(),
                "found_spread_%": 100 * (runs["spread_p"] < 0.05).mean(),
            }
    table = pd.DataFrame.from_dict(rows, orient="index")
    print(f"{RUNS} invented histories per line, {QUARTERS} quarters, {COMPANIES} companies")
    print(table.round(3).to_string())


if __name__ == "__main__":
    main()
