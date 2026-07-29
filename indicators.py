"""
Technical Indicators Calculation Module.
Pure pandas & numpy implementations of technical indicators:
- EMA (Exponential Moving Average)
- RSI (Relative Strength Index)
- Volatility Index (Normalized ATR / Price Volatility %)
- Volume Change & Volume Moving Average Ratio
"""

import pandas as pd
import numpy as np

def calculate_ema(df: pd.DataFrame, period: int = 14, column: str = "close") -> pd.Series:
    """Calculate Exponential Moving Average (EMA)."""
    return df[column].ewm(span=period, adjust=False).mean()

def calculate_rsi(df: pd.DataFrame, period: int = 14, column: str = "close") -> pd.Series:
    """Calculate Relative Strength Index (RSI)."""
    delta = df[column].diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)

    avg_gain = gain.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period, adjust=False).mean()

    rs = avg_gain / (avg_loss + 1e-10)
    rsi = 100 - (100 / (1 + rs))
    return rsi

def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate Average True Range (ATR)."""
    high = df["high"]
    low = df["low"]
    close = df["close"]

    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()

    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = true_range.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    return atr

def calculate_volatility_index(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Calculate Volatility Index (Normalized Volatility Percentage).
    Formula: (ATR(14) / Close) * 100
    Returns volatility as percentage of price.
    """
    atr = calculate_atr(df, period=period)
    volatility_idx = (atr / df["close"]) * 100.0
    return volatility_idx

def calculate_volume_change(df: pd.DataFrame, ma_period: int = 20) -> pd.DataFrame:
    """
    Calculate Volume Ratio against Volume Moving Average and Percentage Change.
    Returns DataFrame with columns: ['vol_sma', 'vol_ratio', 'vol_change_pct']
    """
    vol = df["volume"]
    vol_sma = vol.rolling(window=ma_period).mean().fillna(vol)
    vol_ratio = vol / (vol_sma + 1e-10)
    vol_change_pct = vol.pct_change() * 100.0

    return pd.DataFrame({
        "vol_sma": vol_sma,
        "vol_ratio": vol_ratio,
        "vol_change_pct": vol_change_pct.fillna(0.0)
    }, index=df.index)

def add_all_indicators(
    df: pd.DataFrame, 
    ema_fast_period: int = 9, 
    ema_slow_period: int = 21, 
    rsi_period: int = 14
) -> pd.DataFrame:
    """Helper function to enrich OHLCV DataFrame with customizable indicator suite."""
    df = df.copy()
    df["ema_fast"] = calculate_ema(df, period=ema_fast_period)
    df["ema_slow"] = calculate_ema(df, period=ema_slow_period)
    df["ema_trend"] = calculate_ema(df, period=200)
    df["rsi"] = calculate_rsi(df, period=rsi_period)
    df["atr"] = calculate_atr(df, period=14)
    
    # Volatility Index & Volume Change
    df["volatility_idx"] = calculate_volatility_index(df, period=14)
    
    vol_df = calculate_volume_change(df, ma_period=20)
    df["vol_sma"] = vol_df["vol_sma"]
    df["vol_ratio"] = vol_df["vol_ratio"]
    df["vol_change_pct"] = vol_df["vol_change_pct"]

    return df
