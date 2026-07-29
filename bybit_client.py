"""
Bybit API Client Module using Official pybit SDK (V5 API).
Supports Bybit Demo Trading, Testnet, and Mainnet.
Provides automatic retry mechanism, timestamp synchronization, multi-field balance parsing, and UID verification.
"""

import time
import logging
from typing import Dict, Any, List, Optional
import pandas as pd
from pybit.unified_trading import HTTP
from pybit.exceptions import InvalidRequestError

logger = logging.getLogger("bybit_client")
logger.setLevel(logging.INFO)

class BybitClient:
    def __init__(
        self,
        api_key: str,
        api_secret: str,
        testnet: bool = False,
        demo: bool = True,
        recv_window: int = 30000
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.testnet = testnet
        self.demo = demo
        self.recv_window = recv_window
        self.symbol_info_cache: Dict[str, Dict[str, Any]] = {}

        # Initialize official pybit HTTP session
        self.session = HTTP(
            testnet=self.testnet,
            demo=self.demo,
            api_key=self.api_key,
            api_secret=self.api_secret,
            recv_window=self.recv_window
        )
        logger.info(f"Initialized BybitClient V5 (Demo={self.demo}, Testnet={self.testnet})")

    def execute_with_retry(self, api_func, max_retries: int = 3, backoff_factor: float = 1.5, **kwargs) -> Any:
        """Executes API function call with exponential backoff on network failures."""
        for attempt in range(1, max_retries + 1):
            try:
                res = api_func(**kwargs)
                return res
            except InvalidRequestError as e:
                # API parameter errors (e.g. invalid symbol) should not retry
                raise e
            except Exception as e:
                logger.warning(f"Network error on attempt {attempt}/{max_retries}: {e}")
                if attempt == max_retries:
                    raise e
                time.sleep(backoff_factor ** attempt)

    def check_server_time_sync(self) -> int:
        """Checks time difference between local clock and Bybit server clock."""
        try:
            res = self.session.get_server_time()
            if res.get("retCode") == 0:
                server_time_ms = int(res["result"]["timeNano"]) // 10**6
                local_time_ms = int(time.time() * 1000)
                diff = abs(local_time_ms - server_time_ms)
                logger.info(f"Bybit Server Time Sync: Server={server_time_ms}, Local={local_time_ms}, Diff={diff}ms")
                return diff
        except Exception as e:
            logger.warning(f"Failed to check server time sync: {e}")
        return 0

    def get_api_key_info(self) -> Dict[str, Any]:
        """Retrieves API key information including account UID."""
        try:
            res = self.execute_with_retry(self.session.get_api_key_information)
            if res.get("retCode") == 0:
                return res.get("result", {})
        except Exception as e:
            logger.warning(f"Could not fetch API key info: {e}")
        return {}

    def resolve_bybit_symbol(self, symbol: str, category: str = "linear") -> tuple[str, str]:
        """
        Resolves symbol & category for Bybit V5 API compatibility.
        Handles USDC perpetual symbol mapping (e.g., BTCUSDC -> BTCPERP for linear perpetuals).
        """
        sym = symbol.upper()
        cat = category.lower()
        
        if sym == "BTCUSDC" and cat == "linear":
            return "BTCPERP", "linear"
            
        return sym, cat

    def get_instrument_info(self, symbol: str, category: str = "linear") -> Dict[str, Any]:
        """Retrieves and caches instrument specifications (tick size, min qty, qty step)."""
        resolved_sym, resolved_cat = self.resolve_bybit_symbol(symbol, category)
        
        if symbol in self.symbol_info_cache:
            return self.symbol_info_cache[symbol]

        res = None
        for sym_to_try, cat_to_try in [(resolved_sym, resolved_cat), (symbol.upper(), category.lower())]:
            try:
                res = self.execute_with_retry(
                    self.session.get_instruments_info,
                    category=cat_to_try,
                    symbol=sym_to_try
                )
                if res.get("retCode") == 0 and res.get("result", {}).get("list"):
                    break
            except InvalidRequestError:
                continue

        if not res or res.get("retCode") != 0 or not res.get("result", {}).get("list"):
            raise ValueError(f"Could not retrieve instrument info for symbol '{symbol}'.")

        item = res["result"]["list"][0]
        price_filter = item.get("priceFilter", {})
        lot_size_filter = item.get("lotSizeFilter", {})

        info = {
            "tickSize": float(price_filter.get("tickSize", "0.01")),
            "qtyStep": float(lot_size_filter.get("qtyStep", "0.001")),
            "minQty": float(lot_size_filter.get("minOrderQty", "0.001")),
            "maxQty": float(lot_size_filter.get("maxOrderQty", "100000.0")),
        }

        self.symbol_info_cache[symbol] = info
        logger.info(f"Cached Instrument Info for {symbol}: tickSize={info['tickSize']}, qtyStep={info['qtyStep']}, minQty={info['minQty']}")
        return info

    def format_qty(self, symbol: str, qty: float, category: str = "linear") -> float:
        """Format contract quantity according to Bybit lot size rules."""
        info = self.get_instrument_info(symbol, category)
        step = info["qtyStep"]
        min_qty = info["minQty"]
        max_qty = info["maxQty"]

        steps = round(qty / step)
        formatted = round(steps * step, 6)

        if formatted < min_qty:
            logger.warning(f"Calculated quantity {formatted} is below minimum allowed {min_qty} for {symbol}.")
            return 0.0
        if formatted > max_qty:
            formatted = max_qty

        return formatted

    def format_price(self, symbol: str, price: float, category: str = "linear") -> float:
        """Format price according to Bybit tick size rules."""
        info = self.get_instrument_info(symbol, category)
        tick_size = info["tickSize"]
        steps = round(price / tick_size)
        return round(steps * tick_size, 6)

    def get_klines(self, symbol: str, interval: str = "15", category: str = "linear", limit: int = 200) -> Any:
        """Retrieves historical OHLCV klines as pandas DataFrame with automatic symbol alias fallback."""
        resolved_sym, resolved_cat = self.resolve_bybit_symbol(symbol, category)
        
        res = None
        attempts = [(resolved_sym, resolved_cat), (symbol.upper(), category.lower()), ("BTCUSDC", "spot")]
        
        for sym_to_try, cat_to_try in attempts:
            try:
                res = self.execute_with_retry(
                    self.session.get_kline,
                    category=cat_to_try,
                    symbol=sym_to_try,
                    interval=interval,
                    limit=limit
                )
                if res.get("retCode") == 0 and res.get("result", {}).get("list"):
                    break
            except InvalidRequestError as e:
                logger.debug(f"Kline request failed for {sym_to_try} ({cat_to_try}): {e}")
                continue

        if not res or res.get("retCode") != 0 or not res.get("result", {}).get("list"):
            logger.error(f"Failed to fetch klines for {symbol}.")
            return pd.DataFrame()

        raw_list = res["result"]["list"]
        df = pd.DataFrame(raw_list, columns=["timestamp", "open", "high", "low", "close", "volume", "turnover"])
        
        for col in ["open", "high", "low", "close", "volume", "turnover"]:
            df[col] = df[col].astype(float)

        df["timestamp"] = df["timestamp"].astype(int)
        df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms")
        df = df.sort_values("timestamp").reset_index(drop=True)
        return df

    def get_all_balances(self) -> Dict[str, float]:
        """
        Retrieves live wallet balances for both USDT and USDC directly from Bybit V5 API.
        Tries UNIFIED, CONTRACT, SPOT, and FUND account types with thorough field extraction.
        """
        balances = {"USDT": 0.0, "USDC": 0.0}
        account_types = ["UNIFIED", "CONTRACT", "SPOT", "FUND"]

        for acc_type in account_types:
            try:
                # 1. Query general balance for account type
                res = self.execute_with_retry(
                    self.session.get_wallet_balance,
                    accountType=acc_type
                )
                if res.get("retCode") == 0:
                    account_list = res.get("result", {}).get("list", [])
                    if account_list:
                        acc_data = account_list[0]
                        coin_list = acc_data.get("coin", [])

                        for c in coin_list:
                            coin_name = c.get("coin", "").upper()
                            if coin_name in balances:
                                vals = [
                                    float(c.get("walletBalance") or 0.0),
                                    float(c.get("equity") or 0.0),
                                    float(c.get("usdValue") or 0.0),
                                    float(c.get("availableToWithdraw") or 0.0)
                                ]
                                balances[coin_name] = max(vals)

                        # Account level fallback if coin array was not populated
                        total_eq = float(acc_data.get("totalEquity") or acc_data.get("totalWalletBalance") or acc_data.get("totalMarginBalance") or 0.0)
                        if balances["USDT"] == 0.0 and total_eq > 0:
                            balances["USDT"] = total_eq

                        if balances["USDT"] > 0 or balances["USDC"] > 0:
                            logger.info(f"Fetched Bybit Account Balances ({acc_type}): USDT=${balances['USDT']:,.2f}, USDC=${balances['USDC']:,.2f}")
                            return balances

                # 2. Specific coin queries if general query returned no coin items
                for coin in ["USDT", "USDC"]:
                    if balances[coin] == 0.0:
                        res_coin = self.execute_with_retry(
                            self.session.get_wallet_balance,
                            accountType=acc_type,
                            coin=coin
                        )
                        if res_coin.get("retCode") == 0:
                            a_list = res_coin.get("result", {}).get("list", [])
                            if a_list:
                                c_list = a_list[0].get("coin", [])
                                for c in c_list:
                                    if c.get("coin", "").upper() == coin:
                                        v = float(c.get("walletBalance") or c.get("equity") or 0.0)
                                        balances[coin] = max(balances[coin], v)
                                tot = float(a_list[0].get("totalEquity") or a_list[0].get("totalWalletBalance") or 0.0)
                                if coin == "USDT" and balances["USDT"] == 0.0 and tot > 0:
                                    balances["USDT"] = tot

                if balances["USDT"] > 0 or balances["USDC"] > 0:
                    return balances

            except Exception as e:
                logger.warning(f"Could not fetch balances for accountType={acc_type}: {e}")

        return balances

    def get_wallet_balance(self, account_type: str = "UNIFIED", coin: str = "USDT") -> float:
        """Retrieves available wallet balance for specific coin."""
        bals = self.get_all_balances()
        return bals.get(coin.upper(), 0.0)

    def set_leverage(self, symbol: str, leverage: int, category: str = "linear") -> bool:
        """Sets leverage for derivative symbol."""
        resolved_sym, resolved_cat = self.resolve_bybit_symbol(symbol, category)
        try:
            res = self.execute_with_retry(
                self.session.set_leverage,
                category=resolved_cat,
                symbol=resolved_sym,
                buyLeverage=str(leverage),
                sellLeverage=str(leverage)
            )
            return res.get("retCode") == 0
        except Exception as e:
            logger.warning(f"Could not set leverage to {leverage}x for {symbol} ({resolved_sym}): {e}")
            return False

    def get_positions(self, symbol: str, category: str = "linear") -> List[Dict[str, Any]]:
        """Retrieves active positions for specified symbol."""
        resolved_sym, resolved_cat = self.resolve_bybit_symbol(symbol, category)
        try:
            res = self.execute_with_retry(
                self.session.get_positions,
                category=resolved_cat,
                symbol=resolved_sym
            )
            if res.get("retCode") == 0:
                return res.get("result", {}).get("list", [])
        except Exception as e:
            logger.warning(f"Failed to fetch positions for {symbol} ({resolved_sym}): {e}")
        return []

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        qty: float,
        price: float = None,
        stop_loss: float = None,
        take_profit: float = None,
        category: str = "linear"
    ) -> Dict[str, Any]:
        """Places a linear perpetual order."""
        resolved_sym, resolved_cat = self.resolve_bybit_symbol(symbol, category)
        formatted_qty = self.format_qty(symbol, qty, category)
        if formatted_qty <= 0:
            raise ValueError(f"Invalid quantity {qty} for symbol {symbol}.")

        order_params = {
            "category": resolved_cat,
            "symbol": resolved_sym,
            "side": side.capitalize(),
            "orderType": order_type.capitalize(),
            "qty": str(formatted_qty),
            "timeInForce": "GTC",
            "positionIdx": 0
        }

        if price is not None:
            order_params["price"] = str(self.format_price(symbol, price, category))

        if stop_loss is not None:
            order_params["stopLoss"] = str(self.format_price(symbol, stop_loss, category))

        if take_profit is not None:
            order_params["takeProfit"] = str(self.format_price(symbol, take_profit, category))

        logger.info(f"Submitting Order: {order_params}")
        return self.execute_with_retry(self.session.place_order, **order_params)
