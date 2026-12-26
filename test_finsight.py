import csv
import tempfile
import unittest
from pathlib import Path

import finsight as f


class TestFinSight(unittest.TestCase):
    def test_reference_values(self):
        results = f.analyze()
        for row in f.read(f.SAMPLE, "expected_results"):
            key = row["section"], row["item"], row["metric"]
            with self.subTest(key=key):
                self.assertAlmostEqual(results[key], float(row["expected"]), delta=0.005)

    def test_npv_timing(self):
        self.assertEqual(f.npv(0, [-100, 60, 60]), 20)
        self.assertEqual(f.npv(.2, [-100]), -100)

    def test_irr_roots(self):
        for values in ([-10, 5], [-10, 0, 10], [-10, 60], [-100, 40, 50]):
            self.assertAlmostEqual(f.npv(f.irr(values), values), 0)

    def test_invalid_irr(self):
        for flows in ([], [-10, 0], [1, 2], [-100, 230, -132]):
            self.assertRaises(ValueError, f.irr, flows)

    def test_invalid_npv(self):
        for rate, flows in [(-1, [1]), (0, []), (0, [float("nan")])]:
            self.assertRaises(ValueError, f.npv, rate, flows)

    def test_perpetuity(self):
        self.assertAlmostEqual(f.dcf([10], .1, 0, 0, 0, 100000)["per_share_inr"], 100)

    def test_invalid_dcf(self):
        for growth in (.1, .2, -1):
            self.assertRaises(ValueError, f.dcf, [10], .1, growth, 0, 0, 1)
        self.assertRaises(ValueError, f.dcf, [10], .1, .02, 0, 0, 0)
        self.assertRaises(ValueError, f.dcf, [], .1, .02, 0, 0, 1)

    def test_statements(self):
        row = f.read(f.SAMPLE, "financial_statements")[0]
        for field in ("total_assets", "shares_outstanding", "current_liabilities"):
            self.assertRaises(ValueError, f.ratios, dict(row, **{field: 0}))
        self.assertIsNone(f.ratios(dict(row, net_income=-1))["pe_x"])

    def test_positions(self):
        rows = f.read(f.SAMPLE, "portfolio_holdings")
        positions = f.portfolio(rows)
        self.assertAlmostEqual(sum(positions[r["asset_id"]]["weight_pct"] for r in rows), 100)
        self.assertRaises(ValueError, f.portfolio, rows + rows)
        self.assertRaises(ValueError, f.portfolio, [dict(rows[0], quantity=-1)])

    def test_invalid_weights(self):
        for w in ({"a": .9}, {"b": 1}, {"a": -1, "b": 2}):
            self.assertRaises(ValueError, f.weighted_return, w, {"a": .1})

    def test_missing_period(self):
        self.assertRaises(ValueError, f.ordered, [{"year": 0}, {"year": 2}], "year", 0)

    def test_excel_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.csv"
            f.export({("project", "=1,2", "npv_inr"): -10}, path)
            self.assertTrue(path.read_bytes().startswith(bytes([239, 187, 191])))
            with path.open(encoding="utf-8-sig", newline="") as file:
                row = next(csv.DictReader(file))
            self.assertEqual(row["item"], "'=1,2")
            self.assertEqual(float(row["value"]), -10)
            self.assertEqual(row["unit"], "inr")
