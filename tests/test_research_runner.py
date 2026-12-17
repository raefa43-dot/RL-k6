import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engines import run_research


class ResearchRunnerTests(unittest.TestCase):
    def test_json_safe_converts_non_finite_and_numpy_values(self):
        import numpy as np

        value = {
            "finite": np.float64(1.25),
            "count": np.int64(3),
            "infinite": math.inf,
            "nested": [np.float32(2.5), float("nan")],
        }
        self.assertEqual(
            run_research._json_safe(value),
            {
                "finite": 1.25,
                "count": 3,
                "infinite": None,
                "nested": [2.5, None],
            },
        )

    def test_run_research_writes_json_and_keeps_trading_disabled(self):
        fake_result = {
            "timeframe": "15m",
            "status": "ok",
            "engines": {
                name: {"status": "ok"}
                for name in (
                    "forecast_dataset",
                    "data_splitter",
                    "model_trainer",
                    "backtester",
                    "performance_report",
                    "timeframe_sync",
                )
            },
            "forecasts": [],
            "backtests": [],
            "synchronization": [],
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "research_snapshot.json"
            with patch.object(run_research, "_run_timeframe", return_value=fake_result):
                payload = run_research.run_research(
                    symbols=["BTC/USDT"],
                    timeframes=["15m"],
                    output_path=output,
                )

            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "ok")
            self.assertFalse(saved["live_orders"])
            self.assertFalse(saved["paper_trading"])
            self.assertEqual(saved["engine_summary"]["model_trainer"]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
