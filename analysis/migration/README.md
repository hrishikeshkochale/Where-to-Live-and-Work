# Do Americans move to where pay goes further?

The app ranks metros by what a paycheck buys after taxes and local prices. This analysis asks whether people actually move that way. It joins IRS county to county migration for tax years 2022 to 2023 and 2023 to 2024 to the app's 387 metros and relates each metro's net domestic migration to the take-home pay of its median worker, in U.S. average prices.

![Net migration against real pay and income tax](net_migration_vs_real_pay.png)

## Findings

1. **People are not moving toward higher real pay.** Across metros, a 10% higher real take-home pay for the median worker goes with 0.23 percentage points *less* net migration a year. With income tax, housing, metro size and region held constant the link weakens (0.03 to 0.12 points less across five samples, mostly not statistically significant) but never turns positive.
2. **They are moving toward lower income taxes and the South.** Each percentage point of state and local income tax on a $100,000 salary goes with 0.08 points less net migration a year, holding the rest constant. The 79 metros with no income tax at that salary gained 0.66% of residents a year on average; the others gained 0.10%. The tax link holds without Florida, without Florida, Arizona and South Carolina, among metros with 250,000 or more residents and when weighted by size (0.04 to 0.07 points). Southern metros gain 0.41 points a year more than Midwestern ones with the same pay, taxes and size.
3. **Many movers bring their income with them.** Metros where homes are expensive relative to local pay are gaining people, not losing them. In the 25 fastest growing metros, households moving in report a median 24% more income per tax return than households moving out; in the 25 fastest shrinking, 4% less. Retirees and people whose income does not depend on local wages respond to taxes, climate and amenities, not to the local pay scale.
4. **The big coastal metros are losing people despite high pay.** Among the 46 metros with a million or more residents, the biggest net losses are Miami, San Jose, Los Angeles, New York and San Francisco (each around 1% of residents a year). The biggest gains are Jacksonville, Raleigh, Charlotte, Nashville and Austin. Miami is the exception to the tax pattern: no income tax, but the lowest real pay of any large metro.
5. **Rents rose more slowly where people arrived.** Since 2024, Zillow rents grew less relative to the U.S. in metros with higher net migration (rank correlation -0.33). This data does not say why.

For a job seeker the practical point is that the popular destinations and the places where your pay goes furthest are different lists. The app's rankings answer the second question; the Rank tab now shows net migration so both are visible.

Full tables: [results.md](results.md). Metro data: [metro_migration.csv](metro_migration.csv).

## Method

* **Migration.** IRS Statistics of Income county inflow and outflow files. For each county, people (exemptions) who moved in from elsewhere in the U.S. and people who moved out, plus those who stayed. Counties are summed to metros using the OMB July 2023 delineation, so a move between two counties in the same metro cancels. The rate is net movers divided by residents at the start of the year (stayers plus leavers), averaged over the two years. Foreign moves are excluded.
* **Real pay.** BLS OEWS May 2025 median annual wage for all occupations in the metro, after 2026 federal, FICA, state and local income tax for a single filer, divided by the app's cost of living index (BEA 2024 price parities with rents updated through Zillow).
* **Taxes.** State and local income tax on a $100,000 salary under 2026 law, as a percent of that salary.
* **Models.** Ordinary least squares with heteroskedasticity robust (HC1) standard errors. The full model adds the log ratio of Zillow's typical home value to median pay, log metro employment and census region. Seven metros without a Zillow home value are dropped.

## Limits

* Correlation across metros, not cause. Places with low taxes also differ in climate, housing supply and much else, and region controls absorb only part of that.
* IRS data covers people on tax returns, not the whole population, and follows filing addresses, so students and some young adults are undercounted.
* Moves from 2022 to 2024 are compared with 2026 tax law. Several states cut rates in between, which mostly narrows rather than reorders the differences.
* The pay measure is the median of all workers. Movers in a particular occupation may respond differently.

## Reproduce

```bash
pip install -e ".[analysis]"
python pipeline/build_migration.py --raw data/raw --contact you@example.com   # IRS, Census and BLS inputs
python analysis/migration/migration.py                                       # tables and chart
```

Sources: IRS Statistics of Income, U.S. Population Migration Data, 2022 to 2023 and 2023 to 2024; U.S. Census Bureau, delineation file list 1, July 2023 (OMB Bulletin 23-01); BLS OEWS May 2025; the app's tax engine, BEA and Zillow data.
