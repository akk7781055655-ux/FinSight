# FinSight

Offline financial analysis in Python 3.9+ using only the standard library.
All names, prices, returns and accounts in synthetic/ are fictional test data.
They are unrelated to actual issuers or markets.

## Run

Extract into an empty repository root. From the directory containing finsight.py:

    python finsight.py
    python -m unittest -v

Use python3 if that is the command for Python 3 on your system. No installation,
network access, API key or spreadsheet application is required.

The first command writes report.csv in the current directory. An existing
output file is overwritten. To change inputs, copy synthetic/ to my_data/,
edit the CSVs, change dataset labels as appropriate and run:

    python finsight.py --data my_data --out analysis.csv

Keep the output outside the input folder. Use an existing output directory.
The tests always read the bundled samples. expected_results.csv is a reference
for tests only. Tests allow 0.005 absolute error for rounded reference values.

## Read the report

Open in Excel or use Data > From Text/CSV with UTF-8 and comma delimiter.
Keep item as text to preserve month labels. Each row has section, item, metric,
value and unit. Filter section to compare years, projects or assets.
pct means percentage points (7 means 7%, so use Number format), x means a
multiple, inr means rupees and lakh means 100,000 rupees. Results use up to
eight decimal places. The CSV contains values without formulas or styling.

Sample checks: 2026 EPS is INR 20.25. The DCF gives INR 125 per share.
Alpha has NPV INR 14,049.59 and IRR 20%. Beta has NPV INR -22,314.05
and IRR about -6.52%. Holdings gain INR 3,500 on INR 50,000.

## Input conventions and methods

Keep the supplied headers. Use plain numbers without currency symbols or
thousands separators. Rates and returns are decimals (0.10 means 10%).
Use one company per directory. Unit labels document fixed units and do
not trigger conversion. Check your source units before running.

* financial_statements.csv: consecutive years, monetary fields in INR lakhs
  except share price in INR and actual share counts. Margins use revenue.
  ROA and ROE use closing assets and equity. Quick assets exclude inventory.
  Coverage uses EBIT and debt/equity uses total debt. EPS converts lakhs to
  rupees. P/E is blank for nonpositive earnings. Growth starts in year two.
  Net income is supplied directly. The balance sheet must balance.
* dcf_forecast.csv and dcf_assumptions.csv: year-end FCFF in INR lakhs
  from year 1. Terminal value at year N equals FCFF_N times (1 + g)
  divided by (WACC - g). Discount both stages at WACC, subtract debt,
  add cash and convert to rupees before dividing by shares. WACC must
  exceed g and g must exceed -100%. Value is sensitive to both rates.
* investment_cashflows.csv: equal annual intervals starting at year 0
  with one discount rate per project. NPV includes the undiscounted outlay.
  IRR uses bisection and requires an initial negative flow followed by
  nonnegative flows with at least one receipt. No multiple-root selection.
* portfolio_holdings.csv: positive quantities and costs, nonnegative prices,
  unique asset IDs and positive total market value. Weights use cost or
  current value as labeled. Return is profit divided by invested cost.
  No dividends, trading costs, taxes or cash movements.
* weights.csv and monthly_returns.csv: independent fixed-weight scenario.
  Match asset IDs exactly. Use nonnegative weights totaling one and at least
  two distinct months. Each month assumes rebalancing to the target mix
  (40/40/20 in the sample). Summary shows arithmetic mean and sample
  standard deviation, both monthly. These returns do not reconstruct holdings.

## Python API

    from finsight import npv, irr, analyze
    flows = [-100000, 60000, 72000]
    print(npv(0.10, flows), irr(flows))  # INR and decimal rate
    print(analyze()[("holdings", "TOTAL", "return_pct")])  # 7.0

## Scope

For education and reproducible testing. Uses floating-point arithmetic,
not ledger rounding. No live feeds, irregular-date discounting, short sales
or investment recommendations. Use ordinary financial magnitudes. Invalid
inputs such as nonpositive ratio denominators stop the full report.
Review inputs yourself as validation does not audit accounting identities
beyond the balance sheet or verify the economic assumptions.
