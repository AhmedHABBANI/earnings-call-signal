# Signal

## Version 1: dictionary tone

`uv run python -m earnings_signal.tone` scores each call with the [Loughran-McDonald dictionary](https://sraf.nd.edu/loughranmcdonald-master-dictionary/) (free for academic research, not redistributed here):

> tone = (positive words - negative words) / (positive words + negative words)

- **Who speaks:** management only. Analysts are scored apart, as a diagnostic.
- **Sections:** prepared remarks and answers are scored separately, then together.
- **Change in tone:** difference with the company's previous call, held 45 to 150 days earlier.
- **Too short:** a section under 200 words gets no score.

Choices made from the texts alone, before looking at any return:

| Choice | Reason |
| --- | --- |
| Only words listed in 2009, including those removed in 2020 | Later additions were not known when the study starts in 2011 |
| Ignore "question(s)" | About 22% of the negative words in answers, with no negative meaning |
| Ignore "good morning", "great question" and similar | Courtesy, not tone |
| Ignore a positive word within three words after a negation | "Not a strong quarter" is not positive |

The dictionary does not say when the words removed in 2020 were first listed. We assume 2009.

## Plausibility checks (texts only, no returns)

Average tone by quarter in which the call was held:

| Quarter | Prepared remarks | Answers |
| --- | --- | --- |
| 2007 Q1 | 0.47 | 0.39 |
| 2009 Q1 | 0.04 | 0.10 |
| 2009 Q4 | 0.27 | 0.28 |
| 2020 Q1 | 0.47 | 0.44 |
| 2020 Q2 | 0.06 | 0.16 |
| 2021 Q2 | 0.51 | 0.50 |

- The score falls in both crises and recovers afterwards.
- Prepared remarks are more positive than answers in calm periods and fall further in crises.
- The two sections are related but distinct (correlation 0.53).
- Tone is persistent from one call to the next (correlation 0.71), which should limit portfolio turnover. It also means that the level partly reflects a company's habits, hence the change in tone.
- The average level moves a lot over time, so companies must be compared with each other at the same date, not across dates.

## Version 2: FinBERT tone

[FinBERT](https://huggingface.co/ProsusAI/finbert) (licence CC BY-NC-SA 4.0, pinned revision) gives each sentence a probability of being positive, negative or neutral.

> tone = average over sentences of (positive probability - negative probability)

- Same speakers and sections as version 1. Sentences under five words are dropped.
- It reads sentences in context, where the dictionary only counts words.
- The model was published in 2019 and classifies sentiment without predicting returns. Its training texts overlap the development period, not the final test.
- Computed on a GPU with [this notebook](../notebooks/finbert_colab.ipynb), which reads the transcripts from Hugging Face and saves only sums per call.
- **Too short:** a section under 10 sentences gets no score (about 200 words, as in version 1).
- `uv run python -m earnings_signal.finbert_tone` turns these sums into scores.

Checks on the texts alone, before looking at any return (27,275 calls, 9.3 million sentences, October 2010 to 2024):

| Quarter | Prepared remarks | Answers |
| --- | --- | --- |
| 2020 Q1 | 0.35 | 0.21 |
| 2020 Q2 | 0.23 | 0.15 |
| 2021 Q2 | 0.39 | 0.24 |

- Like the dictionary, it falls in spring 2020 and recovers afterwards.
- **Related to the dictionary, not a copy:** average rank correlation within quarters of 0.69 for the overall tone and 0.55 for its change.
- Persistence from one call to the next is similar (0.73), as is the link between remarks and answers (0.47).

## Main hypothesis

Fixed on 2026-12-28, before looking at any return.

- **Main variant:** number 1, the dictionary tone over all management words. It is the simplest score and the starting point of the project. It is judged alone, at the 5% level.
- **Secondary variants:** the 11 others, with p-values corrected for their number (Holm).
- **Measure:** `ic_after`, once the following factors are accounted for, all known before the return starts:

| Factor | Definition |
| --- | --- |
| Immediate reaction | Return from the close of J-1 to the close of J+1, in excess of the index |
| Sector | GICS sector on the day of the call (`sectors.py`) |
| Past performance | Return over the past year, leaving out the last month |
| Market sensitivity | Beta to the index over the past year of daily returns |
| Size | Median daily dollar volume before the call, for lack of historical market values |

## How the signal is tested

`evaluation.py`, written and checked on invented data before looking at any real return. Companies are only compared with each other within the quarter of their call.

| Measure | Meaning |
| --- | --- |
| `ic` | Rank correlation between the score and the return over the 60 sessions after J+1, in excess of the index |
| `ic_after` (**main measure**) | The same, once the immediate reaction and the other factors above are accounted for |
| `spread` | Average return of the top fifth of scores minus that of the bottom fifth |

- **Statistics:** computed on quarterly values (35 usable quarters in development), allowing for return windows that overlap the next quarter (Newey-West, one lag).
- **Many variants:** the p-values of the secondary variants are corrected for their number (Holm).
- **Stability:** the main measure is repeated by sub-period and by sector.
- **Not a strategy:** ranking within a quarter uses calls held later in that quarter. The portfolio stage must rank with past calls only.

### Checks on invented data

`uv run python -m earnings_signal.simulation`: 1,000 invented histories per line, 35 quarters, 450 companies. "Found" means a p-value under 5%; "corrected" means under 5% / 12 variants.

| Invented world | Average `ic` | Average `ic_after` | Found with `ic` | Found with `ic_after` | Found, corrected |
| --- | --- | --- | --- | --- | --- |
| No signal | 0.000 | 0.000 | 6.2% | 5.8% | 0.5% |
| Signal of 0.01 | 0.011 | 0.010 | 18% | 18% | 4% |
| Signal of 0.02 | 0.021 | 0.021 | 55% | 53% | 19% |
| Signal of 0.03 | 0.031 | 0.031 | 87% | 85% | 52% |
| Signal of 0.05 | 0.052 | 0.051 | 100% | 100% | 97% |
| Trap: tone only moves the reaction, which then drifts | 0.017 | 0.000 | 40% | 5.3% | 0.7% |
| Trap: positive sectors do better, not adjusted | 0.017 | 0.017 | 39% | 40% | 13% |
| Trap: positive sectors do better, adjusted | 0.017 | 0.000 | 39% | 5.8% | 0.8% |

- With no signal, false alarms stay close to the expected 5%.
- **A weak signal can be missed:** with a true correlation of 0.02, the test finds it about half the time, and one time in five after correction for 12 variants. A null result will mean "no signal above roughly 0.03 to 0.05", not "no signal".
- **Uncontrolled factors look like signal:** the sector trap shows it. Tone may also follow past returns, market exposure or company size, hence the factors listed above. This simulation does not cover them.
- Invented returns are simpler than real ones, so these detection rates are indicative.

## Running the real test

`uv run python -m earnings_signal.study` applies these rules to the development period, then the [portfolio](portfolio.md), and writes `results/development.md` (aggregates only).

- **It refuses to start** while price files are missing, or while an index member trades so little that its prices probably belong to another company.
- **The final test stays hidden:** a test changes every price from 2020 on and checks that nothing changes in the calls, scores and returns that the study uses.
- **By sector:** at least 20 calls per quarter instead of 50, and no sector adjustment. By sub-period: 2011-2013, 2014-2016 and 2017-2019.
- **Rehearsal:** `uv run python -m earnings_signal.rehearsal` runs the same program on invented files with the format and some known defects of the real ones. Without signal it finds none (correlation -0.006, p = 0.54). With a hidden signal of 0.05 it finds 0.050.

## Variants log

Every variant is listed here before its returns are examined, including those that fail.

| # | Variant | Tested against returns |
| --- | --- | --- |
| 1 | Dictionary tone, all management words | No |
| 2 | Dictionary tone, prepared remarks | No |
| 3 | Dictionary tone, answers | No |
| 4 | Change in 1 | No |
| 5 | Change in 2 | No |
| 6 | Change in 3 | No |
| 7 | FinBERT tone, all management sentences | No |
| 8 | FinBERT tone, prepared remarks | No |
| 9 | FinBERT tone, answers | No |
| 10 | Change in 7 | No |
| 11 | Change in 8 | No |
| 12 | Change in 9 | No |
