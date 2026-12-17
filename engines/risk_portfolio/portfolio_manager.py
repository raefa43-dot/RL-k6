"""Research portfolio state and rebalance sizing; deliberately no order routing."""
import math
from .exposure import calculate_exposure
from .position_sizing import calculate_position_size

class PortfolioManager:
    def __init__(self, equity, max_positions=5, max_symbol_fraction=0.25):
        if isinstance(equity, bool) or not isinstance(equity, (int, float)) or not math.isfinite(equity) or equity <= 0:
            raise ValueError("equity must be finite and positive")
        if isinstance(max_positions, bool) or not isinstance(max_positions, int) or max_positions < 1:
            raise ValueError("max_positions must be a positive integer")
        if isinstance(max_symbol_fraction, bool) or not isinstance(max_symbol_fraction, (int, float)) or not math.isfinite(max_symbol_fraction) or not 0 < max_symbol_fraction <= 1:
            raise ValueError("max_symbol_fraction must be finite and in (0,1]")
        self.equity = float(equity)
        self.max_positions = max_positions
        self.max_symbol_fraction = float(max_symbol_fraction)
        self.positions = {}

    def set_position(self, symbol, quantity):
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if isinstance(quantity, bool) or not isinstance(quantity, (int, float)) or not math.isfinite(quantity):
            raise ValueError("quantity must be finite and numeric")
        if quantity == 0:
            self.positions.pop(symbol, None)
            return
        if symbol not in self.positions and len(self.positions) >= self.max_positions:
            raise ValueError("maximum open positions reached")
        self.positions[symbol] = float(quantity)

    def snapshot(self, mark_prices):
        positions = [{"symbol": symbol, "quantity": quantity} for symbol, quantity in self.positions.items()]
        exposure = calculate_exposure(positions, mark_prices)
        over_limit = [row["symbol"] for row in exposure["positions"]
                      if abs(row["market_value"]) > self.equity * self.max_symbol_fraction]
        return {"equity": self.equity, "positions": positions, "exposure": exposure,
                "symbol_limit_breaches": over_limit, "within_symbol_limits": not over_limit,
                "live_orders": False}

    def target_quantity(self, symbol, entry_price, stop_price, risk_fraction):
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        sizing = calculate_position_size(self.equity, entry_price, stop_price, risk_fraction,
                                         max_notional=self.equity * self.max_symbol_fraction)
        return {"symbol": symbol, **sizing, "live_orders": False}
