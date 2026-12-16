# Where to Live and Work

**What salary in city B buys the same life I have in city A, and can I actually earn it there?**

**Live app:** [https://where-to-live-and-work-arqgo9fvruyt7s7uiik7yc.streamlit.app/](https://where-to-live-and-work-arqgo9fvruyt7s7uiik7yc.streamlit.app/)

This project answers that for 387 U.S. metro areas and 818 occupations. It combines Bureau of Labor Statistics pay and job counts, 2026 federal, state and local income taxes, Bureau of Economic Analysis price levels, and Zillow rents and home values, then ranks metros for a profession. Five professions are featured: software developers, registered nurses, accountants and auditors, data scientists and management analysts.

![Compare](docs/compare.png)

## What it does

* **Compare two metros.** Enter your metro, salary and target metro. The app returns the gross salary that keeps your spending power the same after taxes and local prices, shows every tax line on both sides, and places that salary on the target metro's pay distribution for your occupation.
* **Job hunt.** Where the jobs for your occupation are (count, concentration, jobs per 1,000 workers and estimated openings a year), the pay to target at your level in each metro, the floor that keeps your current life, and links to search openings there. A planner shows where your ask sits on local pay.
* **Rank metros for a profession.** Sort by take home pay in local prices, median pay, job count, job concentration, rent burden, home price to income, net migration, or a balanced score with adjustable weights. Filter by state and minimum jobs, see it on a map, download the table.
* **Pay at your rank.** BLS medians ignore experience, so the app also finds your current percentile among local workers in your occupation and what the same percentile pays in the other metro. That is closer to the offer you would actually get.
* **Where pay goes furthest.** For every metro, the salary you would need and what a job at your pay rank pays there.
* **Remote work.** Same paycheck, live anywhere: spending power in every metro after state and local tax and prices, compared with today.
* **Pay outlook.** Where the median for your occupation in the target metro has been since 2021, where it is likely to be in May 2028 with a backtested range, and BLS's national job projections for 2025 to 2035.
* **Buy a home.** The monthly mortgage and property tax on each metro's typical home at today's 30-year rate, the income that payment needs, and how far the local median pay for your occupation clears it or falls short.
* **Ask Claude.** Type a question such as "I earn $120,000 as a nurse in Chicago; where in Texas would that go furthest?" Claude answers by calling this project's own functions, so every figure matches the other tabs, and shows the calculations it ran. The live app answers the first questions of each visit for free; visitors can add their own Anthropic API key for more.
* **Command line.** Everything above is also a CLI for scripting.

## Findings for the five featured professions

Single filer, local income taxes included, cost of living with rents updated to October 2026, metros with at least 1,000 jobs in the occupation.

| Profession | U.S. median pay | Top 3 by balanced score | Highest take home pay in local prices |
|---|---|---|---|
| Software developers | $135,980 | Austin, San Antonio, Seattle | San Jose ($123,747) |
| Registered nurses | $97,550 | Sacramento, Portland OR, Vallejo | San Jose ($125,766) |
| Accountants and auditors | $83,680 | Charlotte, Denver, Tulsa | Midland TX ($84,692) |
| Data scientists | $120,230 | Seattle, Dallas, Charlotte | Seattle ($110,857) |
| Management analysts | $101,860 | Austin, Durham, Seattle | Durham NC ($97,595) |

A few comparisons the tool makes easy:

| Today | Moving to | Salary that matches | Change |
|---|---|---|---|
| $134,000 in Chicago | Austin | $114,428 | 14.6% less |
| $140,000 in Austin | New York City | $193,194 | 38.0% more |
| $100,000 in Chicago | Seattle | $100,835 | 0.8% more |
| $97,550 in New York City | Sacramento | $87,377 | 10.4% less |

The Chicago to Austin software developer needs $114,428, which sits near the 34th percentile of Austin software developer pay, so most local offers would beat it. Matched by rank instead, a Chicago developer earning $134,000 (about the local median of $134,380) would expect about $133,737 in Austin, which is 14.9% more spending power. The Austin to New York move needs $193,194, around the 67th percentile in New York, because New York adds state tax, a city income tax and a cost of living index of 114.4.

For job seekers the biggest market and the densest one differ. New York has the most software developer jobs (121,000), but San Jose has the highest concentration, 7.1 times the national share, or 79 of every 1,000 jobs. An experienced developer leaving Chicago on $134,000 should aim for $167,280 to $211,860 in Seattle (the 50th to 75th percentile there), and the middle of that range is 41% above the $134,729 that keeps their current life.

![Job hunt](docs/jobs.png)

Buying is a different map. With 20% down at the 7.21% 30-year rate of December 3, 2026, mortgage and property tax on the typical home stay within 28% of the local median pay for software developers in 78% of metros with at least 1,000 of them, for data scientists in 60%, registered nurses in 58%, management analysts in 44% and accountants and auditors in 29%. The typical Austin home ($409,032) needs $117,719 of income; Seattle's ($712,034) needs $187,467.

![Buy a home](docs/home.png)

For remote workers, keeping a $187,000 salary (the San Francisco median for software developers) while moving out of San Francisco raises spending power by 55% in McAllen, 48% in El Paso and 43% in Chattanooga among metros with at least 250,000 jobs.

![Remote work](docs/remote.png)

![Rank metros](docs/rank.png)

## Do people move to where pay goes further?

Not really. [analysis/migration](analysis/migration) joins IRS county to county migration for 2022 to 2024 to the 387 metros and compares each metro's net domestic migration with the take-home pay of its median worker in U.S. average prices.

![Net migration against real pay and income tax](analysis/migration/net_migration_vs_real_pay.png)

* Metros where the median worker's pay goes further did not gain more people. The raw link is negative and, with controls, close to zero in every sample tried.
* Income tax matters. Each point of state and local tax on a $100,000 salary goes with 0.08 points less net migration a year after controlling for pay, housing, size and region, and the 79 metros with no income tax at that salary gained 0.66% of residents a year against 0.10% elsewhere.
* Many movers bring their income: in the 25 fastest growing metros, households moving in report 24% more income per return than those moving out. Retirees and remote workers respond to taxes and climate rather than to the local pay scale.
* Among the 46 metros with a million or more residents, Miami, San Jose, Los Angeles, New York and San Francisco lost about 1% of residents a year; Jacksonville, Raleigh, Charlotte, Nashville and Austin gained the most.

The popular destinations and the places where your pay goes furthest are different lists, so the Rank tab and `wheretolive rank` now show both.

## Can you forecast a metro's pay?

Only roughly, and not from local trends. [analysis/forecast](analysis/forecast) tests six methods on BLS pay for May 2021 to May 2025, forecasting from the data available at each point and scoring against what BLS published later, for 41 occupations across 360 metros.

![Error of three forecasting methods by horizon](analysis/forecast/methods.png)

* Extrapolating a metro's own recent pay growth misplaces it against other metros by 7.7% two years ahead and 14.9% three years ahead, against 4.1% and 5.0% for keeping today's gaps. Local figures jump around and the jumps mostly reverse: Austin's software developer median rose 20% from May 2022 to May 2023, then 2% in the next two years.
* Occupations that grew fastest nationally from 2021 to 2023 were not the fastest from 2023 to 2025 (rank correlation -0.14).
* So the app projects today's median forward at the recent national pace for a typical job, 3.5% a year, and shows the range that 80% of past outcomes fell in: about -8% to +9% three years out for large metro and occupation pairs.

![Pay outlook](docs/outlook.png)

## How the numbers work

**Same life, different city.** Take home pay in metro A divided by A's cost of living index is the spending power to match. The app searches for the gross salary in metro B whose take home pay, divided by B's index, is equal. Because the tax schedule is inverted numerically (bisection), differences in progressive state brackets and local taxes are part of the answer rather than an afterthought.

**Cost of living.** BEA Regional Price Parities for 2025 (U.S. = 100) cover goods, rents, utilities and other services. BEA publishes them with a lag, so the default view moves the housing component forward: each metro's BEA rent parity is scaled by its Zillow Observed Rent Index growth since the 2025 average relative to U.S. rent growth, and the change enters the all items index with a housing weight of 0.18. That weight is not assumed. Regressing BEA's all items index on its four published components across all 387 metros (weights constrained to sum to one) gives 0.45 goods, 0.18 housing, 0.00 utilities and 0.37 other services. Relative rent growth is clipped to plus or minus 10% because a few small metros show Zillow jumps that look like sample changes, for example a 34% rise in Abilene, TX since the 2025 average. The published BEA index is one click away.

**Taxes (2026).**

* Federal brackets from IRS Rev. Proc. 2025-32, taking the larger of the standard deduction and itemized state and local income tax under the 2026 SALT cap ($40,400, phased down above $505,000 of income).
* Social Security at 6.2% up to the $184,500 wage base, Medicare at 1.45%, and the 0.9% Additional Medicare Tax.
* All 50 states and DC: brackets, standard deductions, exemptions, credits and the main phase-outs. The base is the Tax Foundation's February 2026 table, updated for laws passed later in 2026: Georgia HB 463 (4.99%), South Carolina Act 110 (a new 1.99% and 5.21% structure starting from federal AGI), Utah SB 60 (4.45%), Arkansas's May special session (3.7% top rate) and West Virginia SB 392 (rates cut 5%). Indexed 2026 amounts and state rules such as New York's and Connecticut's benefit recapture, Oregon's subtraction for federal tax, Massachusetts's payroll tax deduction and Idaho's grocery credit follow PolicyEngine US.
* Local income taxes for 30 metros where the principal city or county levies one: New York City (with its school tax credits); Philadelphia; Pittsburgh; Baltimore City and three other Maryland counties; 12 Indiana counties including Marion (Indianapolis); Columbus, Cleveland and Cincinnati; Detroit and Grand Rapids; Louisville and Lexington; Kansas City and St. Louis; Birmingham; and Portland's Metro and Multnomah County taxes on higher incomes. They apply when you live in the principal city's state and can be switched off.
* For metros that cross state lines you choose the state you would live in, so Portland residents can live in Vancouver, WA and Kansas City residents in Kansas.

**Pay at your rank.** Your salary is placed on your metro's published 10th, 25th, 50th, 75th and 90th percentiles for your occupation by linear interpolation, and the same percentile is read off the other metro's distribution. Outside the published range the salary is scaled by the ratio of the two metros' 10th (or 90th) percentiles.

**Pay.** BLS Occupational Employment and Wage Statistics, May 2025: 10th, 25th, 50th, 75th and 90th percentile annual wages, mean wage, employment, jobs per 1,000 and location quotient for every detailed occupation BLS publishes for each metro. Where BLS reports a wage only as "$239,200 or more", the app uses $239,200 (or the next lower percentile when that is higher) and flags it.

**Job hunt.** BLS does not publish pay by experience, so levels use parts of each metro's distribution: entry level is the 10th to 25th percentile, early career the 25th to 50th, experienced the 50th to 75th and senior the 75th to 90th; "match my current pay" carries your own percentile instead. Concentration is BLS's location quotient, the occupation's share of local jobs divided by its share nationally. Openings a year are estimates: BLS projects openings only nationally, so each metro gets the national figure in proportion to its share of the occupation's jobs. Your floor is the equivalent salary from the Compare tab.

**Buying a home.** Zillow's typical home value for the metro, 20% down (adjustable), a 30-year fixed loan at Freddie Mac's latest weekly average rate, and property tax at the metro's effective rate: median real estate taxes paid divided by median owner home value from the Census Bureau's 2020 to 2024 American Community Survey. The income needed is the payment divided by 28%, the front-end ratio lenders commonly use. ACS reports taxes of $10,000 or more as $10,001, so the few metros at that cap are flagged.

**Pay outlook.** Today's median grown at the job-weighted average growth of U.S. occupation medians from May 2023 to May 2025 (3.5% a year). The likely range is the 10th to 90th percentile of outcomes around that pace in backtests on May 2021 to May 2025 data, by the number of jobs in the metro and occupation. History comes from the OEWS files for May 2021 to May 2025; BLS moved to the 2023 metro boundaries in May 2024, so the 21 metros with new codes, mostly in New England, are mapped forward and flagged. National job growth is from BLS Employment Projections 2025 to 2035.

**Ask Claude.** The assistant (`src/wheretolive/assistant.py`) gives Claude six tools that wrap the model: compare two metros, rank metros for an occupation, the job market for an occupation, remote mode, a metro profile (prices, taxes, home costs, migration, pay outlook) and occupation search. Its instructions require a tool call for every figure, state the defaults (single filer, local taxes on) and ask it to say what the model leaves out. A visitor's own API key stays in the browser session and goes only to Anthropic; with it they can pick Claude Sonnet 5.5 (the default), Haiku 5.5 or Opus 5.5. The host can also put a key in Streamlit secrets so visitors need none. Answers on the host's key use Claude Haiku 5.5 and are capped at 10 questions per visit and 100 a day across all visitors, all adjustable in secrets, and the system prompt and tools are marked for prompt caching because they repeat on every tool round.

**Balanced score.** The average of percentile ranks for take home pay in local prices (weight 0.5), the log of job count (0.25) and the share of median pay that typical rent takes (0.25), computed among the metros that pass your filters.

## Checks

**Against PolicyEngine US.** `validation/policyengine_check.py` runs 4,180 cases through [PolicyEngine US](https://github.com/PolicyEngine/policyengine-us), an open source model of federal and state tax law: every state and DC, single and married with one earner, wages from $30,000 to $400,000. State income tax differs by $22 on average (94% of cases within $25), federal by $39, payroll tax by $0, and the four local taxes PolicyEngine models (New York City, Philadelphia, Baltimore City and Marion County) by $3. The first run found real gaps, including five states that changed their tax law in spring 2026 and New York City's school tax credits, all fixed. What remains is explained in [validation/README.md](validation/README.md).

**Test suite** (142 tests, runs offline in about ten seconds):

* Federal tax, FICA, state tax and the 2026 law changes against hand calculations, including the phase-outs and recapture rules above.
* New York State and New York City tax at $100,000 matching PolicyEngine to the cent ($4,859.75 state, $3,174.69 city).
* The processed pay data against the raw BLS file: a spot check of 2,000 random metro and occupation rows during the build matched exactly on jobs, median pay and location quotient, and Austin software developers (31,960 jobs, $134,120 median) are pinned in a test.
* Inverting the tax schedule returns the target take home pay within a dollar, a move from A to B and back returns the starting salary, and the "current" cost index differs from BEA's only through the housing term.
* Every local tax points at a metro in the right state, and every metro's states have tax parameters.
* The Ask Claude tab runs headless in Streamlit's AppTest with a stubbed answer: visitors without a host key must paste one, the host key answers with the host model, and the per-visit and daily caps stop further questions unless a visitor adds their own key.
* The assistant's tool loop runs against a scripted client and, through the Anthropic Python SDK with a mocked network, checks the exact request it sends: system prompt, tool definitions, tool results matched to their calls, and conversation history.
* Job hunt targets equal the published percentiles for each level, openings add up to the national projection in proportion to jobs, the floor equals the equivalent salary, and matching carries your pay rank.
* The pay outlook grows at the stated pace, its ranges widen with the horizon and narrow with metro size, history for Austin software developers matches the 2025 data, and the history builder maps New England's old codes forward and skips Excel lock files inside BLS zips.
* The migration builder reproduces the IRS figures for Autauga County, AL, and moves between two counties of one metro cancel.

## Quick start

```bash
pip install -e ".[app]"
streamlit run src/wheretolive/app.py
```

The app also runs on Streamlit Community Cloud straight from this repository: main branch, entry file `src/wheretolive/app.py`, dependencies from `requirements.txt`. The Ask Claude tab works with each visitor's own key. To answer for everyone, add the key to the app's secrets; the other three lines are optional and show the defaults:

```toml
ANTHROPIC_API_KEY = "sk-ant-..."
ASSISTANT_MODEL = "claude-haiku-5-5"
ASSISTANT_QUESTIONS_PER_VISIT = 10
ASSISTANT_QUESTIONS_PER_DAY = 100
```

Set a monthly spend limit on that key's workspace in the Anthropic Console as well; the daily cap resets whenever the app restarts. For the assistant on the command line, `pip install -e ".[assistant]"`.

Command line:

```bash
wheretolive compare --from Chicago --to Austin --salary 134000 --occupation "software developers"
wheretolive rank --occupation "registered nurses" --by score --min-jobs 1000 --top 15
wheretolive rank --occupation "data scientists" --salary 120000 --from Seattle --top 10
wheretolive rank --occupation 13-2011 --state TX OK LA
wheretolive rank --occupation "software developers" --by net_migration_rate --min-jobs 5000
wheretolive remote --salary 187000 --from "San Francisco" --min-metro-jobs 250000
wheretolive home --occupation "registered nurses" --min-jobs 1000 --top 15
wheretolive jobs --occupation "software developers" --from Chicago --salary 134000 --top 15
wheretolive jobs --occupation "registered nurses" --level entry --by lq --min-jobs 2000
ANTHROPIC_API_KEY=... wheretolive ask "Where would a nurse's pay go furthest in Texas?" --show-tools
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

Zillow publishes every month, so a scheduled GitHub Action (`.github/workflows/refresh-data.yml`) runs `pipeline/refresh_zillow.py` and `pipeline/fetch_housing.py --rate-only` on the 22nd, reruns the tests and opens a pull request with the new rents, home values and mortgage rate. `python pipeline/fetch_housing.py` without the flag also rebuilds the property tax rates from the latest ACS. The figures in this README use the October 2026 data.

Pay history and job projections come from `pipeline/build_history.py` (OEWS May 2021 to May 2025 and BLS Employment Projections), and `analysis/forecast/backtest.py` reruns the backtests and writes the outlook's pace and ranges. BLS publishes new OEWS estimates each spring.

The migration figures come from `pipeline/build_migration.py`, which downloads the IRS and Census files, writes the analysis inputs and the app's `migration.csv`; `analysis/migration/migration.py` then rebuilds the tables and chart. IRS publishes a new year of migration data each spring.

`manifest.json` records source vintages and SHA-256 hashes of the inputs. BEA publishes a new year of price parities each December (`RPP_YEAR` in `pipeline/build_dataset.py`); tax parameters live in `src/wheretolive/data/taxes_2026.json` so a new year is a data change, not a code change.

## Project layout

```
pipeline/
  download.py          fetch the five public source files
  build_dataset.py     clean, join and compress them; Zillow to metro crosswalk
  refresh_zillow.py    monthly update of rents and home values only
  fetch_housing.py     property tax rates (ACS) and the 30-year mortgage rate (FRED)
  build_migration.py   IRS county migration summed to metros, plus analysis inputs
  build_history.py     OEWS pay history 2021 to 2025 and BLS employment projections
  cbsa_centroids.csv   map coordinates from the Census Gazetteer
src/wheretolive/
  taxes.py             federal, FICA, state and local tax engine and its inverse
  costs.py             cost of living index and rent update
  compare.py           equivalent salary, pay at your rank, remote mode, home buying, rankings, score
  forecast.py          pay outlook: projection, likely range, history, national job outlook
  jobs.py              job hunt: where the jobs are, pay to target by level, floor, search links
  assistant.py         Ask Claude: tool definitions, tool runner and the conversation loop
  dataset.py           data loading and fuzzy lookup of metros and occupations
  design.py            the app's highway sign look: palette, stylesheet, signs, shields, route table
  cli.py, app.py       command line and Streamlit app
  reload.py            reloads changed modules when a deploy lands under a running app
  static/              Overpass typeface (SIL Open Font License) and the app icon
  data/                processed data, tax parameters, manifest
tests/                 offline tests
validation/            comparison with PolicyEngine US, results and summary
analysis/migration/    do people move to where pay goes further? data, script, results, chart
analysis/forecast/     can recent trends forecast a metro's pay? backtests, results, chart
```

## Limits worth knowing

* One earner. Federal itemizing counts state and local income tax only, so mortgage interest, property tax and charity are left out, as are child credits and a second income.
* DC, Georgia, Virginia and Oklahoma require itemizing on the state return when you itemize federally; the model keeps the state standard deduction, which matters only at high incomes. Alabama differs from PolicyEngine by about $450 on average, which is not resolved yet. Missouri's partial deduction for federal tax is not modeled.
* Remote mode taxes you where you live. Rules that tax remote work where the employer is, such as New York's, are not modeled.
* The pay outlook assumes national pay keeps its recent pace; it says nothing about a boom or a slowdown, and BLS cautions against reading its yearly estimates as a time series.
* The assistant can still misread a question. It names the metro it used and shows the calculations it ran, so a wrong reading is easy to spot.
* Home costs cover mortgage and property tax only. Insurance, HOA dues and mortgage insurance for smaller down payments are left out, and the property tax rate is the metro median, not your county's.
* Smaller local income taxes outside the listed places (common in Pennsylvania, Ohio, Kentucky and Michigan) are left out.
* BLS medians describe everyone in the occupation, not a specific level of experience. Use the percentile view to judge where an offer for your level would land.
* Zillow rents cover 382 of the 387 metros and home values cover 380. Where they are missing, the app uses BEA prices as published and shows no rent or home value.
* Puerto Rico metros are excluded because BEA publishes no price parities for them and they have a separate tax system.

## Sources

* U.S. Bureau of Labor Statistics, Occupational Employment and Wage Statistics, May 2025 (and May 2021 to May 2024 for the pay history); Employment Projections 2025 to 2035, Table 1.2.
* U.S. Bureau of Economic Analysis, Regional Price Parities by MSA, 2008 to 2025 (released December 10, 2026).
* Zillow Research: Zillow Home Value Index and Zillow Observed Rent Index, metro level, through October 2026. Housing data provided by Zillow and used with attribution.
* U.S. Census Bureau, 2024 Gazetteer files (metro coordinates); American Community Survey 2020 to 2024 5-year estimates, tables B25103 and B25077 (property tax).
* IRS Statistics of Income, U.S. Population Migration Data, 2022 to 2023 and 2023 to 2024 (county files); U.S. Census Bureau delineation file list 1, July 2023.
* Freddie Mac, Primary Mortgage Market Survey, 30-year fixed rate, via FRED series MORTGAGE30US.
* IRS Rev. Proc. 2025-32; Social Security Administration 2026 contribution and benefit base; Tax Foundation, State Individual Income Tax Rates and Brackets for 2026; Georgia HB 463, South Carolina Act 110, Utah SB 60, Arkansas SB 1 (First Extraordinary Session) and West Virginia SB 392, all of 2026; PolicyEngine US 2.196.0 parameters; NY Form IT-2105-I (2026); City of Philadelphia, Pittsburgh, Cincinnati, Lexington-Fayette, Detroit and Kansas City tax pages; Comptroller of Maryland 2026 local rates; Indiana Department of Revenue Departmental Notice 1; City of Portland Revenue Division.

## License

MIT for the code. Source data remains subject to each publisher's terms. The Overpass typeface, an open-source take on the Highway Gothic lettering of U.S. road signs, is bundled under the SIL Open Font License 1.1 (`src/wheretolive/static/OVERPASS_LICENSE.txt`).
