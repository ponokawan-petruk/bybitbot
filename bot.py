"""
Main Bybit Trading Bot Engine.
Orchestrates market scanning, strategy evaluation, risk calculation, and order execution.
"""

import time
import logging
from colorama import Fore, Style, init

from config import Config
from bybit_client import BybitClient
from strategy import IndicatorStrategy, Signal
from risk_manager import RiskManager

init(autoreset=True)
logger = logging.getLogger("BybitBot")

class BybitTradingBot:
    def __init__(self, config: Config):
        self.config = config
        self.client = BybitClient(
            api_key=config.api_key,
            api_secret=config.api_secret,
            testnet=config.testnet,
            recv_window=config.recv_window
        )
        self.strategy = IndicatorStrategy()
        self.risk_manager = RiskManager(risk_per_trade_pct=config.risk_per_trade_pct)
        self.running = False

    def setup(self):
        """Initializes server time sync, leverage, and instrument rules."""
        logger.info("Initializing Bybit Trading Bot setup...")
        
        # Sync server time check
        self.client.check_server_time_sync()

        if not self.config.dry_run:
            # Set leverage on Bybit
            self.client.set_leverage(
                symbol=self.config.symbol,
                leverage=self.config.leverage,
                category=self.config.category
            )

        # Pre-fetch and cache instrument precision rules
        self.client.get_instrument_info(self.config.symbol, category=self.config.category)
        
        mode_str = f"{Fore.YELLOW}[DRY-RUN PAPER TRADING]{Style.RESET_ALL}" if self.config.dry_run else f"{Fore.RED}[LIVE REAL TRADING]{Style.RESET_ALL}"
        env_str = f"{Fore.GREEN}TESTNET{Style.RESET_ALL}" if self.config.testnet else f"{Fore.RED}MAINNET{Style.RESET_ALL}"
        logger.info(f"Bot Setup Complete! Mode: {mode_str} | Environment: {env_str} | Symbol: {self.config.symbol}")

    def check_existing_positions(self) -> bool:
        """Checks if there is already an active position for the symbol."""
        if self.config.dry_run:
            return False

        positions = self.client.get_positions(self.config.symbol, category=self.config.category)
        for pos in positions:
            size = float(pos.get("size", 0.0))
            if size > 0:
                side = pos.get("side")
                entry_price = float(pos.get("entryPrice", 0.0))
                logger.info(f"Active Position Detected: {side} {size} {self.config.symbol} @ {entry_price}")
                return True
        return False

    def process_tick(self):
        """Single tick iteration: Fetch candles -> Strategy -> Risk Manager -> Execute."""
        logger.info(f"--- Scanning Market ({self.config.symbol} {self.config.timeframe}m) ---")

        # 1. Fetch OHLCV candles
        df = self.client.get_klines(
            symbol=self.config.symbol,
            interval=self.config.timeframe,
            category=self.config.category,
            limit=200
        )

        if df.empty:
            logger.warning("Empty DataFrame returned. Skipping tick.")
            return

        # 2. Analyze Strategy Signal
        signal, metrics = self.strategy.analyze(df)
        close_price = metrics.get("close", 0.0)
        atr_val = metrics.get("atr", 0.0)
        rsi_val = metrics.get("rsi", 0.0)

        logger.info(f"Market Summary | Symbol: {self.config.symbol} | Close: ${close_price:.2f} | RSI: {rsi_val:.1f} | Signal: {signal.value}")

        if signal == Signal.NEUTRAL:
            return

        # 3. Prevent opening duplicate position
        if self.check_existing_positions():
            logger.info("Existing position is already open. Skipping trade entry.")
            return

        # 4. Fetch wallet balance
        balance = 10000.0 if self.config.dry_run else self.client.get_wallet_balance(coin="USDT")
        logger.info(f"Available Balance: ${balance:.2f} USDT")

        # 5. Calculate SL / TP & Position Size
        side = "Buy" if signal == Signal.BUY else "Sell"
        stop_loss, take_profit = self.risk_manager.calculate_sl_tp(close_price, side, atr_val)
        
        raw_qty = self.risk_manager.calculate_position_size(
            account_balance=balance,
            entry_price=close_price,
            stop_loss_price=stop_loss,
            leverage=self.config.leverage
        )

        formatted_qty = self.client.format_qty(self.config.symbol, raw_qty, category=self.config.category)

        if formatted_qty <= 0:
            logger.warning("Calculated quantity is 0 or below minQty. Order cancelled.")
            return

        # 6. Submit Order
        if self.config.dry_run:
            print(f"{Fore.GREEN}==================================================")
            print(f"  [SIMULATED ORDER EXECUTED]")
            print(f"  Action      : {side.upper()} {formatted_qty} {self.config.symbol}")
            print(f"  Price       : ${close_price:.4f}")
            print(f"  Stop Loss   : ${stop_loss:.4f}")
            print(f"  Take Profit : ${take_profit:.4f}")
            print(f"=================================================={Style.RESET_ALL}")
        else:
            self.client.place_order(
                symbol=self.config.symbol,
                side=side,
                order_type="Market",
                qty=formatted_qty,
                stop_loss=stop_loss,
                take_profit=take_profit,
                category=self.config.category
            )

    def start(self, poll_interval_sec: int = 15):
        """Starts the continuous trading loop."""
        self.setup()
        self.running = True
        logger.info(f"Starting trading bot main loop (Poll Interval: {poll_interval_sec}s)... press Ctrl+C to stop.")

        try:
            while self.running:
                try:
                    self.process_tick()
                except Exception as e:
                    logger.error(f"Unexpected error during tick execution: {e}", exc_info=True)
                
                time.sleep(poll_interval_sec)
        except KeyboardInterrupt:
            logger.info("Bot manually stopped by user.")
            self.running = False
