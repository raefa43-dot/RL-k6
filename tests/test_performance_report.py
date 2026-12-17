import math
import unittest
from engines.performance_report import calculate_performance_report

class PerformanceReportTests(unittest.TestCase):
    def test_calculates_all_requested_statistics(self):
        report = calculate_performance_report([
            {"pnl": 10}, {"pnl": -4}, {"pnl": -6}, {"pnl": 8}, {"pnl": -2},
        ])
        self.assertEqual(report["profit_factor"], 18 / 12)
        self.assertAlmostEqual(report["expectancy_per_trade"], 1.2)
        self.assertEqual(report["max_consecutive_losses"], 2)
    def test_zero_losses_gives_infinite_profit_factor(self):
        report = calculate_performance_report([{"pnl": 2}, {"pnl": 0}])
        self.assertTrue(math.isinf(report["profit_factor"]))
        self.assertEqual(report["max_consecutive_losses"], 0)
    def test_empty_input(self):
        self.assertEqual(calculate_performance_report([]), {
            "profit_factor": 0.0, "expectancy_per_trade": 0.0,
            "max_consecutive_losses": 0,
        })

if __name__ == "__main__":
    unittest.main()
