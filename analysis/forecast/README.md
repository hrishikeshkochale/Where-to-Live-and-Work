# Can recent pay trends forecast a metro's pay?

The app shows a three-year pay outlook for every metro and occupation. Before choosing how to make it, this analysis tested six methods on BLS pay data for May 2021 to May 2025: each method forecasts from the data available at the time and is scored against what BLS published later. The test covers 41 occupations (the 40 largest and data scientists) across 360 metros, about 14,300 metro and occupation pairs per test.

![Error of three forecasting methods by horizon](methods.png)

## Findings

1. **Local trends make forecasts worse.** Extrapolating a metro's own recent pay growth for an occupation misplaces it against other metros by 4.1% a year ahead, 7.7% two years ahead and 14.9% three years ahead, against 2.8%, 4.1% and 5.0% for simply keeping today's gaps between metros. Adding the metro's overall wage trend to the occupation's national pace also hurts (3.4%, 5.9% and 10.3%). Local OEWS figures move around year to year, partly from sampling, so recent jumps mostly reverse rather than continue. Austin's software developers are a good example: their median jumped 20% from May 2022 to May 2023 and then grew 2% in two years.
2. **Fast-growing occupations did not stay fast.** Nationally, occupations whose median rose fastest from 2021 to 2023 did not rise fastest from 2023 to 2025 (rank correlation -0.14 across 826 occupations), so projecting an occupation's own national trend also overshoots (bias of +4.6% two years ahead).
3. **The level depends on the national pace, which is the hard part.** Growing every median at the national pace of the median worker was most accurate one and two years ahead, while growing it at the pace of a typical occupation was best three years ahead (5.6% error against 10.1%). The two differ because the median worker's pay is held down when jobs shift toward lower paid occupations: from 2021 to 2025 a typical occupation's median grew 4.6% a year and the median worker's only 2.7%.

## What the app does with this

* **Projection.** Today's median, grown at the recent pace of a typical occupation: the job-weighted average growth of U.S. occupation medians over the last two years (3.5% a year from May 2023 to May 2025), which is the measure that matches pay for a given job and was the most robust at three years.
* **Likely range.** The 10th to 90th percentile of outcomes around that pace in these data, for metro and occupation pairs of similar size. Three years out that is about -8% to +9% where the occupation has 10,000 or more jobs in the metro and -11% to +11% where it has fewer than 1,000. The range assumes the national pace holds; it does not cover a national boom or slowdown.
* **Context.** The metro's and the U.S. median for each year since 2021, and BLS Employment Projections for national job growth from 2025 to 2035.

Full tables: [results.md](results.md).

## Limits

* Five years of data, and only one three-year test window, whose history is a single year. Results from a period of high inflation and then slowing pay growth may not carry over.
* BLS builds each May estimate from three years of surveys and warns against reading year to year changes as trends. That is part of why local trends fail here.
* BLS redrew metro boundaries with the May 2024 estimates. The 21 metros whose codes changed, mostly in New England, are left out of the tests, and the app marks their earlier figures.
* Year by year history is kept for 41 occupations; the projection itself works for all 818.

## Reproduce

```bash
pip install -e ".[analysis]"
python pipeline/build_history.py --raw data/raw --contact you@example.com   # OEWS 2021 to 2025, BLS projections
python analysis/forecast/backtest.py                                        # tables, chart, forecast.json
```

Sources: BLS Occupational Employment and Wage Statistics, May 2021 to May 2025 (metro and national files); BLS Employment Projections 2025 to 2035, Table 1.2.
