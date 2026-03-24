from typing import List, Optional
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from binance_client import BinanceManager
import ta_analysis
import logging
from config import settings

logger = logging.getLogger(__name__)

# FastMCP defaults to transport_security enabled which blocks Heroku's domain as a host header
mcp_sec = TransportSecuritySettings(enable_dns_rebinding_protection=False)
mcp = FastMCP("Binance Trading Server", stateless_http=True, json_response=True, transport_security=mcp_sec, streamable_http_path="/")

# ====== ERROR HANDLING HELPER ======
def _check_client(market_type: str):
    if market_type == "spot":
        client = BinanceManager.get_spot_client()
        if not client: raise Exception("Spot client not configured")
        return client
    else:
        client = BinanceManager.get_futures_client()
        if not client: raise Exception("Futures client not configured")
        return client

def apply_testnet_warning(message: str) -> str:
    if settings.BINANCE_TESTNET: return f"[TESTNET] {message}"
    return message

# ====== SPOT MARKET DATA ======
@mcp.tool()
def spot_get_price(symbol: str) -> str:
    """Current spot price for any symbol"""
    client = _check_client("spot")
    res = client.get_symbol_ticker(symbol=symbol)
    return str(res)

@mcp.tool()
def spot_get_orderbook(symbol: str, limit: int = 10) -> str:
    """Spot order book depth"""
    client = _check_client("spot")
    return str(client.get_order_book(symbol=symbol, limit=limit))

@mcp.tool()
def spot_get_klines(symbol: str, interval: str, limit: int = 50) -> str:
    """Spot OHLCV candles (intervals: 1m,5m,15m,1h,4h,1d,1w)"""
    client = _check_client("spot")
    return str(client.get_klines(symbol=symbol, interval=interval, limit=limit))

@mcp.tool()
def spot_get_ticker_24h(symbol: str) -> str:
    """24h price change, volume, high, low"""
    client = _check_client("spot")
    return str(client.get_ticker(symbol=symbol))

@mcp.tool()
def spot_get_all_tickers() -> str:
    """All spot pairs prices snapshot"""
    client = _check_client("spot")
    return str(client.get_all_tickers())

# ====== FUTURES MARKET DATA ======
@mcp.tool()
def futures_get_price(symbol: str) -> str:
    """Mark price + index price + last price for futures"""
    client = _check_client("futures")
    mark = client.futures_mark_price(symbol=symbol)
    last = client.futures_symbol_ticker(symbol=symbol)
    return f"Mark: {mark}, Last: {last}"

@mcp.tool()
def futures_get_orderbook(symbol: str, limit: int = 10) -> str:
    """Futures order book"""
    client = _check_client("futures")
    return str(client.futures_order_book(symbol=symbol, limit=limit))

@mcp.tool()
def futures_get_klines(symbol: str, interval: str, limit: int = 50) -> str:
    """Futures OHLCV candles"""
    client = _check_client("futures")
    return str(client.futures_klines(symbol=symbol, interval=interval, limit=limit))

@mcp.tool()
def futures_get_ticker_24h(symbol: str) -> str:
    """24h stats for futures"""
    client = _check_client("futures")
    return str(client.futures_24hr_ticker(symbol=symbol))

@mcp.tool()
def futures_get_funding_rate(symbol: str) -> str:
    """Current funding rate"""
    client = _check_client("futures")
    return str(client.futures_funding_rate(symbol=symbol, limit=1))

@mcp.tool()
def futures_get_open_interest(symbol: str) -> str:
    """Open interest data"""
    client = _check_client("futures")
    return str(client.futures_open_interest(symbol=symbol))

# ====== TECHNICAL ANALYSIS ======
@mcp.tool()
def analyze_rsi(symbol: str, market_type: str, interval: str, period: int = 14) -> str:
    """RSI value + overbought/oversold signal"""
    return ta_analysis.analyze_rsi(symbol, market_type, interval, period)

@mcp.tool()
def analyze_macd(symbol: str, market_type: str, interval: str) -> str:
    """MACD line, signal line, histogram interpretation"""
    return ta_analysis.analyze_macd(symbol, market_type, interval)

@mcp.tool()
def analyze_bollinger_bands(symbol: str, market_type: str, interval: str, period: int = 20) -> str:
    """Upper/middle/lower bands + price position"""
    return ta_analysis.analyze_bollinger_bands(symbol, market_type, interval, period)

@mcp.tool()
def get_full_analysis(symbol: str, market_type: str, interval: str) -> str:
    """MASTER TOOL: runs ALL indicators above in one call and returns comprehensive analysis summary."""
    return ta_analysis.get_full_analysis(symbol, market_type, interval)
