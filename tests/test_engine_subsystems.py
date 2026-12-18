import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from engines.model_management.versioning import next_version, parse_version
from engines.model_management.validation import validate_model_report
from engines.model_management.retraining import should_retrain
from engines.strategy_engine.registry import StrategyRegistry
from engines.strategy_engine.entry_rules import combine_entry_rules
from engines.strategy_engine.exit_rules import evaluate_exit_rules
from engines.strategy_engine.optimizer import parameter_grid
from engines.risk_portfolio.position_sizing import calculate_position_size
from engines.risk_portfolio.exposure import calculate_exposure
from engines.risk_portfolio.drawdown import assess_drawdown
from engines.risk_portfolio.risk_manager import RiskManager
from engines.news_sentiment.normalizer import normalize_headlines
from engines.news_sentiment.sentiment import score_headline
from engines.news_sentiment.event_impact import classify_event
from engines.optimization.walk_forward import walk_forward_splits
from engines.optimization.search import evaluate_parameter_grid
from engines.monitoring.health import health_snapshot
from engines.monitoring.data_quality import inspect_ohlcv
from engines.monitoring.alerts import AlertManager
from engines.gpu_compute.backend import detect_backend
from engines.gpu_compute.batching import iter_batches
from engines.research.experiments import ExperimentTracker
from engines.research.comparison import rank_experiments

class ModelManagementTests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(next_version("1.2.9"), "1.2.10")
        self.assertEqual(next_version("1.2.9", "minor"), "1.3.0")
        with self.assertRaises(ValueError): parse_version("v1.2")

    def test_validation_requires_oos_metrics(self):
        report={"test_metrics":{"rows":50,"accuracy":.7,"balanced_accuracy":.6,"macro_f1":.6,"log_loss":.8,"brier_score":.4}}
        self.assertTrue(validate_model_report(report)["approved"])
        with self.assertRaises(ValueError): validate_model_report({"training_metrics":report["test_metrics"]})

    def test_retraining_policy(self):
        decision=should_retrain({"accuracy":.6,"log_loss":1.3},{"accuracy":.7,"log_loss":1.0})
        self.assertTrue(decision["retrain"])

class StrategyTests(unittest.TestCase):
    def test_registry_and_votes(self):
        registry=StrategyRegistry(); registry.register("positive",lambda frame: frame.close.gt(0))
        frame=pd.DataFrame({"close":[1,-1,2]})
        self.assertEqual(registry.evaluate("positive",frame).tolist(),[True,False,True])
        result=combine_entry_rules(frame,[lambda x:x.close.gt(0),lambda x:x.close.gt(1)],2)
        self.assertEqual(result.tolist(),[False,False,True])

    def test_exit_and_parameter_grid(self):
        frame=pd.DataFrame({"entry_price":[100,100],"close":[94,108],"holding_bars":[1,2]})
        self.assertEqual(evaluate_exit_rules(frame,stop_loss_pct=5,take_profit_pct=7).tolist(),[True,True])
        self.assertEqual(len(parameter_grid({"a":[1,2],"b":[3,4]})),4)
        with self.assertRaises(ValueError): parameter_grid({"a":range(100)},max_combinations=2)

class RiskTests(unittest.TestCase):
    def test_position_and_exposure(self):
        sizing=calculate_position_size(1000,100,95,.01)
        self.assertAlmostEqual(sizing["risk_amount"],10)
        exposure=calculate_exposure([{"symbol":"X","quantity":2}],{"X":50})
        self.assertEqual(exposure["gross_exposure"],100)

    def test_drawdown_and_gate(self):
        self.assertTrue(assess_drawdown([100,90,80],15)["breached"])
        manager=RiskManager(max_gross_exposure_fraction=2)
        result=manager.evaluate(1000,100,95,[],{},[1000,1000])
        self.assertTrue(result["approved"])
        self.assertFalse(result["live_orders"])

class NewsTests(unittest.TestCase):
    def test_normalize_and_score(self):
        items=normalize_headlines([{"title":"Bitcoin bullish growth","url":"https://example.com/a"},{"title":"bad","url":"http://example.com"}])
        self.assertEqual(len(items),1)
        self.assertEqual(score_headline(items[0]["title"])["label"],"positive")
        self.assertFalse(classify_event("routine market update")["risk_flag"])
        self.assertTrue(classify_event("exchange hack exploit")["risk_flag"])

class OptimizationTests(unittest.TestCase):
    def test_walk_forward_and_search(self):
        splits=walk_forward_splits(100,50,20,10,10)
        self.assertEqual(splits[0],{"train":(0,50),"validation":(50,70),"test":(70,80)})
        result=evaluate_parameter_grid({"x":[1,2]},lambda p:{"score":p["x"]})
        self.assertEqual(result["best"]["parameters"],{"x":2})

class MonitoringTests(unittest.TestCase):
    def test_health_alerts(self):
        self.assertEqual(health_snapshot({"ok":lambda:True})["status"],"ok")
        alerts=AlertManager(); alerts.raise_alert("data","warning","stale")
        self.assertEqual(len(alerts.active()),1); self.assertTrue(alerts.resolve("data"))

    def test_ohlcv_quality(self):
        frame=pd.DataFrame({"timestamp":[1,2],"open":[10,11],"high":[12,13],"low":[9,10],"close":[11,12],"volume":[1,2]})
        self.assertTrue(inspect_ohlcv(frame)["acceptable"])

class ComputeResearchTests(unittest.TestCase):
    def test_batches_backend(self):
        self.assertEqual(list(iter_batches([1,2,3],2)),[[1,2],[3]])
        self.assertIn(detect_backend()["backend"],["numpy","cupy","torch"])

    def test_experiment_ledger(self):
        with tempfile.TemporaryDirectory() as directory:
            tracker=ExperimentTracker(Path(directory)/"experiments.jsonl")
            tracker.log("trial",{"x":1},{"accuracy":.5})
            rows=tracker.read()
            self.assertEqual(len(rows),1)
            self.assertEqual(rank_experiments(rows,"accuracy")[0]["value"],.5)


class ExtendedSubsystemTests(unittest.TestCase):
    def test_portfolio_manager_caps_positions_and_returns_snapshot(self):
        from engines.risk_portfolio.portfolio_manager import PortfolioManager
        portfolio=PortfolioManager(1000,max_positions=1,max_symbol_fraction=.2)
        portfolio.set_position("BTC/USDT",.01)
        self.assertEqual(portfolio.snapshot({"BTC/USDT":50000})["exposure"]["gross_exposure"],500)
        with self.assertRaises(ValueError): portfolio.set_position("ETH/USDT",1)
        self.assertFalse(portfolio.target_quantity("ETH/USDT",100,95,.01)["live_orders"])

    def test_news_parser_and_filter(self):
        from engines.news_sentiment.news_engine import parse_rss
        from engines.news_sentiment.news_filter import filter_news
        rss='<rss><channel><item><title>Exchange hack exploit</title><link>https://example.com/story</link></item></channel></rss>'
        parsed=parse_rss(rss,"test")
        self.assertEqual(len(parsed),1)
        self.assertEqual(filter_news(parsed)[0]["research_filter"],"hold_for_review")

    def test_optimization_engine_runs_chronological_windows(self):
        from engines.optimization.optimization_engine import evaluate_walk_forward
        result=evaluate_walk_forward(list(range(100)),lambda train,val,test:{"score":len(test)},50,20,10,10)
        self.assertEqual(len(result["windows"]),3)
        self.assertEqual(result["evaluation"],"chronological_walk_forward")

    def test_monitoring_facades(self):
        from engines.monitoring.data_monitor import check_market_data
        from engines.monitoring.model_monitor import monitor_forecast_quality
        from engines.monitoring.performance_monitor import summarize_equity
        frame=pd.DataFrame({"timestamp":[1,2],"open":[10,11],"high":[12,13],"low":[9,10],"close":[11,12],"volume":[1,2]})
        self.assertEqual(check_market_data(frame)["status"],"ok")
        self.assertEqual(monitor_forecast_quality({"accuracy":.7,"log_loss":.8},{"accuracy":.7,"log_loss":.8})["status"],"stable")
        self.assertEqual(summarize_equity([100,110,105])["observations"],3)

    def test_gpu_matrix_compute_cpu_fallback_matches_numpy(self):
        import numpy as np
        from engines.gpu_compute.gpu_manager import GPUManager
        manager = GPUManager({"backend": "numpy", "available": False, "device_count": 0})
        left = np.array([[1.0, 2.0], [3.0, 4.0]])
        right = np.array([[5.0], [6.0]])
        result, info = manager.multiply(left, right)
        np.testing.assert_allclose(result, np.matmul(left, right))
        self.assertEqual(info, {"backend": "numpy", "accelerated": False})

    def test_gpu_matrix_compute_rejects_invalid_shapes_and_nonfinite(self):
        import numpy as np
        from engines.gpu_compute.backend import matrix_multiply
        cpu = {"backend": "numpy", "available": False}
        with self.assertRaisesRegex(ValueError, "dimensions"):
            matrix_multiply([[1, 2]], [[1, 2]], backend=cpu)
        with self.assertRaisesRegex(ValueError, "finite"):
            matrix_multiply([[float("inf")]], [[1]], backend=cpu)

    def test_gpu_manager_cpu_fallback(self):
        from engines.gpu_compute.gpu_manager import GPUManager
        manager=GPUManager()
        self.assertEqual(manager.map_batches([1,2,3],2,lambda batch:sum(batch)),[3,3])



class HardeningRegressionTests(unittest.TestCase):
    def test_risk_inputs_reject_nan_infinity_and_booleans(self):
        for value in (float("nan"), float("inf"), True):
            with self.assertRaises((TypeError, ValueError)):
                calculate_position_size(1000, value, 95, .01)
        with self.assertRaises(ValueError):
            RiskManager(max_risk_fraction=float("nan"))

    def test_exposure_rejects_duplicate_symbols_and_bad_prices(self):
        with self.assertRaises(ValueError):
            calculate_exposure([{"symbol": "X", "quantity": 1}, {"symbol": "X", "quantity": 2}], {"X": 10})
        with self.assertRaises(ValueError):
            calculate_exposure([{"symbol": "X", "quantity": 1}], {"X": float("inf")})

    def test_portfolio_reports_symbol_cap_breach(self):
        from engines.risk_portfolio.portfolio_manager import PortfolioManager
        portfolio = PortfolioManager(1000, max_symbol_fraction=.2)
        portfolio.set_position("X", 3)
        snapshot = portfolio.snapshot({"X": 100})
        self.assertFalse(snapshot["within_symbol_limits"])
        self.assertEqual(snapshot["symbol_limit_breaches"], ["X"])

    def test_ohlcv_rejects_negative_volume_nonfinite_and_empty(self):
        valid = {"timestamp": [1, 2], "open": [10, 11], "high": [12, 13],
                 "low": [9, 10], "close": [11, 12], "volume": [1, 2]}
        frame = pd.DataFrame(valid)
        frame.loc[1, "volume"] = -1
        report = inspect_ohlcv(frame)
        self.assertFalse(report["acceptable"])
        self.assertEqual(report["negative_volume_rows"], 1)
        frame = pd.DataFrame(valid)
        frame["close"] = frame["close"].astype(float)
        frame.loc[1, "close"] = float("inf")
        self.assertFalse(inspect_ohlcv(frame)["acceptable"])
        self.assertFalse(inspect_ohlcv(pd.DataFrame(columns=list(valid)))["acceptable"])

    def test_model_report_thresholds_and_metric_bounds(self):
        report = {"test_metrics": {"rows": 40, "accuracy": .7, "balanced_accuracy": .6,
                  "macro_f1": .6, "log_loss": .8, "brier_score": .4}}
        self.assertTrue(validate_model_report(report)["approved"])
        invalid = {"test_metrics": {**report["test_metrics"], "accuracy": 1.2}}
        with self.assertRaises(ValueError):
            validate_model_report(invalid)
        with self.assertRaises(ValueError):
            validate_model_report(report, max_brier=float("nan"))

    def test_retraining_handles_zero_baseline_loss_and_bad_thresholds(self):
        decision = should_retrain({"accuracy": .8, "log_loss": .1},
                                  {"accuracy": .8, "log_loss": 0.0})
        self.assertTrue(decision["retrain"])
        with self.assertRaises(ValueError):
            should_retrain({"accuracy": .8, "log_loss": .1},
                           {"accuracy": .8, "log_loss": 0.0}, max_log_loss_ratio=float("nan"))

    def test_registry_validates_metadata_and_artifact_reference(self):
        from engines.model_management.registry import ModelRegistry
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact = root / "model.bin"
            artifact.write_bytes(b"model-artifact")
            registry = ModelRegistry(root / "registry")
            with self.assertRaises(ValueError):
                registry.register("safe", artifact, {"score": float("nan")})
            record = registry.register("safe", artifact, {"score": .9})
            self.assertEqual(registry.get("safe")["sha256"], record["sha256"])
            index = root / "registry" / "registry.json"
            stored = json.loads(index.read_text("utf-8"))
            stored["safe"]["artifact"] = "../outside.pkl"
            index.write_text(json.dumps(stored), encoding="utf-8")
            with self.assertRaises(ValueError):
                registry.get("safe")


class AuditRegressionTests(unittest.TestCase):
    def test_entry_rules_reject_non_boolean_votes(self):
        frame = pd.DataFrame({"close": [1, 2]})
        with self.assertRaisesRegex(ValueError, "boolean or missing"):
            combine_entry_rules(frame, [lambda data: pd.Series(["False", "True"], index=data.index)])

    def test_exit_rules_reject_non_finite_inputs(self):
        frame = pd.DataFrame({
            "entry_price": [100.0], "close": [101.0], "holding_bars": [1]
        })
        invalid = frame.copy()
        invalid.loc[0, "close"] = float("inf")
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            evaluate_exit_rules(invalid, stop_loss_pct=5)
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            evaluate_exit_rules(frame, take_profit_pct=float("inf"))
        invalid = frame.copy()
        invalid["holding_bars"] = invalid["holding_bars"].astype(float)
        invalid.loc[0, "holding_bars"] = float("inf")
        with self.assertRaisesRegex(ValueError, "holding_bars"):
            evaluate_exit_rules(invalid, max_holding_bars=3)

    def test_data_quality_rejects_boolean_ohlcv_values(self):
        frame = pd.DataFrame({
            "timestamp": [True], "open": [10], "high": [12],
            "low": [9], "close": [11], "volume": [1],
        })
        self.assertFalse(inspect_ohlcv(frame)["acceptable"])

    def test_zero_baseline_retraining_result_is_json_safe(self):
        decision = should_retrain(
            {"accuracy": .8, "log_loss": .1},
            {"accuracy": .8, "log_loss": 0.0},
        )
        self.assertTrue(decision["retrain"])
        self.assertIsNone(decision["log_loss_ratio"])
        json.dumps(decision, allow_nan=False)

    def test_risk_manager_rejects_projected_exposure_overflow(self):
        manager = RiskManager(max_risk_fraction=.5, max_gross_exposure_fraction=10)
        with self.assertRaisesRegex(ValueError, "projected gross exposure"):
            manager.evaluate(
                1e308, 1e308, 5e307,
                [{"symbol": "X", "quantity": 1.6e308}],
                {"X": 1.0}, [1e308],
            )


if __name__ == "__main__":
    unittest.main()
