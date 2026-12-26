import json
import math
import unittest

from engines.performance_report import calculate_performance_report


class PerformanceReportTests(unittest.TestCase):
    def test_calculates_trade_statistics(self):
        report = calculate_performance_report([
            {"pnl": 10}, {"pnl": -4}, {"pnl": -6}, {"pnl": 8}, {"pnl": -2},
        ])
        self.assertEqual(report["profit_factor"], 18 / 12)
        self.assertAlmostEqual(report["expectancy_per_trade"], 1.2)
        self.assertEqual(report["max_consecutive_losses"], 2)
        self.assertEqual(report["trades_count"], 5)
        self.assertEqual(report["wins"], 2)
        self.assertEqual(report["losses"], 3)
        self.assertAlmostEqual(report["win_rate_pct"], 40.0)
        self.assertAlmostEqual(report["net_profit"], 6.0)

    def test_zero_losses_uses_json_safe_null_profit_factor(self):
        report = calculate_performance_report([{"pnl": 2}, {"pnl": 0}])
        self.assertIsNone(report["profit_factor"])
        self.assertEqual(report["profit_factor_status"], "no_losses")
        self.assertEqual(report["max_consecutive_losses"], 0)
        json.dumps(report, allow_nan=False)

    def test_empty_input(self):
        report = calculate_performance_report([])
        self.assertEqual(report["trades_count"], 0)
        self.assertEqual(report["profit_factor"], None)
        self.assertEqual(report["expectancy_per_trade"], 0.0)
        self.assertEqual(report["max_consecutive_losses"], 0)
        json.dumps(report, allow_nan=False)

    def test_rejects_non_finite_or_boolean_pnl(self):
        for pnl in (float("nan"), float("inf"), float("-inf"), True, "1"):
            with self.subTest(pnl=pnl), self.assertRaises(ValueError):
                calculate_performance_report([{"pnl": pnl}])

    def test_rejects_aggregate_overflow_instead_of_emitting_invalid_json(self):
        with self.assertRaisesRegex(ValueError, "gross_profit"):
            calculate_performance_report([{"pnl": 1e308}, {"pnl": 1e308}])


if __name__ == "__main__":
    unittest.main()
