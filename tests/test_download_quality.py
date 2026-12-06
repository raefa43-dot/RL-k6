import unittest

from data.download_quality import validate_download_quality


def valid_report():
    return {
        "input_rows": 100,
        "invalid_structure_rows": 0,
        "valid_rows": 100,
        "missing_intervals": 0,
        "duplicate_timestamps": 0,
        "invalid_numeric_rows": 0,
        "invalid_timestamp_rows": 0,
        "misaligned_timestamps": 0,
        "invalid_price_rows": 0,
    }


class DownloadQualityTests(unittest.TestCase):

    def test_accepts_clean_report(self):
        self.assertTrue(
            validate_download_quality(valid_report())
        )

    def test_rejects_missing_intervals(self):
        report = valid_report()
        report["missing_intervals"] = 1

        with self.assertRaisesRegex(ValueError, "missing_intervals"):
            validate_download_quality(report)

    def test_rejects_duplicate_timestamps(self):
        report = valid_report()
        report["duplicate_timestamps"] = 2

        with self.assertRaisesRegex(ValueError, "duplicate_timestamps"):
            validate_download_quality(report)

    def test_rejects_invalid_numeric_rows(self):
        report = valid_report()
        report["invalid_numeric_rows"] = 1

        with self.assertRaisesRegex(ValueError, "invalid_numeric_rows"):
            validate_download_quality(report)

    def test_rejects_invalid_timestamp_rows(self):
        report = valid_report()
        report["invalid_timestamp_rows"] = 1

        with self.assertRaisesRegex(ValueError, "invalid_timestamp_rows"):
            validate_download_quality(report)

    def test_rejects_misaligned_timestamps(self):
        report = valid_report()
        report["misaligned_timestamps"] = 1

        with self.assertRaisesRegex(ValueError, "misaligned_timestamps"):
            validate_download_quality(report)

    def test_rejects_invalid_price_rows(self):
        report = valid_report()
        report["invalid_price_rows"] = 1

        with self.assertRaisesRegex(ValueError, "invalid_price_rows"):
            validate_download_quality(report)

    def test_normal_download_does_not_require_complete_history(self):
        self.assertTrue(
            validate_download_quality(valid_report())
        )

    def test_historical_download_requires_completion(self):
        report = valid_report()
        report["download_complete"] = False

        with self.assertRaisesRegex(ValueError, "incomplete"):
            validate_download_quality(
                report,
                require_complete=True,
            )

    def test_accepts_complete_historical_download(self):
        report = valid_report()
        report["download_complete"] = True

        self.assertTrue(
            validate_download_quality(
                report,
                require_complete=True,
            )
        )

    def test_rejects_row_count_mismatch(self):
        report = valid_report()

        with self.assertRaisesRegex(ValueError, "Row count mismatch"):
            validate_download_quality(
                report,
                actual_rows=99,
            )

    def test_rejects_missing_quality_field(self):
        report = valid_report()
        del report["missing_intervals"]

        with self.assertRaisesRegex(ValueError, "Missing report field"):
            validate_download_quality(report)


    def test_rejects_invalid_structure_rows(self):
        report = valid_report()
        report["invalid_structure_rows"] = 1

        with self.assertRaisesRegex(ValueError, "invalid_structure_rows"):
            validate_download_quality(report)


if __name__ == "__main__":
    unittest.main()
