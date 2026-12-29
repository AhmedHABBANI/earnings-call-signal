# Data quality

Measured on 2026-12-26 with `uv run python -m earnings_signal.quality`, on the transcript file pinned at revision `f3ded37`. Figures cover calls held from 2011 to 2024 unless stated otherwise.

## Transcripts

| Check | Result |
| --- | --- |
| Calls | 26,994 across 655 tickers |
| Empty texts | 1 |
| Median length | about 9,000 words, stable from 2011 to 2024 |
| Q&A section found | 96% to 98% of calls each year |
| At least 200 management words in both sections | 93% to 97% of calls each year |

### The provided speaker split loses text

The dataset ships a split by speaker, but it mistakes some sentences containing a colon for speaker names and drops text. In 1,241 calls (4.6%) it keeps less than 80% of the characters, and in 747 calls less than 50%. The problem is uneven over time (17% of calls in 2024), so using it would distort comparisons between periods.

We split the raw text ourselves (`transcripts.py`). On a sample of 5,600 calls, no character is lost.

### Sections and roles are inferred

- **Q&A** starts at the first operator turn that mentions questions, once somebody else has spoken. 749 calls have no detected Q&A, often because the company uses another format (Netflix, McDonald's).
- **Roles** are inferred from the operator's introductions. Some transcripts print their list of executives and analysts, which gives an independent check: on 12,347 calls, the inferred role agrees with the printed one for 98.6% of the words checked.

### Wrong or duplicated calls

- 146 texts appear twice. Most are share classes of the same company (GOOG/GOOGL, NWS/NWSA), but 23 Exelon calls are also filed under Pepco (POM), and 36 Warner Bros. Discovery or Discovery calls appear under two tickers.
- Recycled tickers also affect transcripts: a 2008 call filed under APO belongs to another company, before Apollo Global Management was listed.
- 232 calls are stamped between midnight and 1 a.m. and 338 fall on a weekend. Their time should not be trusted.

### Transcripts suffer from survivorship bias

Among index members with prices, companies that later disappeared rarely have transcripts:

| Members on 30 June | With transcripts and listed prices | Same, among members delisted since | Members delisted since |
| --- | --- | --- | --- |
| 2011 | 74% | 22% | 83 |
| 2013 | 79% | 25% | 75 |
| 2015 | 82% | 28% | 67 |
| 2017 | 88% | 41% | 46 |
| 2019 | 93% | 74% | 31 |
| 2021 | 95% | 72% | 18 |

Results before 2017 therefore mostly describe companies that survived. This cannot be fixed with this dataset, so results must also be reported by sub-period. The last two columns count companies whose price series ends before 2025; they exclude recycled tickers, so the bias is probably understated.

### The time of day is not reliable

The dataset gives no time zone. In a first sample of 9 companies, trading volume suggests UTC for at least part of the calls. The alignment only uses the day: volume peaks on the day of the call or the next one in 87% of the 209 calls of that sample. This check will be repeated once all prices are available.

## Prices and index membership

See the coverage figures in [decisions.md](decisions.md) (in French). In short, 736 of 815 historical members have prices according to Tiingo's listing, and coverage rises from 85-88% of members in 2011 to 98-99% in 2024. A few listed tickers still return no price (NYX), so the final figure will be slightly lower.

Two traps are handled in `prices.py`:

- **Recycled tickers.** Only the latest holder of a ticker is served, whether a company or an ETF. Former holders are counted as missing.
- **Frozen prices.** After an acquisition, the last price can be repeated for months with no volume (256 days for Medco, 193 for Allegheny Energy). `load_prices` drops these rows, which would otherwise look like zero returns.

## Still to do

- Match each transcript and each price series to the right company, not only to the ticker.
- Measure the share of index members with both a transcript and prices, by date.
- Compare the membership sources with the Wikipedia lists downloaded for the sectors, which may contain members missing from both.

## Prices of the wrong company

Found on 2026-12-28 and 2026-12-30 by looking at prices, volumes and names only.

- **Recycled tickers:** Tiingo serves the latest holder of a ticker for all dates. For AA, BBT, EP, LSI, SUN, and GAS before December 2011, the prices are those of another company than the index member.
- **Buyers that took the name they bought:** before the merger, CB has the prices of ACE instead of Chubb, JCI those of Tyco instead of Johnson Controls, AGN those of Actavis instead of Allergan, and IR those of Gardner Denver instead of Ingersoll-Rand. The names match, so only the SEC identifier reveals them.
- **Effect:** these prices are ignored (`WRONG_COMPANY` in `prices.py`). 37 calls were affected: 14 for LSI, 20 for CB and 3 for JCI. Some CB calls are in fact ACE calls with the right prices; they are dropped too, for simplicity.
- **How they are found:** `uv run python -m earnings_signal.names` compares Tiingo's company names (one request for all tickers) with the names and SEC identifiers on past Wikipedia pages. 68 tickers were checked by hand and are right. 9 are left (CBG, COH, GCI, HCN, LUK, NYX, WAG, WLP, ZMH): Tiingo gives no usable name, so their price level must be checked once downloaded. `study.py` refuses to start until then.
- **Second check:** `study.py` also stops when the typical trading of an index member is under $10 million a day. TIE (Titanium Metals) was checked and is right.
- **Limit:** the pages only give SEC identifiers since 2014. A buyer that took the name it bought before then could go unnoticed.
- **One company under two tickers:** Dr Pepper is served as DPS and KDP with the same returns. Only one is kept in the portfolio (correlation of daily returns above 0.999). GOOG and GOOGL, two share classes, are both kept.
