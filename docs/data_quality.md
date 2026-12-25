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

## Prices and index membership

See the coverage figures in [decisions.md](decisions.md) (in French). In short, 744 of 815 historical members have prices, and coverage rises from 86-89% of members in 2011 to 99% in 2024.

## Still to do

- Match each transcript and each price series to the right company, not only to the ticker.
- Measure the share of index members with both a transcript and prices, by date.
