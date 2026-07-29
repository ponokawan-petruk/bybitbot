"""
CLI Entry point for the Bybit Trading Bot.
Provides argument parsing for easy command line configuration overrides.
"""

import sys
import argparse
import logging
from colorama import Fore, Style

from config import Config
from bot import BybitTradingBot

def setup_logging(verbose: bool = False):
    """Configures application-wide logging."""
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"
    
    logging.basicConfig(level=level, format=fmt, datefmt=datefmt)

def parse_args():
    parser = argparse.ArgumentParser(description="Bybit V5 Technical Indicator Trading Bot")

    parser.add_argument("--symbol", type=str, help="Trading symbol (e.g. BTCUSDT, ETHUSDT)")
    parser.add_argument("--category", type=str, choices=["linear", "spot"], help="Bybit V5 Category (linear or spot)")
    parser.add_argument("--timeframe", type=str, help="Kline timeframe interval (e.g. 1, 5, 15, 60, D)")
    parser.add_argument("--leverage", type=int, help="Leverage multiplier (e.g. 5, 10, 20)")
    parser.add_argument("--risk", type=float, help="Risk percentage per trade (e.g. 2.0 for 2 percent)")
    
    # Mode toggles
    group_mode = parser.add_mutually_exclusive_group()
    group_mode.add_argument("--dry-run", dest="dry_run", action="store_true", help="Run in paper trading simulation mode")
    group_mode.add_argument("--live", dest="dry_run", action="store_false", help="Run in live trading execution mode")

    # Environment toggles
    group_env = parser.add_mutually_exclusive_group()
    group_env.add_argument("--testnet", dest="testnet", action="store_true", help="Connect to Bybit Testnet")
    group_env.add_argument("--mainnet", dest="testnet", action="store_false", help="Connect to Bybit Mainnet")

    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose DEBUG logging")
    parser.add_argument("--poll-interval", type=int, default=15, help="Scanning interval in seconds (default: 15)")

    return parser.parse_args()

def main():
    args = parse_args()
    setup_logging(verbose=args.verbose)

    # 1. Load config from environment variables (.env)
    config = Config.load_from_env()

    # 2. Apply CLI overrides
    if args.symbol:
        config.symbol = args.symbol.upper()
    if args.category:
        config.category = args.category.lower()
    if args.timeframe:
        config.timeframe = args.timeframe
    if args.leverage:
        config.leverage = args.leverage
    if args.risk:
        config.risk_per_trade_pct = args.risk
    if args.dry_run is not None:
        config.dry_run = args.dry_run
    if args.testnet is not None:
        config.testnet = args.testnet

    print(f"{Fore.CYAN}==================================================")
    print(f"       BYBIT V5 AUTOMATED TRADING BOT            ")
    print(f"=================================================={Style.RESET_ALL}")
    print(f" Environment : {'TESTNET' if config.testnet else 'MAINNET'}")
    print(f" Execution   : {'DRY-RUN (Paper Trading)' if config.dry_run else 'LIVE ORDER EXECUTION'}")
    print(f" Symbol      : {config.symbol} ({config.category})")
    print(f" Timeframe   : {config.timeframe} minutes")
    print(f" Leverage    : {config.leverage}x")
    print(f" Risk / Trade: {config.risk_per_trade_pct}%")
    print(f"{Fore.CYAN}=================================================={Style.RESET_ALL}")

    try:
        config.validate()
    except ValueError as err:
        print(f"{Fore.RED}Configuration Error: {err}{Style.RESET_ALL}")
        sys.exit(1)

    # 3. Instantiate and run bot
    bot = BybitTradingBot(config)
    bot.start(poll_interval_sec=args.poll_interval)

if __name__ == "__main__":
    main()
