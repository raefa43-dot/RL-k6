import unittest
from engines.portfolio_risk import assess_portfolio_risk


def position(symbol, notional=100.0, risk=5.0):
    return {"symbol": symbol, "position_notional": notional, "planned_stop_risk": risk}


class PortfolioRiskTests(unittest.TestCase):
    def test_aggregates_risk_across_concurrent_positions(self):
        result = assess_portfolio_risk([position("ETH/USDT", risk=8.0)],
            open_positions=[position("BTC/USDT", risk=13.0)], equity=1000.0,
            max_portfolio_risk_percent=2.0)
        self.assertEqual(result["accepted"], [])
        self.assertEqual(result["rejected"][0]["reasons"], ["max_portfolio_risk"])
        self.assertAlmostEqual(result["planned_risk"], 13.0)

    def test_admits_candidates_until_portfolio_risk_limit(self):
        result = assess_portfolio_risk([position("ETH/USDT", risk=8.0), position("SOL/USDT", risk=5.0)],
            open_positions=[position("BTC/USDT", risk=5.0)], equity=1000.0,
            max_portfolio_risk_percent=2.0)
        self.assertEqual([p["symbol"] for p in result["accepted"]], ["ETH/USDT"])
        self.assertEqual(result["rejected"][0]["reasons"], ["max_portfolio_risk"])
        self.assertAlmostEqual(result["planned_risk"], 13.0)

    def test_rejects_duplicate_symbols_against_open_positions(self):
        result = assess_portfolio_risk([position("btc/usdt")], open_positions=[position("BTC/USDT")])
        self.assertEqual(result["rejected"][0]["reasons"], ["duplicate_symbol"])

    def test_rejects_duplicate_symbols_between_candidates(self):
        result = assess_portfolio_risk([position("ETH/USDT"), position("eth/usdt", risk=1.0)])
        self.assertEqual(len(result["accepted"]), 1)
        self.assertEqual(result["rejected"][0]["reasons"], ["duplicate_symbol"])

    def test_enforces_open_position_count(self):
        result = assess_portfolio_risk([position("SOL/USDT")],
            open_positions=[position("BTC/USDT"), position("ETH/USDT")], max_open_positions=2)
        self.assertEqual(result["rejected"][0]["reasons"], ["max_open_positions"])

    def test_enforces_per_position_notional_cap(self):
        result = assess_portfolio_risk([position("ETH/USDT", notional=1000.01, risk=1.0)],
            equity=1000.0, max_position_percent=100.0)
        self.assertEqual(result["rejected"][0]["reasons"], ["position_notional_limit"])

    def test_rejects_duplicate_existing_positions_as_ambiguous(self):
        with self.assertRaisesRegex(ValueError, "double-count"):
            assess_portfolio_risk([], open_positions=[position("BTC/USDT"), position("btc/usdt")])

    def test_validates_non_finite_and_invalid_limits(self):
        for kwargs in ({"equity": float("nan")}, {"max_portfolio_risk_percent": 0},
            {"max_position_percent": 101}, {"max_open_positions": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises((TypeError, ValueError)):
                assess_portfolio_risk([], **kwargs)


if __name__ == "__main__":
    unittest.main()
