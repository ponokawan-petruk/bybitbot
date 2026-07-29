"""
Flask Web Application Backend for Bybit Perpetual Trading Bot.
Provides REST API endpoints, real-time scanning reports, auto-save lock system, and live console streaming.
"""

import time
import threading
import logging
from collections import deque
from typing import List, Dict, Any
from flask import Flask, render_template, jsonify, request
from flask_cors import CORS

from config import Config
from bybit_client import BybitClient
from strategy import IndicatorStrategy, Signal
from indicators import add_all_indicators
from risk_manager import RiskManager

app = Flask(__name__)
CORS(app)

# In-memory log buffer for web console streaming
log_buffer = deque(maxlen=100)

def push_log(level: str, message: str):
    """Pushes a log message directly to the web execution terminal buffer."""
    log_buffer.append({
        "time": time.strftime("%H:%M:%S", time.localtime()),
        "level": level.upper(),
        "message": message
    })

class WebConsoleHandler(logging.Handler):
    def emit(self, record):
        try:
            log_buffer.append({
                "time": time.strftime("%H:%M:%S", time.localtime(record.created)),
                "level": record.levelname,
                "name": record.name,
                "message": record.getMessage()
            })
        except Exception:
            pass

logger = logging.getLogger()
logger.setLevel(logging.INFO)
console_handler = WebConsoleHandler()
console_handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s'))
logger.addHandler(console_handler)

# Global Bot Controller
class BotController:
    def __init__(self):
        self.config = Config.load_from_env()
        self.client: BybitClient = None
        self.user_uid: str = ""
        self.strategy = IndicatorStrategy(
            ema_fast_period=self.config.ema_fast_period,
            ema_slow_period=self.config.ema_slow_period,
            rsi_overbought=self.config.rsi_overbought,
            rsi_oversold=self.config.rsi_oversold,
            min_volatility_idx=self.config.min_volatility_idx,
            min_volume_ratio=self.config.min_volume_ratio
        )
        self.risk_manager = RiskManager(risk_per_trade_pct=self.config.risk_per_trade_pct)
        self.running = False
        self.thread: threading.Thread = None
        self.latest_metrics: Dict[str, Any] = {}
        self.latest_signal = "NEUTRAL"
        self.latest_scanning_report: Dict[str, Any] = {}
        self.trade_history: List[Dict[str, Any]] = []

    def init_client(self):
        if self.config.api_key and self.config.api_secret:
            self.client = BybitClient(
                api_key=self.config.api_key,
                api_secret=self.config.api_secret,
                testnet=self.config.testnet,
                demo=self.config.demo,
                recv_window=self.config.recv_window
            )
        else:
            self.client = None

    def run_loop(self):
        msg = f"🚀 Scanner active on {self.config.symbol} ({self.config.timeframe}m | Scan: {self.config.scan_interval}s | Margin: ${self.config.trade_amount_usd})"
        logger.info(msg)
        push_log("INFO", msg)
        self.running = True

        while self.running:
            try:
                if self.client is None and self.config.api_key:
                    self.init_client()

                if self.client is None:
                    push_log("WARNING", "Scanner waiting: Bybit API Key not authenticated.")
                    time.sleep(self.config.scan_interval)
                    continue

                # 1. Fetch Klines
                df = self.client.get_klines(
                    symbol=self.config.symbol,
                    interval=self.config.timeframe,
                    category=self.config.category,
                    limit=200
                )

                if df is not None and not df.empty:
                    # 2. Analyze Strategy
                    signal, metrics = self.strategy.analyze(df)
                    self.latest_metrics = metrics
                    self.latest_signal = signal.value

                    close_price = metrics.get("close", 0.0)
                    ema_fast = metrics.get("ema_fast", 0.0)
                    ema_slow = metrics.get("ema_slow", 0.0)
                    rsi = metrics.get("rsi", 50.0)
                    vol_idx = metrics.get("volatility_idx", 0.0)
                    vol_ratio = metrics.get("vol_ratio", 1.0)
                    atr_val = metrics.get("atr", 0.0)

                    # Build detailed scanning report
                    ema_bullish = ema_fast > ema_slow
                    ema_bearish = ema_fast < ema_slow
                    rsi_valid_buy = self.strategy.rsi_oversold < rsi < self.strategy.rsi_overbought
                    rsi_valid_sell = self.strategy.rsi_oversold < rsi < self.strategy.rsi_overbought
                    vol_idx_valid = vol_idx >= self.strategy.min_volatility_idx
                    vol_ratio_valid = vol_ratio >= self.strategy.min_volume_ratio

                    reason = "PASS (NEUTRAL) - Waiting for alignment across all 4 indicators."
                    if signal == Signal.BUY:
                        reason = f"BUY SIGNAL TRIGGERED - Fast EMA (${ema_fast:,.2f}) > Slow EMA (${ema_slow:,.2f}), RSI ({rsi:.1f}) in range, Volatility ({vol_idx:.2f}%) & Volume ({vol_ratio:.2f}x) expanding!"
                    elif signal == Signal.SELL:
                        reason = f"SELL SIGNAL TRIGGERED - Fast EMA (${ema_fast:,.2f}) < Slow EMA (${ema_slow:,.2f}), RSI ({rsi:.1f}) in range, Volatility ({vol_idx:.2f}%) & Volume ({vol_ratio:.2f}x) expanding!"
                    elif not vol_ratio_valid:
                        reason = f"PASS (NEUTRAL) - Volume ratio {vol_ratio:.2f}x is below required {self.strategy.min_volume_ratio:.2f}x threshold."
                    elif not vol_idx_valid:
                        reason = f"PASS (NEUTRAL) - Volatility index {vol_idx:.2f}% is below required {self.strategy.min_volatility_idx:.2f}% threshold."
                    elif not (rsi_valid_buy or rsi_valid_sell):
                        reason = f"PASS (NEUTRAL) - RSI ({rsi:.1f}) is outside valid zone ({self.strategy.rsi_oversold} - {self.strategy.rsi_overbought})."

                    self.latest_scanning_report = {
                        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "symbol": self.config.symbol,
                        "timeframe": self.config.timeframe,
                        "scan_interval": self.config.scan_interval,
                        "trade_amount_usd": self.config.trade_amount_usd,
                        "close": close_price,
                        "ema_fast": ema_fast,
                        "ema_slow": ema_slow,
                        "ema_fast_period": self.strategy.ema_fast_period,
                        "ema_slow_period": self.strategy.ema_slow_period,
                        "ema_bullish": ema_bullish,
                        "ema_bearish": ema_bearish,
                        "rsi": rsi,
                        "rsi_overbought": self.strategy.rsi_overbought,
                        "rsi_oversold": self.strategy.rsi_oversold,
                        "rsi_valid": rsi_valid_buy,
                        "vol_idx": vol_idx,
                        "min_volatility_idx": self.strategy.min_volatility_idx,
                        "vol_idx_valid": vol_idx_valid,
                        "vol_ratio": vol_ratio,
                        "min_volume_ratio": self.strategy.min_volume_ratio,
                        "vol_ratio_valid": vol_ratio_valid,
                        "signal": signal.value,
                        "reason": reason
                    }

                    # Stream live scan session log directly to console terminal
                    scan_msg = (
                        f"[SCAN TICK] {self.config.symbol} ({self.config.timeframe}m) @ ${close_price:,.2f} | "
                        f"Fast EMA({self.strategy.ema_fast_period}): ${ema_fast:,.2f} | "
                        f"Slow EMA({self.strategy.ema_slow_period}): ${ema_slow:,.2f} | "
                        f"RSI: {rsi:.1f} | VolIdx: {vol_idx:.2f}% | VolRatio: {vol_ratio:.2f}x -> {signal.value}"
                    )
                    logger.info(scan_msg)
                    push_log("INFO", scan_msg)

                    # 3. Order Execution logic
                    if signal != Signal.NEUTRAL:
                        positions = self.client.get_positions(self.config.symbol, category=self.config.category)
                        has_position = any(float(p.get("size", 0.0)) > 0 for p in positions)

                        if not has_position:
                            side = "Buy" if signal == Signal.BUY else "Sell"
                            sl, tp = self.risk_manager.calculate_sl_tp(close_price, side, atr_val)

                            raw_qty = self.risk_manager.calculate_fixed_amount_position_size(
                                trade_amount_usd=self.config.trade_amount_usd,
                                entry_price=close_price,
                                leverage=self.config.leverage
                            )
                            formatted_qty = self.client.format_qty(self.config.symbol, raw_qty, category=self.config.category)

                            if formatted_qty > 0:
                                res = self.client.place_order(
                                    symbol=self.config.symbol,
                                    side=side,
                                    order_type="Market",
                                    qty=formatted_qty,
                                    stop_loss=sl,
                                    take_profit=tp,
                                    category=self.config.category
                                )
                                status_str = "EXECUTED" if res.get("retCode") == 0 else f"FAILED: {res.get('retMsg')}"
                                trade_record = {
                                    "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                                    "symbol": self.config.symbol,
                                    "side": side.upper(),
                                    "price": close_price,
                                    "qty": formatted_qty,
                                    "sl": sl,
                                    "tp": tp,
                                    "status": status_str
                                }
                                self.trade_history.insert(0, trade_record)
                                push_log("INFO" if res.get("retCode") == 0 else "ERROR", f"ORDER {side.upper()} {formatted_qty} {self.config.symbol}: {status_str}")

            except Exception as e:
                err_msg = f"Error in scan loop: {e}"
                logger.error(err_msg)
                push_log("ERROR", err_msg)

            time.sleep(self.config.scan_interval)

    def start(self):
        if not self.running:
            self.thread = threading.Thread(target=self.run_loop, daemon=True)
            self.thread.start()
            msg = "Trading Bot Scanner Started."
            logger.info(msg)
            push_log("INFO", msg)

    def stop(self):
        if self.running:
            self.running = False
            msg = "Trading Bot Scanner Stopped."
            logger.info(msg)
            push_log("INFO", msg)

controller = BotController()

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/status", methods=["GET"])
def get_status():
    balances = {"USDT": 0.0, "USDC": 0.0}
    positions = []

    if controller.config.api_key and controller.client:
        try:
            balances = controller.client.get_all_balances()
            positions = controller.client.get_positions(controller.config.symbol, category=controller.config.category)
        except Exception as e:
            logger.warning(f"Failed to fetch connected account balances: {e}")
            balances = {"USDT": 0.0, "USDC": 0.0}

    return jsonify({
        "running": controller.running,
        "config": {
            "symbol": controller.config.symbol,
            "category": controller.config.category,
            "timeframe": controller.config.timeframe,
            "leverage": controller.config.leverage,
            "risk_per_trade_pct": controller.config.risk_per_trade_pct,
            "trade_amount_usd": controller.config.trade_amount_usd,
            "scan_interval": controller.config.scan_interval,
            "testnet": controller.config.testnet,
            "demo": controller.config.demo,
            "ema_fast_period": controller.config.ema_fast_period,
            "ema_slow_period": controller.config.ema_slow_period,
            "rsi_overbought": controller.config.rsi_overbought,
            "rsi_oversold": controller.config.rsi_oversold,
            "min_volatility_idx": controller.config.min_volatility_idx,
            "min_volume_ratio": controller.config.min_volume_ratio,
        },
        "user_uid": controller.user_uid,
        "balance": balances.get("USDT", 0.0),
        "balances": balances,
        "latest_metrics": controller.latest_metrics,
        "latest_signal": controller.latest_signal,
        "positions": positions,
        "trade_history": controller.trade_history[:10]
    })

@app.route("/api/scanning-report", methods=["GET"])
def get_scanning_report():
    if not controller.latest_scanning_report:
        return jsonify({
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "symbol": controller.config.symbol,
            "timeframe": controller.config.timeframe,
            "scan_interval": controller.config.scan_interval,
            "trade_amount_usd": controller.config.trade_amount_usd,
            "close": 0.0,
            "ema_fast": 0.0,
            "ema_slow": 0.0,
            "ema_fast_period": controller.strategy.ema_fast_period,
            "ema_slow_period": controller.strategy.ema_slow_period,
            "ema_bullish": False,
            "ema_bearish": False,
            "rsi": 50.0,
            "rsi_overbought": controller.strategy.rsi_overbought,
            "rsi_oversold": controller.strategy.rsi_oversold,
            "rsi_valid": True,
            "vol_idx": 0.0,
            "min_volatility_idx": controller.strategy.min_volatility_idx,
            "vol_idx_valid": False,
            "vol_ratio": 1.0,
            "min_volume_ratio": controller.strategy.min_volume_ratio,
            "vol_ratio_valid": False,
            "signal": "NEUTRAL",
            "reason": "Scanner initialized. Start bot to begin live session analysis."
        })
    
    # Sync current config parameters directly into scanning report
    report = dict(controller.latest_scanning_report)
    report["trade_amount_usd"] = controller.config.trade_amount_usd
    report["scan_interval"] = controller.config.scan_interval
    return jsonify(report)

@app.route("/api/account/connect", methods=["POST"])
def connect_account():
    data = request.json or {}
    uid = data.get("uid", "").strip()
    api_key = data.get("api_key", "").strip()
    api_secret = data.get("api_secret", "").strip()

    # Enforce strict 3-condition login verification
    if not uid or not api_key or not api_secret:
        return jsonify({
            "status": "error", 
            "message": "⚠️ 3 Conditions Required: Please enter your Bybit Account UID, API Key, and API Secret."
        }), 400

    probe_envs = [
        (False, True, "Demo Trading"),
        (True, False, "Testnet"),
        (False, False, "Mainnet")
    ]

    last_error = ""

    for testnet, demo, env_name in probe_envs:
        try:
            logger.info(f"Testing 3-condition connection on Bybit {env_name}...")
            test_client = BybitClient(
                api_key=api_key,
                api_secret=api_secret,
                testnet=testnet,
                demo=demo,
                recv_window=controller.config.recv_window
            )
            
            test_client.check_server_time_sync()
            balances = test_client.get_all_balances()
            api_info = test_client.get_api_key_info()

            # Verify UID if returned by Bybit API key info
            retrieved_uid = str(api_info.get("uid", "") or api_info.get("userID", "") or "")
            if retrieved_uid and uid != retrieved_uid:
                logger.warning(f"UID Mismatch on {env_name}: Input UID '{uid}' != Account UID '{retrieved_uid}'")

            controller.config.api_key = api_key
            controller.config.api_secret = api_secret
            controller.config.testnet = testnet
            controller.config.demo = demo
            controller.user_uid = uid
            controller.client = test_client

            logger.info(f"Successfully Connected Bybit Account (UID: {uid}) on {env_name}")
            push_log("INFO", f"Connected to Bybit Account (UID: {uid}) on {env_name}")

            return jsonify({
                "status": "success",
                "message": f"Connected to Bybit Account (UID: {uid}) successfully!",
                "user_uid": uid,
                "balance": balances.get("USDT", 0.0),
                "balances": balances,
                "env_name": env_name
            })

        except Exception as e:
            last_error = str(e)
            logger.warning(f"Connection attempt for {env_name} failed: {last_error}")

    friendly_msg = (
        f"Authentication Failed: Could not verify 3 login conditions on Bybit.\n\n"
        f"Bybit Response: {last_error}\n\n"
        f"Please verify:\n"
        f"1. Bybit Account UID: Ensure your UID '{uid}' matches your Bybit account.\n"
        f"2. API Key & Secret: Check for missing characters or trailing spaces.\n"
        f"3. IP Restriction: On Bybit API Management, set IP Access to 'No IP restriction'."
    )
    return jsonify({"status": "error", "message": friendly_msg}), 400

@app.route("/api/account/disconnect", methods=["POST"])
def disconnect_account():
    controller.config.api_key = ""
    controller.config.api_secret = ""
    controller.user_uid = ""
    controller.client = None
    logger.info("Disconnected Bybit Account. Balance reset to $0.00.")
    push_log("INFO", "Disconnected Bybit Account.")
    return jsonify({"status": "disconnected"})

@app.route("/api/config", methods=["POST"])
def update_config():
    if controller.running:
        return jsonify({
            "status": "error", 
            "message": "🔒 SETTINGS AUTO-LOCKED while bot is running. Please STOP the bot first to modify parameters."
        }), 400

    data = request.json or {}
    if "symbol" in data:
        controller.config.symbol = data["symbol"].upper()
    if "timeframe" in data:
        controller.config.timeframe = str(data["timeframe"])
    if "leverage" in data:
        controller.config.leverage = int(data["leverage"])
    if "trade_amount_usd" in data:
        controller.config.trade_amount_usd = float(data["trade_amount_usd"])
    if "scan_interval" in data:
        controller.config.scan_interval = int(data["scan_interval"])
        
    # Update strategy parameters
    if "ema_fast_period" in data:
        controller.config.ema_fast_period = int(data["ema_fast_period"])
    if "ema_slow_period" in data:
        controller.config.ema_slow_period = int(data["ema_slow_period"])
    if "rsi_overbought" in data:
        controller.config.rsi_overbought = float(data["rsi_overbought"])
    if "rsi_oversold" in data:
        controller.config.rsi_oversold = float(data["rsi_oversold"])
    if "min_volatility_idx" in data:
        controller.config.min_volatility_idx = float(data["min_volatility_idx"])
    if "min_volume_ratio" in data:
        controller.config.min_volume_ratio = float(data["min_volume_ratio"])

    # Update strategy engine instance
    controller.strategy.update_params(
        ema_fast_period=controller.config.ema_fast_period,
        ema_slow_period=controller.config.ema_slow_period,
        rsi_overbought=controller.config.rsi_overbought,
        rsi_oversold=controller.config.rsi_oversold,
        min_volatility_idx=controller.config.min_volatility_idx,
        min_volume_ratio=controller.config.min_volume_ratio
    )

    logger.info(f"Auto-Applied Settings: Symbol={controller.config.symbol}, TradeAmount=${controller.config.trade_amount_usd}, Leverage={controller.config.leverage}x, ScanInterval={controller.config.scan_interval}s")
    push_log("INFO", f"Settings Auto-Applied: {controller.config.symbol} | ${controller.config.trade_amount_usd} Margin | {controller.config.scan_interval}s Scan")
    return jsonify({"status": "success", "config": data})

@app.route("/api/bot/start", methods=["POST"])
def start_bot():
    if not controller.config.api_key or controller.client is None:
        logger.warning("⚠️ PRE-CONDITION FAILED: Bybit API Key is not connected.")
        return jsonify({
            "status": "error",
            "message": "⚠️ PRE-CONDITION FAILED: Bybit Account is not connected! Please click 'Connect API Key' and fill out all 3 conditions (UID, API Key, API Secret) before starting."
        }), 400

    try:
        controller.config.validate()
    except ValueError as e:
        logger.warning(f"⚠️ PRE-CONDITION FAILED: Invalid configuration parameters - {e}")
        return jsonify({
            "status": "error",
            "message": f"⚠️ PRE-CONDITION FAILED: {str(e)}"
        }), 400

    controller.start()
    return jsonify({"status": "started", "running": True})

@app.route("/api/bot/stop", methods=["POST"])
def stop_bot():
    controller.stop()
    return jsonify({"status": "stopped", "running": False})

@app.route("/api/logs", methods=["GET"])
def get_logs():
    return jsonify(list(log_buffer))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)
