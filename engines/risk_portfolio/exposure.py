"""Portfolio gross/net exposure accounting."""
def calculate_exposure(positions,mark_prices):
    if not isinstance(positions,(list,tuple)) or not isinstance(mark_prices,dict): raise TypeError("positions must be a list and mark_prices a mapping")
    gross=net=0.0; rows=[]
    for item in positions:
        if not isinstance(item,dict) or not {"symbol","quantity"}.issubset(item): raise ValueError("each position requires symbol and quantity")
        symbol=item["symbol"]; quantity=float(item["quantity"]); price=float(mark_prices[symbol])
        if not symbol or not __import__("math").isfinite(quantity) or not __import__("math").isfinite(price) or price<=0: raise ValueError("invalid position or mark price")
        value=quantity*price; gross+=abs(value); net+=value; rows.append({"symbol":symbol,"market_value":value})
    return {"gross_exposure":gross,"net_exposure":net,"positions":rows}
