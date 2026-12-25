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
