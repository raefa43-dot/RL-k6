import unittest

import numpy as np

from engines.forecast_evaluation import calculate_forecast_metrics


class ForecastEvaluationTests(unittest.TestCase):
    def test_calculates_classification_and_calibration_metrics(self):
        report = calculate_forecast_metrics(
            ["DOWN", "UP"],
            ["DOWN", "DOWN", "UP", "UP"],
            [[0.9, 0.1], [0.4, 0.6], [0.2, 0.8], [0.3, 0.7]],
            calibration_bins=5,
        )
        self.assertEqual(report["rows"], 4)
        self.assertEqual(report["accuracy"], 0.75)
        self.assertEqual(report["balanced_accuracy"], 0.75)
        # DOWN precision=1.0; UP precision=2/3 for this confusion matrix.
        self.assertAlmostEqual(report["macro_precision"], 5 / 6)
        self.assertAlmostEqual(report["macro_recall"], 0.75)
        self.assertAlmostEqual(report["macro_f1"], 11 / 15)
        self.assertAlmostEqual(report["log_loss"], -np.log(0.9 * 0.4 * 0.8 * 0.7) / 4)
        self.assertEqual(report["per_class"]["DOWN"]["support"], 2)
        self.assertEqual(report["per_class"]["UP"]["support"], 2)
        self.assertEqual(report["confusion_matrix"], [[1, 1], [0, 2]])
        self.assertEqual(report["calibration"]["method"], "top_label_equal_width")
        self.assertEqual(sum(item["count"] for item in report["calibration"]["bins"]), 4)
        self.assertGreaterEqual(report["expected_calibration_error"], 0.0)
        self.assertLessEqual(report["expected_calibration_error"], 1.0)

    def test_zero_division_and_absent_class_are_reported_as_zero(self):
        report = calculate_forecast_metrics(
            ["A", "B", "C"], ["A", "A"], [[0.8, 0.1, 0.1], [0.7, 0.2, 0.1]]
        )
        self.assertEqual(report["per_class"]["B"]["precision"], 0.0)
        self.assertEqual(report["per_class"]["B"]["recall"], 0.0)
        self.assertEqual(report["per_class"]["C"]["support"], 0)
        self.assertAlmostEqual(report["balanced_accuracy"], 1 / 3)

    def test_rejects_invalid_classes_targets_and_calibration_bins(self):
        cases = [
            ([], ["A"], [[1.0]], 10),
            (["A", "A"], ["A"], [[1.0, 0.0]], 10),
            (["A", "B"], ["C"], [[0.5, 0.5]], 10),
            (["A", "B"], [], [], 10),
            (["A", "B"], ["A"], [[1.0, 0.0]], 1),
        ]
        for classes, targets, probabilities, bins in cases:
            with self.subTest(classes=classes, targets=targets, bins=bins), self.assertRaises(ValueError):
                calculate_forecast_metrics(classes, targets, probabilities, bins)

    def test_rejects_malformed_or_invalid_probability_matrices(self):
        invalid = [
            [[0.5, 0.4]],
            [[float("nan"), float("nan")]],
            [[-0.1, 1.1]],
            [[0.2, 0.2]],
            [[0.5]],
        ]
        for probabilities in invalid:
            with self.subTest(probabilities=probabilities), self.assertRaises(ValueError):
                calculate_forecast_metrics(["A", "B"], ["A"], probabilities)

    def test_perfect_predictions_have_zero_calibration_error(self):
        report = calculate_forecast_metrics(["A", "B"], ["A", "B"], [[1.0, 0.0], [0.0, 1.0]])
        self.assertEqual(report["accuracy"], 1.0)
        self.assertEqual(report["expected_calibration_error"], 0.0)
        self.assertEqual(report["brier_score"], 0.0)


if __name__ == "__main__":
    unittest.main()
