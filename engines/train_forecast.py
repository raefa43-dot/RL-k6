"""Train a per-timeframe RL-K6 probabilistic forecast model from stored candles."""

import argparse
import json

from config.settings import FORECAST_HORIZON, PROJECT_ROOT, TIMEFRAMES
from engines.data_splitter import split_forecast_dataset
from engines.forecast_dataset import build_forecast_dataset
from engines.model_trainer import train_model


def train_timeframe(timeframe):
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    dataset = build_forecast_dataset(timeframe)
    split = split_forecast_dataset(
        dataset,
        horizon=FORECAST_HORIZON,
    )
    model_path = (
        PROJECT_ROOT / "storage" / "models"
        / f"forecast_model_{timeframe}.pkl"
    )
    report_path = (
        PROJECT_ROOT / "reports"
        / f"forecast_model_{timeframe}.json"
    )
    return train_model(
        split,
        model_path=model_path,
        report_path=report_path,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Train the RL-K6 forecast model for one timeframe."
    )
    parser.add_argument(
        "--timeframe",
        required=True,
        choices=TIMEFRAMES,
        help="Candle timeframe used to build and train the model.",
    )
    args = parser.parse_args()
    result = train_timeframe(args.timeframe)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
