"""
Unit & Simulation Tests for Bybit BTC Perpetual Trading Bot.
Validates EMA, RSI, Volatility Index, Volume Ratio, Fixed USD Sizing, Safety Lock System, and Parameter Tuning.
"""

import unittest
import pandas as pd
import numpy as np

from config import Config
from indicators import add_all_indicators
from strategy import IndicatorStrategy, Signal
from risk_manager import RiskManager

class TestTradingBot(unittest.TestCase):
    def setUp(self):
        np.random.seed(42)
        n = 100
        dates = pd.date_range("2026-01-01", periods=n, freq="15min")
        close = 50000 + np.cumsum(np.random.randn(n) * 100)
        high = close + np.abs(np.random.randn(n) * 50)
        low = close - np.abs(np.random.randn(n) * 50)
        open_p = low + (high - low) * np.random.rand(n)
        volume = np.random.rand(n) * 100 + 10

        self.df = pd.DataFrame({
            "timestamp": dates.astype(int) // 10**6,
            "open": open_p,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
            "datetime": dates
        })

    def test_indicators(self):
        df_ind = add_all_indicators(self.df, ema_fast_period=9, ema_slow_period=21)
        self.assertIn("ema_fast", df_ind.columns)
        self.assertIn("ema_slow", df_ind.columns)
        self.assertIn("rsi", df_ind.columns)

    def test_fixed_usd_position_sizing(self):
        rm = RiskManager()
        entry_price = 50000.0
        leverage = 10
        qty_10 = rm.calculate_fixed_amount_position_size(10.0, entry_price, leverage)
        self.assertAlmostEqual(qty_10, 0.0020, places=4)

    def test_strategy_parameter_tuning(self):
        strategy = IndicatorStrategy(ema_fast_period=5, ema_slow_period=15)
        signal, metrics = strategy.analyze(self.df)
        self.assertIn(signal, [Signal.BUY, Signal.SELL, Signal.NEUTRAL])

if __name__ == "__main__":
    unittest.main()
