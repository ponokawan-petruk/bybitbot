"""
Configuration management for the Bybit Perpetual Trading Bot.
Restricts symbols strictly to Bybit Perpetual contracts (BTCUSDT / BTCUSDC).
"""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass
class Config:
    api_key: str
    api_secret: str
    testnet: bool
    demo: bool
    dry_run: bool
    symbol: str
    category: str
    timeframe: str
    leverage: int
    risk_per_trade_pct: float
    trade_amount_usd: float
    scan_interval: int
    recv_window: int
    
    # Technical Strategy Parameters
    ema_fast_period: int
    ema_slow_period: int
    rsi_overbought: float
    rsi_oversold: float
    min_volatility_idx: float
    min_volume_ratio: float

    @classmethod
    def load_from_env(cls) -> "Config":
        return cls(
            api_key=os.getenv("BYBIT_API_KEY", ""),
            api_secret=os.getenv("BYBIT_API_SECRET", ""),
            testnet=os.getenv("USE_TESTNET", "FALSE").upper() in ("TRUE", "1", "YES"),
            demo=os.getenv("USE_DEMO", "TRUE").upper() in ("TRUE", "1", "YES"),
            dry_run=False,
            symbol=os.getenv("TRADING_SYMBOL", "BTCUSDT").upper(),
            category="linear",
            timeframe=os.getenv("TIMEFRAME", "15"),
            leverage=int(os.getenv("LEVERAGE", "10")),
            risk_per_trade_pct=float(os.getenv("RISK_PER_TRADE_PCT", "2.0")),
            trade_amount_usd=float(os.getenv("TRADE_AMOUNT_USD", "10.0")),
            scan_interval=int(os.getenv("SCAN_INTERVAL", "10")),
            recv_window=int(os.getenv("RECV_WINDOW", "30000")),
            ema_fast_period=int(os.getenv("EMA_FAST_PERIOD", "9")),
            ema_slow_period=int(os.getenv("EMA_SLOW_PERIOD", "21")),
            rsi_overbought=float(os.getenv("RSI_OVERBOUGHT", "65.0")),
            rsi_oversold=float(os.getenv("RSI_OVERSOLD", "35.0")),
            min_volatility_idx=float(os.getenv("MIN_VOLATILITY_IDX", "0.10")),
            min_volume_ratio=float(os.getenv("MIN_VOLUME_RATIO", "1.10")),
        )

    def validate(self) -> None:
        """Validate configuration settings."""
        if self.symbol not in ("BTCUSDT", "BTCUSDC"):
            raise ValueError(f"Invalid symbol '{self.symbol}'. Trading restricted to BTCUSDT or BTCUSDC perpetuals.")

        if self.category != "linear":
            raise ValueError("Category must be 'linear' for Bybit Perpetual contracts.")

        if self.leverage < 1 or self.leverage > 100:
            raise ValueError("Leverage must be between 1 and 100.")

        if self.trade_amount_usd <= 0:
            raise ValueError("Trade amount must be greater than $0.")

        if self.scan_interval not in (10, 40, 60):
            raise ValueError("Scan interval must be 10, 40, or 60 seconds.")

        if self.ema_fast_period >= self.ema_slow_period:
            raise ValueError("Fast EMA period must be less than Slow EMA period.")

        if self.rsi_oversold >= self.rsi_overbought:
            raise ValueError("RSI Oversold level must be less than Overbought level.")
