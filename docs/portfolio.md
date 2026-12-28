# Portfolio

The question: does the **same** constrained portfolio do better with the signal than without it, once costs are paid? Built and checked on invented data only. No real return has been used.

## Rules

Approved on 2026-12-28, before looking at any return: tracking error, costs, rebalancing and the 10% cap per stock (first set at 5%). The others are defaults, also fixed beforehand.

| Rule | Value |
| --- | --- |
| Stocks | Index members on that day, with at least 120 days of prices over the past year |
| Weights | Long only, fully invested, at most 10% per stock |
| Tracking error against the index | At most 3% a year, as planned by the risk model |
| Costs | 0.10% of every amount bought or sold, and a run at 0.20% |
| Rebalancing | Monthly: decided at the close of the last session, traded at the close of the next one |
| Score used | Latest call of each company, from the close of J+1 and for 60 sessions |
| Assumed strength of the signal | Correlation of 0.02 with the next 60 sessions, never adjusted to the results |

**Compared portfolios:** with signal, without signal (same rules, expected returns at zero, so it only tries to follow the index cheaply), equal weights, and the index.

## How it works

- **Expected returns** (`portfolio.py`): scores are ranked between companies on the same date. The part explained by sectors and the other factors of [the signal test](signal.md) is removed, and the rest is scaled by the assumed strength and by the volatility of each stock.
- **No index weights needed:** a fully invested portfolio has a gap with the index equal to the weighted average of the gaps of its stocks.
- **Risk model:** the gap shared by all stocks, 14 statistical factors, and a part specific to each stock, from one year of daily prices.
- **Replay** (`backtest.py`): day by day, weights drift with prices. A delisted stock becomes cash until the next rebalancing.
- **Limits that cannot be met** stop the program instead of being relaxed silently.

## Checks on invented data

`uv run python -m earnings_signal.portfolio_simulation`

Averages over 24 invented histories of nearly nine years, 450 companies. "Gain" is the yearly return of the portfolio with signal minus the one without, after costs. "Found" is the share of histories where this gain has a p-value under 5%.

| True signal | Costs | Gain | Found | Tracking error, with / without signal | Yearly turnover, with / without | Yearly costs, with / without |
| --- | --- | --- | --- | --- | --- | --- |
| None | 0.10% | 0.0% | 8% | 2.9% / 1.4% | 224% / 15% | 0.45% / 0.03% |
| 0.02 | 0.10% | +1.3% | 29% | 2.9% / 1.4% | 224% / 15% | 0.45% / 0.03% |
| 0.05 | 0.10% | +3.3% | 96% | 2.9% / 1.4% | 224% / 15% | 0.45% / 0.03% |
| 0.05 | 0.20% | +2.8% | 96% | 2.6% / 1.5% | 84% / 14% | 0.33% / 0.05% |

- **A useless signal has a price:** about 0.4% a year in costs, for twice the tracking error. The 0.0% in the table is luck on 24 histories. Replaying 60 new histories twice, with scores as they are and then reversed, cancels that luck: the loss is 0.42% (standard error 0.10), equal to the extra costs. The engine does not favour the signal.
- **A weak but real signal is hard to prove with a portfolio:** at 0.02, the gain is visible in less than one history out of three. The signal test and the portfolio must be read together.
- When costs double, the optimizer trades much less instead of paying twice as much.
- These gains depend on the invented market. They say that the tool works, not what to expect from real data.

Tests also check that changing the future never changes past portfolios, that costs are charged on what is traded, and that scores have no effect on the portfolio without signal.

**With the real program:** `study.py` also removes the known factors and sectors from the scores. In the rehearsal without signal, the portfolio with signal lost 2.1% a year (p = 0.03). To tell bad luck from a defect, 24 other histories of 220 companies were replayed twice, with scores as they are and then reversed: average loss of 0.35% (standard error 0.09), against 0.28% of extra costs. No defect found, but one history alone can mislead.

**The cap per stock hardly matters:** moving it from 5% to 10% left the table above unchanged after rounding. On 6 shorter histories per case, with a dispersed index and with three stocks at 6-7% of the index, tracking error was the same under both caps (within 0.01 point). The largest positions stayed near 5%, and positions above 5% never exceeded 8% of the portfolio in total under the 10% cap.

**A defect found this way:** the first risk model planned a tracking error of about 1.2% where the invented portfolio had 1.9%. An optimizer looks for the blind spots of its risk model: it chose the stocks whose shared risk was underestimated by chance. The corrected model is within about 10% on invented data.

## Known limits

- The optimizer does not know the index weights, so it holds less of the largest stocks than the index does. With three stocks at 6-7% of the index, the portfolio without signal gave them about 10% in total instead of 19.5%, and its tracking error rose from 1.5% to 2.1%. This matters for the final test period, when the index is concentrated.
- Costs are proportional: no market impact, which is reasonable only for a modest portfolio.
- Real markets have crises and changing correlations that the invented data do not have. Planned and actual tracking error must be compared again on real data.
