"""
Risk Management and Position Sizing Engine.
Supports fixed USD trade margin sizing and ATR-based Stop-Loss / Take-Profit calculations.
"""

import logging
from typing import Tuple

logger = logging.getLogger("RiskManager")

class RiskManager:
    def __init__(self, risk_per_trade_pct: float = 2.0, sl_atr_mult: float = 1.5, tp_atr_mult: float = 3.0):
        self.risk_per_trade_pct = risk_per_trade_pct
        self.sl_atr_mult = sl_atr_mult
        self.tp_atr_mult = tp_atr_mult

    def calculate_sl_tp(self, entry_price: float, side: str, atr: float) -> Tuple[float, float]:
        """Calculates Stop-Loss and Take-Profit prices using ATR."""
        if side.upper() == "BUY":
            stop_loss = entry_price - (atr * self.sl_atr_mult)
            take_profit = entry_price + (atr * self.tp_atr_mult)
        elif side.upper() == "SELL":
            stop_loss = entry_price + (atr * self.sl_atr_mult)
            take_profit = entry_price - (atr * self.tp_atr_mult)
        else:
            raise ValueError(f"Invalid side '{side}'. Must be 'BUY' or 'SELL'.")

        logger.info(f"Calculated SL/TP for {side} @ ${entry_price:.2f}: SL=${stop_loss:.2f}, TP=${take_profit:.2f} (ATR=${atr:.2f})")
        return stop_loss, take_profit

    def calculate_fixed_amount_position_size(
        self,
        trade_amount_usd: float,
        entry_price: float,
        leverage: int = 10
    ) -> float:
        """
        Calculates position contract quantity based on fixed USD margin selection ($1, $5, $10, $100, $1000).
        Formula:
          Total Purchasing Notional Value ($) = Trade Amount ($) * Leverage
          Contract Quantity = Notional Value ($) / Entry Price
        """
        if trade_amount_usd <= 0 or entry_price <= 0:
            logger.warning(f"Invalid trade amount (${trade_amount_usd}) or entry price (${entry_price}). Qty = 0")
            return 0.0

        notional_value = trade_amount_usd * leverage
        qty = notional_value / entry_price

        logger.info(f"Fixed Trade Sizing: Margin=${trade_amount_usd:.2f}, Leverage={leverage}x -> Notional=${notional_value:.2f} -> Qty={qty:.4f}")
        return qty

    def calculate_position_size(
        self,
        account_balance: float,
        entry_price: float,
        stop_loss_price: float,
        leverage: int = 10
    ) -> float:
        """Risk % based position sizing fallback."""
        if account_balance <= 0 or entry_price <= 0:
            return 0.0

        price_risk = abs(entry_price - stop_loss_price)
        if price_risk <= 0:
            return 0.0

        risk_amount = account_balance * (self.risk_per_trade_pct / 100.0)
        raw_qty = risk_amount / price_risk

        max_notional = account_balance * leverage
        max_qty_cap = max_notional / entry_price

        qty = min(raw_qty, max_qty_cap)
        return qty
