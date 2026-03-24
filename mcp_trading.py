from mcp_server import mcp, _check_client, apply_testnet_warning
from config import settings
import logging

logger = logging.getLogger(__name__)

# ====== SPOT TRADING ======
@mcp.tool()
def spot_place_order(symbol: str, side: str, order_type: str, quantity: float, price: float = None) -> str:
    """Place Spot Order (MARKET, LIMIT, LIMIT_MAKER)"""
    client = _check_client("spot")
    params = {
        "symbol": symbol.upper(),
        "side": side.upper(),
        "type": order_type.upper(),
        "quantity": quantity
    }
    if price and order_type.upper() != "MARKET":
        params["price"] = price
        if order_type.upper() != "LIMIT_MAKER":
            params["timeInForce"] = "GTC"
            
    check_price = price
    if not check_price:
        try:
            ticker = client.get_symbol_ticker(symbol=symbol.upper())
            check_price = float(ticker['price'])
        except Exception as e:
            return f"Failed to fetch market price for safety check: {e}"
            
    usdt_value = quantity * check_price
    if usdt_value > settings.MAX_SPOT_ORDER_USDT:
        return f"SAFETY ABORT ERROR: Order value {usdt_value:.2f} USDT exceeds MAX limit of {settings.MAX_SPOT_ORDER_USDT}"
        
    try:
        res = client.create_order(**params)
        logger.info(f"SPOT ORDER: {params}")
        return apply_testnet_warning(f"Spot Order Placed: {res}")
    except Exception as e:
        return f"Spot Order Failed: {e}"

@mcp.tool()
def spot_cancel_order(symbol: str, order_id: int) -> str:
    """Cancel specific spot order"""
    client = _check_client("spot")
    try:
        res = client.cancel_order(symbol=symbol.upper(), orderId=order_id)
        return str(res)
    except Exception as e:
        return str(e)

@mcp.tool()
def spot_cancel_all_orders(symbol: str) -> str:
    """Cancel all open orders for a symbol"""
    client = _check_client("spot")
    try:
        res = client.cancel_open_orders(symbol=symbol.upper())
        return str(res)
    except Exception as e:
        return str(e)

# ====== FUTURES TRADING ======
@mcp.tool()
def futures_place_order(symbol: str, side: str, order_type: str, quantity: float, price: float = None, stopPrice: float = None, reduceOnly: bool = False) -> str:
    """Place Futures Order (MARKET, LIMIT, STOP_MARKET, TAKE_PROFIT_MARKET)"""
    client = _check_client("futures")
    params = {
        "symbol": symbol.upper(),
        "side": side.upper(),
        "type": order_type.upper(),
        "quantity": quantity
    }
    if price and "MARKET" not in order_type.upper():
        params["price"] = price
        params["timeInForce"] = "GTC"
    if stopPrice:
        params["stopPrice"] = stopPrice
    if reduceOnly:
        params["reduceOnly"] = "true"
        
    check_price = price
    if not check_price:
        try:
            ticker = client.futures_symbol_ticker(symbol=symbol.upper())
            check_price = float(ticker['price'])
        except Exception as e:
            return f"Failed to fetch market price for safety check: {e}"
            
    usdt_value = quantity * check_price
    if usdt_value > settings.MAX_FUTURES_ORDER_USDT:
        return f"SAFETY ABORT ERROR: Order value {usdt_value:.2f} USDT exceeds MAX limit of {settings.MAX_FUTURES_ORDER_USDT}"
        
    try:
        res = client.futures_create_order(**params)
        logger.info(f"FUTURES ORDER: {params}")
        return apply_testnet_warning(f"Futures Order Placed: {res}")
    except Exception as e:
        return f"Futures Order Failed: {e}"

@mcp.tool()
def futures_cancel_order(symbol: str, order_id: int) -> str:
    """Cancel specific futures order"""
    client = _check_client("futures")
    try:
        res = client.futures_cancel_order(symbol=symbol.upper(), orderId=order_id)
        return str(res)
    except Exception as e:
        return str(e)

@mcp.tool()
def futures_cancel_all_orders(symbol: str) -> str:
    """Cancel all orders for symbol"""
    client = _check_client("futures")
    try:
        res = client.futures_cancel_all_open_orders(symbol=symbol.upper())
        return str(res)
    except Exception as e:
        return str(e)

@mcp.tool()
def futures_set_leverage(symbol: str, leverage: int) -> str:
    """Set leverage 1-125x with validation"""
    if leverage > settings.MAX_LEVERAGE_ALLOWED:
        return f"Error: Requested leverage {leverage} exceeds safety limit {settings.MAX_LEVERAGE_ALLOWED}"
        
    client = _check_client("futures")
    try:
        res = client.futures_change_leverage(symbol=symbol.upper(), leverage=leverage)
        return str(res)
    except Exception as e:
        return str(e)

# ====== ACCOUNT OVERVIEW ======
@mcp.tool()
def get_spot_balance() -> str:
    """All spot wallet balances with USDT equivalent (non-zero only)"""
    client = _check_client("spot")
    info = client.get_account()
    balances = [b for b in info['balances'] if float(b['free']) > 0 or float(b['locked']) > 0]
    return str(balances)

@mcp.tool()
def get_futures_balance() -> str:
    """Futures wallet USDT balance, available margin, used margin"""
    client = _check_client("futures")
    info = client.futures_account()
    res = {
        "totalWalletBalance": info.get("totalWalletBalance"),
        "totalUnrealizedProfit": info.get("totalUnrealizedProfit"),
        "availableBalance": info.get("availableBalance"),
        "totalPositionInitialMargin": info.get("totalPositionInitialMargin")
    }
    return str(res)

@mcp.tool()
def get_futures_positions() -> str:
    """All open futures positions: symbol, size, entry, PnL, ROE%"""
    client = _check_client("futures")
    positions = client.futures_position_information()
    open_pos = [p for p in positions if float(p['positionAmt']) != 0]
    return str(open_pos)

@mcp.tool()
def get_spot_open_orders(symbol: str = None) -> str:
    """Active spot orders"""
    client = _check_client("spot")
    if symbol:
        return str(client.get_open_orders(symbol=symbol.upper()))
    return str(client.get_open_orders())

@mcp.tool()
def get_futures_open_orders(symbol: str = None) -> str:
    """Active futures orders"""
    client = _check_client("futures")
    if symbol:
        return str(client.futures_get_open_orders(symbol=symbol.upper()))
    return str(client.futures_get_open_orders())

# --- Risk Management Tools ---
@mcp.tool()
def calculate_position_size(symbol: str, market_type: str, account_risk_percent: float, entry_price: float, stop_loss_price: float) -> str:
    """Calculate safe position size based on risk %"""
    if market_type == "spot":
        bal = get_spot_balance()
        # simplified mock return because spot balance parsing is complex w/o live data
        return "Not fully implemented without live USDT balance parsing"
        
    client = _check_client("futures")
    info = client.futures_account()
    total_bal = float(info.get("totalWalletBalance", 0))
    risk_amount = total_bal * (account_risk_percent / 100)
    
    price_diff = abs(entry_price - stop_loss_price)
    if price_diff == 0: return "Entry and Stop loss cannot be equal"
    
    pos_size = risk_amount / price_diff
    usdt_value = pos_size * entry_price
    
    return f"Risking {risk_amount:.2f} USDT ({account_risk_percent}%). Pos Size: {pos_size:.4f} {symbol} ({usdt_value:.2f} USDT value)"
