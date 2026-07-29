"""
Updated Technical Indicator Strategy Module.
Evaluates customizable EMA Trend, RSI Momentum, Volatility Index, and Volume Change Ratio
for Bybit Perpetual contracts (BTCUSDT / BTCUSDC).
"""

from enum import Enum
import pandas as pd
import logging

from indicators import add_all_indicators

logger = logging.getLogger("StrategyEngine")

class Signal(Enum):
    BUY = "BUY"
    SELL = "SELL"
    NEUTRAL = "NEUTRAL"

class IndicatorStrategy:
    def __init__(
        self,
        ema_fast_period: int = 9,
        ema_slow_period: int = 21,
        rsi_period: int = 14,
        rsi_overbought: float = 65.0,
        rsi_oversold: float = 35.0,
        min_volatility_idx: float = 0.10,
        min_volume_ratio: float = 1.10
    ):
        self.ema_fast_period = ema_fast_period
        self.ema_slow_period = ema_slow_period
        self.rsi_period = rsi_period
        self.rsi_overbought = rsi_overbought
        self.rsi_oversold = rsi_oversold
        self.min_volatility_idx = min_volatility_idx
        self.min_volume_ratio = min_volume_ratio

    def update_params(
        self,
        ema_fast_period: int = 9,
        ema_slow_period: int = 21,
        rsi_overbought: float = 65.0,
        rsi_oversold: float = 35.0,
        min_volatility_idx: float = 0.10,
        min_volume_ratio: float = 1.10
    ):
        """Updates strategy parameters at runtime."""
        self.ema_fast_period = ema_fast_period
        self.ema_slow_period = ema_slow_period
        self.rsi_overbought = rsi_overbought
        self.rsi_oversold = rsi_oversold
        self.min_volatility_idx = min_volatility_idx
        self.min_volume_ratio = min_volume_ratio

    def analyze(self, df: pd.DataFrame) -> tuple[Signal, dict]:
        """
        Analyzes OHLCV DataFrame using customizable EMA + RSI + Volatility Index + Volume Change Ratio.
        """
        if df is None or len(df) < 50:
            logger.warning("Insufficient kline data for strategy analysis (minimum 50 required).")
            return Signal.NEUTRAL, {}

        # Enrich DataFrame with custom indicator periods
        df_ind = add_all_indicators(
            df, 
            ema_fast_period=self.ema_fast_period, 
            ema_slow_period=self.ema_slow_period, 
            rsi_period=self.rsi_period
        )
        
        # Latest closed candle metrics
        curr = df_ind.iloc[-2]
        prev = df_ind.iloc[-3]

        metrics = {
            "close": float(curr["close"]),
            "ema_fast": float(curr["ema_fast"]),
            "ema_slow": float(curr["ema_slow"]),
            "rsi": float(curr["rsi"]),
            "volatility_idx": float(curr["volatility_idx"]),
            "vol_ratio": float(curr["vol_ratio"]),
            "vol_change_pct": float(curr["vol_change_pct"]),
            "atr": float(curr["atr"])
        }

        # Strategy Entry Rules:
        # 1. EMA Trend: Bullish (Fast EMA > Slow EMA) or Bearish (Fast EMA < Slow EMA)
        bullish_ema = curr["ema_fast"] > curr["ema_slow"]
        bearish_ema = curr["ema_fast"] < curr["ema_slow"]

        # 2. RSI Momentum: Not overbought (>overbought) or oversold (<oversold)
        rsi_valid_buy = curr["rsi"] < self.rsi_overbought and curr["rsi"] > self.rsi_oversold
        rsi_valid_sell = curr["rsi"] > self.rsi_oversold and curr["rsi"] < self.rsi_overbought

        # 3. Volatility Index Filter: Ensure sufficient market volatility
        has_sufficient_volatility = curr["volatility_idx"] >= self.min_volatility_idx

        # 4. Volume Expansion Filter: Confirm volume spike/surge above 20-period volume SMA
        has_volume_expansion = curr["vol_ratio"] >= self.min_volume_ratio

        # Bullish Entry Condition
        if bullish_ema and rsi_valid_buy and has_sufficient_volatility and has_volume_expansion:
            logger.info(
                f"Signal Generated: BUY (Close={metrics['close']}, RSI={metrics['rsi']:.1f}, "
                f"VolIdx={metrics['volatility_idx']:.3f}%, VolRatio={metrics['vol_ratio']:.2f}x)"
            )
            return Signal.BUY, metrics

        # Bearish Entry Condition
        elif bearish_ema and rsi_valid_sell and has_sufficient_volatility and has_volume_expansion:
            logger.info(
                f"Signal Generated: SELL (Close={metrics['close']}, RSI={metrics['rsi']:.1f}, "
                f"VolIdx={metrics['volatility_idx']:.3f}%, VolRatio={metrics['vol_ratio']:.2f}x)"
            )
            return Signal.SELL, metrics

        return Signal.NEUTRAL, metrics
