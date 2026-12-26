"""FinSight: offline financial calculations and CSV reporting."""
import argparse
import csv
import math
import statistics
from pathlib import Path

SAMPLE = Path(__file__).resolve().parent / "synthetic"


def number(x):
    value = float(x)
    if not math.isfinite(value):
        raise ValueError("Expected a finite number")
    return value


def positive(x):
    value = number(x)
    if value <= 0:
        raise ValueError("Expected a positive number")
    return value


def ratios(row, previous=None):
    d = {k: number(v) for k, v in row.items() if k not in ("company", "dataset")}
    if not math.isclose(d["total_assets"], d["total_liabilities"] + d["equity"]):
        raise ValueError("Unbalanced statement")
    sales = positive(d["revenue"])
    earnings = d["net_income"]
    eps = earnings * 100000 / positive(d["shares_outstanding"])
    result = {
        "gross_margin_pct": 100 * (sales - d["cogs"]) / sales,
        "operating_margin_pct": 100 * d["ebit"] / sales,
        "net_margin_pct": 100 * earnings / sales,
        "current_x": d["current_assets"] / positive(d["current_liabilities"]),
        "quick_x": (d["current_assets"] - d["inventory"]) / d["current_liabilities"],
        "debt_equity_x": d["total_debt"] / positive(d["equity"]),
        "coverage_x": d["ebit"] / positive(d["interest_expense"]),
        "roe_pct": 100 * earnings / d["equity"],
        "roa_pct": 100 * earnings / positive(d["total_assets"]),
        "eps_inr": eps,
        "pe_x": d["share_price_inr"] / eps if eps > 0 else None,
    }
    if previous is not None:
        result["sales_growth_pct"] = 100 * (sales / positive(previous) - 1)
    return result


def npv(rate, flows):
    factor = positive(1 + number(rate))
    values = list(map(number, flows))
    if not values:
        raise ValueError("Missing cash flows")
    total = 0.0
    for value in reversed(values):
        total = value + total / factor
    return number(total)


def irr(flows):
    """Bisect the unique root for an outlay followed by receipts."""
    values = list(map(number, flows))
    if (not values or values[0] >= 0 or not any(v > 0 for v in values)
            or any(v < 0 for v in values[1:])):
        raise ValueError("IRR requires an initial outlay and nonnegative receipts")
    lo, hi = -1.0, 1.0
    while npv(hi, values) > 0:
        hi = number(2 * hi)
    for _ in range(120):
        mid = (lo + hi) / 2
        if mid <= -1:
            raise ValueError("IRR too close to -100%")
        residual = npv(mid, values)
        if residual == 0:
            return mid
        if residual > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def dcf(flows, wacc, growth, debt, cash, shares):
    values = list(map(number, flows))
    w, g = number(wacc), number(growth)
    if not values or not w > g > -1:
        raise ValueError("Require forecasts and WACC > growth > -100%")
    terminal = values[-1] * (1 + g) / (w - g)
    pv = terminal / (1 + w) ** len(values)
    explicit = npv(w, [0] + values)
    enterprise = explicit + pv
    net = number(debt) - number(cash)
    equity = enterprise - net
    return dict(forecast_pv_lakh=explicit, terminal_lakh=terminal,
                terminal_pv_lakh=pv, enterprise_lakh=enterprise,
                net_debt_lakh=net, equity_lakh=equity,
                per_share_inr=equity * 100000 / positive(shares))


def portfolio(rows):
    positions = {}
    for row in rows:
        key = row["asset_id"]
        q = positive(row["quantity"])
        cost = q * positive(row["purchase_price_inr"])
        value = q * number(row["current_price_inr"])
        if value < 0 or key in positions or key == "TOTAL":
            raise ValueError("Invalid price or duplicate/reserved asset")
        positions[key] = (cost, value)
    invested = positive(sum(c for c, v in positions.values()))
    market = positive(sum(v for c, v in positions.values()))
    positions["TOTAL"] = invested, market
    return {key: dict(cost_inr=c, value_inr=v, profit_inr=v-c,
                      cost_weight_pct=100*c/invested, weight_pct=100*v/market,
                      return_pct=100*(v-c)/c)
            for key, (c, v) in positions.items()}


def weighted_return(weights, returns):
    if (weights.keys() != returns.keys() or any(number(x) < 0 for x in weights.values())
            or not math.isclose(sum(weights.values()), 1)):
        raise ValueError("Match assets and use nonnegative weights summing to one")
    return sum(w * number(returns[k]) for k, w in weights.items())


def read(folder, name):
    with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or any(None in r or any(not x or not x.strip() for x in r.values())
                       for r in rows):
        raise ValueError("Missing or malformed rows in " + name)
    return rows


def ordered(rows, field, start):
    rows = sorted(rows, key=lambda r: int(r[field]))
    if any(int(r[field]) != i for i, r in enumerate(rows, start)):
        raise ValueError("Expected consecutive periods from " + str(start))
    return rows


def analyze(folder=SAMPLE):
    results = {}

    def add(section, item, metrics):
        for metric, value in metrics.items():
            key = section, str(item), metric
            if key in results:
                raise ValueError("Duplicate report entry " + str(key))
            results[key] = None if value is None else number(value)

    statements = read(folder, "financial_statements")
    forecast = ordered(read(folder, "dcf_forecast"), "forecast_year", 1)
    if len({r["company"] for r in statements + forecast}) != 1:
        raise ValueError("Use one company per folder")
    previous = None
    for r in ordered(statements, "year", min(int(r["year"]) for r in statements)):
        add("ratios", r["year"], ratios(r, previous))
        previous = r["revenue"]
    assumptions = read(folder, "dcf_assumptions")
    a = {r["parameter"]: number(r["value"]) for r in assumptions}
    if len(a) != len(assumptions):
        raise ValueError("Duplicate assumption")
    add("dcf", forecast[0]["company"], dcf(
        [r["fcff_inr_lakhs"] for r in forecast], a["WACC"], a["Terminal_Growth_Rate"],
        a["Total_Debt"], a["Cash"], a["Shares_Outstanding"]))
    projects = {}
    for r in read(folder, "investment_cashflows"):
        projects.setdefault(r["project"], []).append(r)
    for name, rows in projects.items():
        rates = {number(r["discount_rate"]) for r in rows}
        if len(rates) != 1:
            raise ValueError("Use one rate per project")
        flows = [r["cash_flow_inr"] for r in ordered(rows, "year", 0)]
        add("project", name, dict(npv_inr=npv(rates.pop(), flows), irr_pct=100*irr(flows)))
    for asset, metrics in portfolio(read(folder, "portfolio_holdings")).items():
        add("holdings", asset, metrics)
    rows = read(folder, "weights")
    weights = {r["asset_id"]: number(r["weight"]) for r in rows}
    if len(weights) != len(rows):
        raise ValueError("Duplicate weight")
    monthly = []
    for r in read(folder, "monthly_returns"):
        month = r.pop("month")
        r.pop("dataset", None)
        monthly.append(100 * weighted_return(weights, r))
        add("monthly", month, dict(return_pct=monthly[-1]))
    add("monthly", "summary", dict(mean_pct=statistics.mean(monthly),
                                    sample_sd_pct=statistics.stdev(monthly)))
    return results


def safe_label(label):
    return "'" + label if label.lstrip().startswith(("=", "+", "-", "@")) else label


def export(results, path):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["section", "item", "metric", "value", "unit"])
        for (section, item, metric), value in results.items():
            name, unit = metric.rsplit("_", 1)
            writer.writerow([section, safe_label(item), name,
                             "" if value is None else round(value, 8), unit])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=SAMPLE)
    parser.add_argument("--out", type=Path, default=Path("report.csv"))
    args = parser.parse_args()
    try:
        if args.out.resolve().parent == args.data.resolve():
            raise ValueError("Save the report outside the input directory")
        results = analyze(args.data)
        export(results, args.out)
    except (ArithmeticError, ValueError, KeyError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    print(f"Wrote {len(results)} metrics to {args.out}")


if __name__ == "__main__":
    main()
