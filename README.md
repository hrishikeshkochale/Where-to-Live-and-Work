# Where to Live and Work

**What salary in city B buys the same life I have in city A, and can I actually earn it there?**

This project answers that for 387 U.S. metro areas and 818 occupations. It combines Bureau of Labor Statistics pay and job counts, 2026 federal, state and local income taxes, Bureau of Economic Analysis price levels, and Zillow rents and home values, then ranks metros for a profession. Five professions are featured: software developers, registered nurses, accountants and auditors, data scientists and management analysts.

![Compare two metros](docs/compare.png)

## What it does

* **Compare two metros.** Enter your metro, salary and target metro. The app returns the gross salary that keeps your spending power the same after taxes and local prices, shows every tax line on both sides, and places that salary on the target metro's pay distribution for your occupation.
* **Rank metros for a profession.** Sort by take home pay in local prices, median pay, job count, job concentration, rent burden, home price to income, or a balanced score with adjustable weights. Filter by state and minimum jobs, see it on a map, download the table.
* **Where my salary goes furthest.** For every metro, the salary you would need and how far the local median for your occupation sits above or below it.
* **Command line.** Everything above is also a CLI for scripting.

## Findings for the five featured professions

Single filer, local income taxes included, cost of living with rents updated to October 2026, metros with at least 1,000 jobs in the occupation.

| Profession | U.S. median pay | Top 3 by balanced score | Highest take home pay in local prices |
|---|---|---|---|
| Software developers | $135,980 | Austin, San Antonio, Seattle | San Jose ($125,958) |
| Registered nurses | $97,550 | Sacramento, Portland OR, Vallejo | San Jose ($128,016) |
| Accountants and auditors | $83,680 | Charlotte, Denver, Tulsa | Midland TX ($83,937) |
| Data scientists | $120,230 | Seattle, Dallas, Austin | Seattle ($111,577) |
| Management analysts | $101,860 | Austin, Seattle, Durham | Huntsville AL ($96,759) |

A few comparisons the tool makes easy:

| Today | Moving to | Salary that matches | Change |
|---|---|---|---|
| $134,000 in Chicago | Austin | $113,103 | 15.6% less |
| $140,000 in Austin | New York City | $194,328 | 38.8% more |
| $100,000 in Chicago | Seattle | $99,450 | 0.5% less |
| $97,550 in New York City | Sacramento | $85,016 | 12.8% less |

The Chicago to Austin software developer needs $113,103, which sits near the 33rd percentile of Austin software developer pay, so most local offers would beat it. The Austin to New York move needs $194,328, around the 67th percentile in New York, because New York adds state tax, a city income tax and a cost of living index of 113.8.

![Rank metros](docs/rank.png)

## How the numbers work

**Same life, different city.** Take home pay in metro A divided by A's cost of living index is the spending power to match. The app searches for the gross salary in metro B whose take home pay, divided by B's index, is equal. Because the tax schedule is inverted numerically (bisection), differences in progressive state brackets and local taxes are part of the answer rather than an afterthought.

**Cost of living.** BEA Regional Price Parities for 2024 (U.S. = 100) cover goods, rents, utilities and other services. BEA publishes them with a lag, so the default view moves the housing component forward: each metro's BEA rent parity is scaled by its Zillow Observed Rent Index growth since the 2024 average relative to U.S. rent growth, and the change enters the all items index with a housing weight of 0.18. That weight is not assumed. Regressing BEA's all items index on its four published components across all 387 metros (weights constrained to sum to one) gives 0.35 goods, 0.18 housing, 0.00 utilities and 0.46 other services. Relative rent growth is clipped to plus or minus 10% because a few small metros show Zillow jumps that look like sample changes, for example a 50% rise in Abilene, TX. The published BEA index is one click away.

**Taxes (2026).**

* Federal brackets and standard deduction from IRS Rev. Proc. 2025-32.
* Social Security at 6.2% up to the $184,500 wage base, Medicare at 1.45%, and the 0.9% Additional Medicare Tax.
* All 50 states and DC: brackets, standard deductions, personal exemptions and exemption credits as of February 2026, updated for Georgia's HB 463 (4.99% rate, higher standard deduction, signed May 2026). Phase-outs are modeled for Connecticut, Maryland, Illinois, Oregon, Utah, Wisconsin and Alabama's standard deduction, plus Alabama's deduction for federal tax, New York's tax benefit recapture and Vermont's minimum tax.
* Local income taxes for 30 metros where the principal city or county levies one: New York City; Philadelphia; Pittsburgh; Baltimore City and three other Maryland counties; 12 Indiana counties including Marion (Indianapolis); Columbus, Cleveland and Cincinnati; Detroit and Grand Rapids; Louisville and Lexington; Kansas City and St. Louis; Birmingham; and Portland's Metro and Multnomah County taxes on higher incomes. They apply when you live in the principal city's state and can be switched off.
* For metros that cross state lines you choose the state you would live in, so Portland residents can live in Vancouver, WA and Kansas City residents in Kansas.

**Pay.** BLS Occupational Employment and Wage Statistics, May 2025: 10th, 25th, 50th, 75th and 90th percentile annual wages, mean wage, employment, jobs per 1,000 and location quotient for every detailed occupation BLS publishes for each metro. Where BLS reports a wage only as "$239,200 or more", the app uses $239,200 (or the next lower percentile when that is higher) and flags it.

**Balanced score.** The average of percentile ranks for take home pay in local prices (weight 0.5), the log of job count (0.25) and the share of median pay that typical rent takes (0.25), computed among the metros that pass your filters.

## Checks

The test suite (72 tests, runs offline in about a second) covers:

* Federal tax, FICA and state tax against hand calculations, including the phase-outs above.
* New York State and New York City tax at $100,000 against a published 2026 worked example ($4,861 state, $3,441 city).
* The processed pay data against the raw BLS file: a spot check of 2,000 random metro and occupation rows during the build matched exactly on jobs, median pay and location quotient, and Austin software developers (31,960 jobs, $134,120 median) are pinned in a test.
* Inverting the tax schedule returns the target take home pay within a dollar, a move from A to B and back returns the starting salary, and the "current" cost index differs from BEA's only through the housing term.
* Every local tax points at a metro in the right state, and every metro's states have tax parameters.

## Quick start

```bash
pip install -e ".[app]"
streamlit run src/wheretolive/app.py
```

Command line:

```bash
wheretolive compare --from Chicago --to Austin --salary 134000 --occupation "software developers"
wheretolive rank --occupation "registered nurses" --by score --min-jobs 1000 --top 15
wheretolive rank --occupation "data scientists" --salary 120000 --from Seattle --top 10
wheretolive rank --occupation 13-2011 --state TX OK LA
wheretolive occupations analyst
```

Options: `--status mfj` for married filing jointly with one earner, `--no-local` to drop city and county taxes, `--method bea` for BEA prices as published, `--from-state` and `--to-state` for metros that span states.

## Refreshing the data

The app ships with a compact processed dataset (`src/wheretolive/data`, about 2.6 MB), so it runs without downloads. To rebuild it:

```bash
pip install -e ".[pipeline]"
python pipeline/download.py --out data/raw --contact you@example.com
python pipeline/build_dataset.py --raw data/raw
```

`manifest.json` records source vintages and SHA-256 hashes of the inputs. BEA's 2025 price parities are scheduled for December 10, 2026; tax parameters live in `src/wheretolive/data/taxes_2026.json` so a new year is a data change, not a code change.

## Project layout

```
pipeline/
  download.py          fetch the five public source files
  build_dataset.py     clean, join and compress them; Zillow to metro crosswalk
  cbsa_centroids.csv   map coordinates from the Census Gazetteer
src/wheretolive/
  taxes.py             federal, FICA, state and local tax engine and its inverse
  costs.py             cost of living index and rent update
  compare.py           equivalent salary, pay percentiles, rankings, balanced score
  dataset.py           data loading and fuzzy lookup of metros and occupations
  cli.py, app.py       command line and Streamlit app
  data/                processed data, tax parameters, manifest
tests/                 offline tests
```

## Limits worth knowing

* One earner who takes the standard deduction. No itemized deductions, child credits or second income.
* Connecticut's benefit recapture and Missouri's and Oregon's partial deductions for federal tax are not modeled. Smaller local income taxes outside the listed places (common in Pennsylvania, Ohio, Kentucky and Michigan) are left out.
* BLS medians describe everyone in the occupation, not a specific level of experience. Use the percentile view to judge where an offer for your level would land.
* Zillow rents cover 382 of the 387 metros and home values cover 380. Where they are missing, the app uses BEA prices as published and shows no rent or home value.
* Puerto Rico metros are excluded because BEA publishes no price parities for them and they have a separate tax system.

## Sources

* U.S. Bureau of Labor Statistics, Occupational Employment and Wage Statistics, May 2025.
* U.S. Bureau of Economic Analysis, Regional Price Parities by MSA, 2008 to 2024 (released February 19, 2026).
* Zillow Research: Zillow Home Value Index and Zillow Observed Rent Index, metro level, through October 2026. Housing data provided by Zillow and used with attribution.
* U.S. Census Bureau, 2024 Gazetteer files (metro coordinates).
* IRS Rev. Proc. 2025-32; Social Security Administration 2026 contribution and benefit base; Tax Foundation, State Individual Income Tax Rates and Brackets for 2026; Georgia HB 463 (2026); NY Form IT-2105-I (2026); City of Philadelphia, Pittsburgh, Cincinnati, Lexington-Fayette, Detroit and Kansas City tax pages; Comptroller of Maryland 2026 local rates; Indiana Department of Revenue Departmental Notice 1; City of Portland Revenue Division.

## License

MIT for the code. Source data remains subject to each publisher's terms.
