# Checking the tax engine against PolicyEngine US

[PolicyEngine US](https://github.com/PolicyEngine/policyengine-us) is an open source microsimulation model of federal and state tax law, with each parameter linked to its legal source. This folder compares this project's lightweight tax engine with it on 4,180 cases: every state and DC, single and married filing jointly with one earner, and wages from $30,000 to $400,000 in $10,000 steps, all for tax year 2026. The latest numbers are in [summary.md](summary.md) and every case is in `policyengine_results.csv`.

## Run it

PolicyEngine is a large dependency, so it gets its own environment:

```bash
python -m venv .venv-pe
.venv-pe/bin/pip install policyengine-us pandas
.venv-pe/bin/pip install -e .
.venv-pe/bin/python validation/policyengine_check.py
```

## What the first run found and what changed

The first run used state parameters from the Tax Foundation's February 2026 table. It matched PolicyEngine within $25 in every case for 23 of the 51 state tax systems; the rest pointed to these gaps, now fixed:

* **Laws passed after February 2026.** South Carolina Act 110 replaced its brackets with 1.99% and 5.21% rates on income starting from federal AGI, with a new deduction that phases out. Utah cut its rate to 4.45%, Arkansas its top rate to 3.7% and West Virginia every rate by 5%. All are retroactive to January 1, 2026, and each was confirmed against the state's own announcement or statute.
* **Indexed and conformity amounts.** Arizona follows the federal standard deduction, Hawaii's rose to $8,000, and California, Vermont, Maine, Idaho and DC have 2026 indexed amounts that differ from the table.
* **Rules the first version left out.** New York City's school tax credits (about $270 at $100,000 of income), Connecticut's add-back, recapture and personal tax credit, Ohio's 2026 schedule and income-tested exemptions, Oregon's subtraction for federal tax, Massachusetts's deduction for payroll taxes, Idaho's grocery credit, and the phase-outs in Maine, Rhode Island, Minnesota and Colorado.
* **Federal itemizing.** High earners in high-tax places now deduct state and local income tax when that beats the standard deduction, under the 2026 SALT cap of $40,400.

After these changes, 35 state tax systems match within $25 in every case, the average state difference is $22, and New York City, Baltimore City and Marion County match within $5.

## Differences that remain, and why

* **Alabama (about $450).** PolicyEngine gives Alabama filers an itemized deduction this model does not; the source of that amount has not been confirmed, so the model keeps Alabama's standard deduction.
* **DC, Georgia, Virginia and Oklahoma at high incomes.** These states make you itemize on the state return if you itemize federally. PolicyEngine follows that rule; this model keeps the state standard deduction. A real filer would choose whichever combination costs less, so neither result is a full optimization.
* **Federal tax at high incomes.** PolicyEngine counts state income tax withheld during the year in the SALT deduction, while this model counts the year's tax liability. In Alaska, PolicyEngine also adds the Permanent Fund Dividend to income. In the state-only Maryland cases, PolicyEngine includes a county income tax in the SALT deduction.
* **Philadelphia ($11).** The model uses the 3.735% resident rate in effect from July 1, 2026; PolicyEngine applies 3.74% to the whole year.
* **Small rounding and indexing differences** of under $150 in North Dakota, California, Missouri and Arkansas.
