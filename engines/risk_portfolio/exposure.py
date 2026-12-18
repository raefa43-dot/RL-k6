"""Portfolio gross/net exposure accounting with strict input validation."""
import math

def calculate_exposure(positions, mark_prices):
    if not isinstance(positions, (list, tuple)) or not isinstance(mark_prices, dict):
        raise TypeError("positions must be a list and mark_prices a mapping")
    gross = net = 0.0
    rows = []
    seen = set()
    for item in positions:
        if not isinstance(item, dict) or not {"symbol", "quantity"}.issubset(item):
            raise ValueError("each position requires symbol and quantity")
        symbol = item["symbol"]
        if not isinstance(symbol, str) or not symbol.strip() or symbol in seen:
            raise ValueError("position symbols must be non-empty and unique")
        seen.add(symbol)
        quantity = item["quantity"]
        price = mark_prices.get(symbol)
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in (quantity, price)):
            raise ValueError(f"quantity and mark price for {symbol} must be numeric")
        if not math.isfinite(quantity) or not math.isfinite(price) or price <= 0:
            raise ValueError(f"invalid position or mark price for {symbol}")
        value = quantity * price
        if not math.isfinite(value):
            raise ValueError("position market value overflow")
        gross += abs(value)
        net += value
        rows.append({"symbol": symbol, "quantity": float(quantity), "mark_price": float(price), "market_value": value})
    if not math.isfinite(gross) or not math.isfinite(net):
        raise ValueError("portfolio exposure overflow")
    return {"gross_exposure": gross, "net_exposure": net, "positions": rows}
