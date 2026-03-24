import pandas as pd
import pandas_ta as ta
from market_data import get_klines_df
import logging

logger = logging.getLogger(__name__)


def _find_column(df: pd.DataFrame, prefix: str) -> str:
    """Find column by prefix (e.g. 'BBU_') regardless of exact float format."""
    matches = [c for c in df.columns if c.startswith(prefix)]
    if matches:
        return matches[0]
    raise KeyError(f"Column with prefix '{prefix}' not found. Available: {list(df.columns)}")


def analyze_rsi(symbol: str, market_type: str, interval: str, period: int = 14) -> str:
    """RSI analysis with divergence detection."""
    df = get_klines_df(symbol, market_type, interval, limit=max(period + 50, 100))
    df.ta.rsi(length=period, append=True)
    rsi_col = _find_column(df, f"RSI_")
    
    current_rsi = df[rsi_col].iloc[-1]
    prev_rsi = df[rsi_col].iloc[-2]
    
    # RSI interpretation with zones
    if current_rsi > 80:
        interpretation = "Extremely Overbought — high reversal risk"
    elif current_rsi > 70:
        interpretation = "Overbought — watch for bearish divergence"
    elif current_rsi > 60:
        interpretation = "Bullish momentum"
    elif current_rsi > 40:
        interpretation = "Neutral — consolidation zone"
    elif current_rsi > 30:
        interpretation = "Bearish momentum"
    elif current_rsi > 20:
        interpretation = "Oversold — watch for bullish divergence"
    else:
        interpretation = "Extremely Oversold — high bounce probability"
    
    # RSI direction
    if current_rsi > prev_rsi:
        direction = "↑ rising"
    elif current_rsi < prev_rsi:
        direction = "↓ falling"
    else:
        direction = "→ flat"
    
    # Simple divergence check (price vs RSI over last 10 candles)
    divergence = ""
    lookback = min(10, len(df) - 1)
    if lookback >= 5:
        price_change = df['close'].iloc[-1] - df['close'].iloc[-lookback]
        rsi_change = df[rsi_col].iloc[-1] - df[rsi_col].iloc[-lookback]
        
        if price_change > 0 and rsi_change < -5:
            divergence = " ⚠️ Bearish divergence (price up, RSI down)"
        elif price_change < 0 and rsi_change > 5:
            divergence = " ⚠️ Bullish divergence (price down, RSI up)"
    
    return f"RSI({period}) = {current_rsi:.1f} {direction} — {interpretation}{divergence}"


def analyze_macd(symbol: str, market_type: str, interval: str) -> str:
    """MACD analysis with crossover detection and momentum assessment."""
    df = get_klines_df(symbol, market_type, interval, limit=100)
    df.ta.macd(append=True)
    
    macd_col = _find_column(df, "MACD_")
    signal_col = _find_column(df, "MACDs_")
    hist_col = _find_column(df, "MACDh_")
    
    macd_val = df[macd_col].iloc[-1]
    signal_val = df[signal_col].iloc[-1]
    hist_val = df[hist_col].iloc[-1]
    prev_hist = df[hist_col].iloc[-2]
    prev2_hist = df[hist_col].iloc[-3]
    
    # Crossover detection
    if hist_val > 0 and prev_hist <= 0:
        cross = "🟢 BULLISH CROSS — MACD crossed above signal line"
    elif hist_val < 0 and prev_hist >= 0:
        cross = "🔴 BEARISH CROSS — MACD crossed below signal line"
    else:
        cross = ""
    
    # Momentum assessment (histogram direction = momentum acceleration)
    if hist_val > 0:
        if hist_val > prev_hist and prev_hist > prev2_hist:
            momentum = "Strong bullish — accelerating"
        elif hist_val > prev_hist:
            momentum = "Bullish — momentum building"
        elif hist_val < prev_hist:
            momentum = "Bullish weakening — momentum fading"
        else:
            momentum = "Bullish — steady"
    elif hist_val < 0:
        if hist_val < prev_hist and prev_hist < prev2_hist:
            momentum = "Strong bearish — accelerating"
        elif hist_val < prev_hist:
            momentum = "Bearish — momentum building"
        elif hist_val > prev_hist:
            momentum = "Bearish weakening — momentum fading"
        else:
            momentum = "Bearish — steady"
    else:
        momentum = "Neutral"
    
    # Zero-line position (MACD above/below zero = trend direction)
    trend = "Bullish trend" if macd_val > 0 else "Bearish trend"
    
    result = f"MACD={macd_val:.3f}, Signal={signal_val:.3f}, Hist={hist_val:.3f} | {trend} | {momentum}"
    if cross:
        result += f" | {cross}"
    
    return result


def analyze_bollinger_bands(symbol: str, market_type: str, interval: str, period: int = 20) -> str:
    """Bollinger Bands analysis with %B and bandwidth."""
    df = get_klines_df(symbol, market_type, interval, limit=max(period + 50, 100))
    
    # Calculate bbands - returns DataFrame with BBL, BBM, BBU, BBB, BBP columns
    bbands_df = df.ta.bbands(length=period, std=2.0)
    
    if bbands_df is None or bbands_df.empty:
        return f"Error: Insufficient data for Bollinger Bands (need {period}+ candles)"
    
    # Merge into main df
    df = pd.concat([df, bbands_df], axis=1)
    
    close = df['close'].iloc[-1]
    
    # Find columns dynamically
    upper_col = _find_column(df, "BBU_")
    mid_col = _find_column(df, "BBM_")
    lower_col = _find_column(df, "BBL_")
    
    upper = df[upper_col].iloc[-1]
    mid = df[mid_col].iloc[-1]
    lower = df[lower_col].iloc[-1]
    
    # Calculate %B manually (position within bands: 0=lower, 0.5=mid, 1=upper)
    band_width = upper - lower
    if band_width > 0:
        percent_b = (close - lower) / band_width
    else:
        percent_b = 0.5
    
    # Bandwidth (volatility measure): (upper - lower) / mid * 100
    bandwidth = (band_width / mid * 100) if mid > 0 else 0
    
    # Try to find BBB (bandwidth) and BBP (%B) columns
    try:
        bbb_col = _find_column(df, "BBB_")
        bandwidth = df[bbb_col].iloc[-1]
    except KeyError:
        pass
    try:
        bbp_col = _find_column(df, "BBP_")
        percent_b = df[bbp_col].iloc[-1]
    except KeyError:
        pass
    
    # Signal interpretation
    if percent_b >= 1.0:
        signal = "🔴 Price ABOVE upper band — over-extended, reversal risk"
    elif percent_b > 0.8:
        signal = "⚠️ Price near upper band — potential resistance"
    elif percent_b > 0.5:
        signal = "Bullish bias — price above middle band"
    elif percent_b > 0.2:
        signal = "Bearish bias — price below middle band"
    elif percent_b > 0:
        signal = "⚠️ Price near lower band — potential support"
    else:
        signal = "🟢 Price BELOW lower band — oversold, bounce potential"
    
    # Squeeze detection (low bandwidth = squeeze, potential breakout)
    squeeze = ""
    if bandwidth < 3:
        squeeze = " | 🔥 BB Squeeze detected — low volatility, breakout imminent"
    elif bandwidth > 10:
        squeeze = " | High volatility — bands expanding"
    
    return (f"Close={close:.2f} | Lower={lower:.2f}, Mid={mid:.2f}, Upper={upper:.2f} | "
            f"%B={percent_b:.2f} | BW={bandwidth:.1f}% | {signal}{squeeze}")


def analyze_moving_averages(symbol: str, market_type: str, interval: str) -> str:
    """Moving averages analysis with trend and cross detection."""
    df = get_klines_df(symbol, market_type, interval, limit=250)
    
    # Calculate EMAs and SMAs
    df.ta.ema(length=9, append=True)
    df.ta.ema(length=21, append=True)
    df.ta.ema(length=50, append=True)
    df.ta.sma(length=50, append=True)
    df.ta.sma(length=200, append=True)
    
    close = df['close'].iloc[-1]
    
    # Get values safely
    ema9 = df[_find_column(df, 'EMA_9')].iloc[-1] if 'EMA_9' in df.columns else None
    ema21 = df[_find_column(df, 'EMA_21')].iloc[-1] if 'EMA_21' in df.columns else None
    ema50 = df[_find_column(df, 'EMA_50')].iloc[-1] if 'EMA_50' in df.columns else None
    sma50 = df[_find_column(df, 'SMA_50')].iloc[-1] if 'SMA_50' in df.columns else None
    sma200 = df[_find_column(df, 'SMA_200')].iloc[-1] if 'SMA_200' in df.columns else None
    
    signals = []
    
    # Trend determination (price vs SMA200)
    if sma200 is not None:
        if close > sma200:
            signals.append("📈 Long-term BULLISH (price > SMA200)")
        else:
            signals.append("📉 Long-term BEARISH (price < SMA200)")
    
    # Short-term momentum (EMA9 vs EMA21)
    if ema9 is not None and ema21 is not None:
        if ema9 > ema21:
            signals.append("Short-term momentum: Bullish (EMA9 > EMA21)")
        else:
            signals.append("Short-term momentum: Bearish (EMA9 < EMA21)")
    
    # Golden/Death Cross detection (SMA50 vs SMA200, last 5 candles)
    if sma50 is not None and sma200 is not None and len(df) >= 6:
        sma50_col = _find_column(df, 'SMA_50')
        sma200_col = _find_column(df, 'SMA_200')
        
        for i in range(1, min(6, len(df))):
            prev_sma50 = df[sma50_col].iloc[-i-1]
            prev_sma200 = df[sma200_col].iloc[-i-1]
            curr_sma50 = df[sma50_col].iloc[-i]
            curr_sma200 = df[sma200_col].iloc[-i]
            
            if pd.notna(prev_sma50) and pd.notna(prev_sma200):
                if prev_sma50 <= prev_sma200 and curr_sma50 > curr_sma200:
                    signals.append(f"🌟 GOLDEN CROSS detected {i} candle(s) ago!")
                    break
                elif prev_sma50 >= prev_sma200 and curr_sma50 < curr_sma200:
                    signals.append(f"💀 DEATH CROSS detected {i} candle(s) ago!")
                    break
    
    # EMA alignment check (bullish: 9>21>50, bearish: 9<21<50)
    if ema9 is not None and ema21 is not None and ema50 is not None:
        if ema9 > ema21 > ema50:
            signals.append("✅ EMAs perfectly aligned BULLISH (9>21>50)")
        elif ema9 < ema21 < ema50:
            signals.append("⛔ EMAs perfectly aligned BEARISH (9<21<50)")
        else:
            signals.append("EMAs mixed — no clear alignment")
    
    # Build MA values display
    ma_vals = f"Close={close:.2f}"
    if ema9: ma_vals += f", EMA9={ema9:.2f}"
    if ema21: ma_vals += f", EMA21={ema21:.2f}"
    if sma50: ma_vals += f", SMA50={sma50:.2f}"
    if sma200: ma_vals += f", SMA200={sma200:.2f}"
    
    return f"{ma_vals} | {' | '.join(signals)}"


def get_full_analysis(symbol: str, market_type: str, interval: str) -> str:
    """Comprehensive multi-indicator analysis with overall signal."""
    results = {}
    errors = []
    
    # Run each indicator with error handling
    try:
        results['rsi'] = analyze_rsi(symbol, market_type, interval)
    except Exception as e:
        errors.append(f"RSI error: {e}")
        results['rsi'] = f"Error: {e}"
    
    try:
        results['macd'] = analyze_macd(symbol, market_type, interval)
    except Exception as e:
        errors.append(f"MACD error: {e}")
        results['macd'] = f"Error: {e}"
    
    try:
        results['bb'] = analyze_bollinger_bands(symbol, market_type, interval)
    except Exception as e:
        errors.append(f"Bollinger Bands error: {e}")
        results['bb'] = f"Error: {e}"
    
    try:
        results['ma'] = analyze_moving_averages(symbol, market_type, interval)
    except Exception as e:
        errors.append(f"Moving Averages error: {e}")
        results['ma'] = f"Error: {e}"
    
    # Score-based overall analysis
    bull_signals = 0
    bear_signals = 0
    
    all_text = " ".join(results.values()).lower()
    
    # RSI scoring
    if 'overbought' in all_text: bear_signals += 1
    if 'oversold' in all_text or 'bounce' in all_text: bull_signals += 1
    if 'bullish momentum' in all_text and 'rsi' in all_text.split('bullish momentum')[0][-50:]: bull_signals += 1
    if 'bearish momentum' in all_text and 'rsi' in all_text.split('bearish momentum')[0][-50:]: bear_signals += 1
    
    # MACD scoring
    if 'bullish cross' in all_text: bull_signals += 2
    if 'bearish cross' in all_text: bear_signals += 2
    if 'bullish — accelerating' in all_text or 'strong bullish' in all_text: bull_signals += 1
    if 'bearish — accelerating' in all_text or 'strong bearish' in all_text: bear_signals += 1
    
    # BB scoring
    if 'below lower band' in all_text: bull_signals += 1
    if 'above upper band' in all_text: bear_signals += 1
    
    # MA scoring
    if 'long-term bullish' in all_text: bull_signals += 1
    if 'long-term bearish' in all_text: bear_signals += 1
    if 'golden cross' in all_text: bull_signals += 2
    if 'death cross' in all_text: bear_signals += 2
    if 'aligned bullish' in all_text: bull_signals += 1
    if 'aligned bearish' in all_text: bear_signals += 1
    
    # Overall verdict
    total = bull_signals + bear_signals
    if total == 0:
        summary = "⚪ NEUTRAL — No strong directional signals"
    elif bull_signals > bear_signals * 2:
        summary = "🟢 STRONG BULLISH — Multiple indicators confirm upward bias"
    elif bull_signals > bear_signals:
        summary = "🟢 BULLISH BIAS — More bullish than bearish signals"
    elif bear_signals > bull_signals * 2:
        summary = "🔴 STRONG BEARISH — Multiple indicators confirm downward bias"
    elif bear_signals > bull_signals:
        summary = "🔴 BEARISH BIAS — More bearish than bullish signals"
    else:
        summary = "⚪ MIXED — Conflicting signals, wait for clearer direction"
    
    error_note = ""
    if errors:
        error_note = f"\n\n⚠️ Errors: {'; '.join(errors)}"
    
    return f"""=== FULL TECHNICAL ANALYSIS ===
Symbol: {symbol} ({market_type}, {interval})
Bull signals: {bull_signals} | Bear signals: {bear_signals}

1. RSI: {results['rsi']}
2. MACD: {results['macd']}
3. Bollinger Bands: {results['bb']}
4. Moving Averages: {results['ma']}

Overall: {summary}{error_note}"""
