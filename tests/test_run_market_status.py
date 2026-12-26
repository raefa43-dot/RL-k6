import unittest

from data.run_market import _market_data_status


class MarketDataStatusTests(unittest.TestCase):
    def test_current_complete_data_is_healthy(self):
        self.assertEqual(_market_data_status({
            "status": "SUCCESS",
            "catch_up_complete": True,
            "freshness": {"status": "fresh"},
        }), "ok")

    def test_current_no_new_data_is_healthy(self):
        self.assertEqual(_market_data_status({
            "status": "NO_NEW_DATA",
            "catch_up_complete": True,
            "freshness": {"status": "fresh"},
        }), "ok")

    def test_stale_data_cannot_be_marked_healthy(self):
        self.assertEqual(_market_data_status({
            "status": "NO_NEW_DATA",
            "catch_up_complete": True,
            "freshness": {"status": "stale"},
        }), "stale")

    def test_unknown_or_future_freshness_is_not_healthy(self):
        for freshness in ("unknown", "future"):
            with self.subTest(freshness=freshness):
                self.assertEqual(_market_data_status({
                    "status": "SUCCESS",
                    "catch_up_complete": True,
                    "freshness": {"status": freshness},
                }), "stale")

    def test_incomplete_catchup_remains_in_progress(self):
        self.assertEqual(_market_data_status({
            "status": "PARTIAL",
            "catch_up_complete": False,
            "freshness": {"status": "stale"},
        }), "catching_up")

    def test_failed_update_is_not_healthy(self):
        self.assertEqual(_market_data_status({
            "status": "FAILED",
            "catch_up_complete": False,
            "freshness": {"status": "fresh"},
        }), "stale")


if __name__ == "__main__":
    unittest.main()
