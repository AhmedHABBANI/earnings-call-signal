# Earnings Call Signal

Does management tone in earnings calls carry information that prices have not yet absorbed, and does it improve a real portfolio once constraints and costs are included?

**Status:** transcripts are parsed and scored with a first dictionary-based tone ([method and checks](docs/signal.md), [data quality](docs/data_quality.md)). The link with returns has not been tested yet.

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
