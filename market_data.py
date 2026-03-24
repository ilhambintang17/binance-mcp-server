from binance_client import BinanceManager
from typing import List, Dict, Any, Optional

def get_klines_df(symbol: str, market_type: str, interval: str, limit: int = 100):
    import pandas as pd
    if market_type == "spot":
        client = BinanceManager.get_spot_client()
        if not client: raise Exception("Spot client not configured")
        klines = client.get_klines(symbol=symbol, interval=interval, limit=limit)
    elif market_type == "futures":
        client = BinanceManager.get_futures_client()
        if not client: raise Exception("Futures client not configured")
        klines = client.futures_klines(symbol=symbol, interval=interval, limit=limit)
    else:
        raise ValueError("market_type must be 'spot' or 'futures'")
        
    df = pd.DataFrame(klines, columns=[
        'timestamp', 'open', 'high', 'low', 'close', 'volume',
        'close_time', 'quote_asset_volume', 'number_of_trades',
        'taker_buy_base_asset_volume', 'taker_buy_quote_asset_volume', 'ignore'
    ])
    
    # Convert types
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df.set_index('timestamp', inplace=True)
    for col in ['open', 'high', 'low', 'close', 'volume']:
        df[col] = df[col].astype(float)
        
    return df
