# Earnings Call Signal

Does management tone in earnings calls carry information that prices have not yet absorbed, and does it improve a real portfolio once constraints and costs are included?

**Status:** two tone scores (dictionary and FinBERT) are computed for S&P 500 calls from 2011 to 2024. The signal test, the constrained portfolio and the program that runs both are written and checked on invented data. **No score has been compared with real returns yet:** the main hypothesis was fixed first.

- [Signal: definitions, main hypothesis, test and variants log](docs/signal.md)
- [Portfolio: rules, checks and limits](docs/portfolio.md)
- [Data quality](docs/data_quality.md)

## Method

1. **Data**: S&P 500 transcripts, prices and historical index membership, aligned point-in-time.
2. **Signal**: one tone score per call.
3. **Signal test**: predictive power beyond the immediate market reaction.
4. **Portfolio**: the same constrained allocation with and without the signal, net of costs.

The project scope (in French) is in [Projet_Du_Signal_Au_Portefeuille.md](Projet_Du_Signal_Au_Portefeuille.md).

## Development

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
bash checks/check.sh
```

Transcript texts are not redistributed in this repository.
