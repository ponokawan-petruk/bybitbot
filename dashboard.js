/**
 * Bybit Perpetual Trading Bot Dashboard Controller
 * Real-Time Gauge Summary, Dynamic Parameter Sync, 3-Condition API Login, Client-Side Device Storage & Developer Donation Modal
 */

document.addEventListener("DOMContentLoaded", () => {
    let isBotRunning = false;
    let currentConnectedUid = null;

    // Helper for European/Indonesian decimal input handling (e.g. 0,15 -> 0.15)
    function parseDecimal(val, defaultVal = 0.0) {
        if (val === undefined || val === null || val === "") return defaultVal;
        const strVal = val.toString().replace(',', '.');
        const parsed = parseFloat(strVal);
        return isNaN(parsed) ? defaultVal : parsed;
    }

    // DOM Elements
    const toggleBotBtn = document.getElementById("toggleBotBtn");
    const botStatusDot = document.getElementById("botStatusDot");
    const botStatusText = document.getElementById("botStatusText");
    const walletUsdt = document.getElementById("walletUsdt");
    const walletUsdc = document.getElementById("walletUsdc");
    const settingsLockBanner = document.getElementById("settingsLockBanner");
    const controlInputsGroup = document.getElementById("controlInputsGroup");

    // Top 4 Gauge Elements & Dynamic Subtexts
    const gaugeSignal = document.getElementById("gaugeSignal");
    const gaugeVolIdx = document.getElementById("gaugeVolIdx");
    const gaugeVolIdxSub = document.getElementById("gaugeVolIdxSub");

    const gaugeRsi = document.getElementById("gaugeRsi");
    const gaugeRsiSub = document.getElementById("gaugeRsiSub");

    const gaugeVolRatio = document.getElementById("gaugeVolRatio");
    const gaugeVolRatioSub = document.getElementById("gaugeVolRatioSub");

    // Modal DOM Elements (API Login)
    const openApiModalBtn = document.getElementById("openApiModalBtn");
    const closeApiModalBtn = document.getElementById("closeApiModalBtn");
    const apiModal = document.getElementById("apiModal");
    const modalUid = document.getElementById("modalUid");
    const modalApiKey = document.getElementById("modalApiKey");
    const modalApiSecret = document.getElementById("modalApiSecret");
    const modalConnectBtn = document.getElementById("modalConnectBtn");
    const modalDisconnectBtn = document.getElementById("modalDisconnectBtn");
    const modalAlert = document.getElementById("modalAlert");
    const connectBtnText = document.getElementById("connectBtnText");

    // Modal DOM Elements (Developer Donation)
    const openDonateModalBtn = document.getElementById("openDonateModalBtn");
    const closeDonateModalBtn = document.getElementById("closeDonateModalBtn");
    const donateModal = document.getElementById("donateModal");
    const xrpAddressInput = document.getElementById("xrpAddressInput");
    const copyXrpAddressBtn = document.getElementById("copyXrpAddressBtn");
    const copyBtnText = document.getElementById("copyBtnText");

    // Form Controls
    const symbolSelect = document.getElementById("symbolSelect");
    const timeframeSelect = document.getElementById("timeframeSelect");
    const scanIntervalSelect = document.getElementById("scanIntervalSelect");
    const tradeAmountSelect = document.getElementById("tradeAmountSelect");
    const leverageSlider = document.getElementById("leverageSlider");
    const leverageVal = document.getElementById("leverageVal");

    // Strategy Tuning Inputs
    const emaFastInput = document.getElementById("emaFastInput");
    const emaSlowInput = document.getElementById("emaSlowInput");
    const rsiOversoldInput = document.getElementById("rsiOversoldInput");
    const rsiOverboughtInput = document.getElementById("rsiOverboughtInput");
    const volIdxInput = document.getElementById("volIdxInput");
    const volRatioInput = document.getElementById("volRatioInput");

    // Scanning Report Elements
    const reportTime = document.getElementById("reportTime");
    const decisionBanner = document.getElementById("decisionBanner");
    const decisionTag = document.getElementById("decisionTag");
    const decisionReason = document.getElementById("decisionReason");
    const reportSymbolLabel = document.getElementById("reportSymbolLabel");

    const reportEmaFast = document.getElementById("reportEmaFast");
    const reportEmaSlow = document.getElementById("reportEmaSlow");
    const reportEmaFastLabel = document.getElementById("reportEmaFastLabel");
    const reportEmaSlowLabel = document.getElementById("reportEmaSlowLabel");
    const emaPill = document.getElementById("emaPill");

    const reportRsi = document.getElementById("reportRsi");
    const reportRsiZone = document.getElementById("reportRsiZone");
    const rsiPill = document.getElementById("rsiPill");

    const reportVolIdx = document.getElementById("reportVolIdx");
    const reportMinVolIdx = document.getElementById("reportMinVolIdx");
    const volIdxPill = document.getElementById("volIdxPill");

    const reportVolRatio = document.getElementById("reportVolRatio");
    const reportMinVolRatio = document.getElementById("reportMinVolRatio");
    const volRatioPill = document.getElementById("volRatioPill");

    const consoleOutput = document.getElementById("consoleOutput");

    // Restore Client-Side Device Credentials if present in user's browser sessionStorage
    function loadLocalDeviceCredentials() {
        try {
            const saved = sessionStorage.getItem("bybit_user_creds");
            if (saved) {
                const creds = JSON.parse(saved);
                if (creds.uid) modalUid.value = creds.uid;
                if (creds.apiKey) modalApiKey.value = creds.apiKey;
                if (creds.apiSecret) modalApiSecret.value = creds.apiSecret;
            }
        } catch (e) {
            console.error("Error loading local device credentials:", e);
        }
    }

    loadLocalDeviceCredentials();

    // Auto-Lock Safety System
    function updateSafetyLock(running) {
        isBotRunning = running;
        const inputs = controlInputsGroup.querySelectorAll("input, select, button");

        if (running) {
            settingsLockBanner.style.display = "flex";
            inputs.forEach(input => input.disabled = true);
        } else {
            settingsLockBanner.style.display = "none";
            inputs.forEach(input => input.disabled = false);
        }
    }

    // Auto-Save Configuration Function with Flexible Decimal Parser
    async function autoSaveConfig() {
        if (isBotRunning) return;

        const payload = {
            symbol: symbolSelect.value,
            timeframe: timeframeSelect.value,
            scan_interval: parseInt(scanIntervalSelect.value),
            trade_amount_usd: parseDecimal(tradeAmountSelect.value, 10.0),
            leverage: parseInt(leverageSlider.value),
            ema_fast_period: parseInt(emaFastInput.value),
            ema_slow_period: parseInt(emaSlowInput.value),
            rsi_oversold: parseDecimal(rsiOversoldInput.value, 35.0),
            rsi_overbought: parseDecimal(rsiOverboughtInput.value, 65.0),
            min_volatility_idx: parseDecimal(volIdxInput.value, 0.10),
            min_volume_ratio: parseDecimal(volRatioInput.value, 1.10)
        };

        try {
            await fetch("/api/config", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            fetchScanningReport();
        } catch (e) {
            console.error("Error auto-saving config:", e);
        }
    }

    // Poll Bot Status
    async function fetchStatus() {
        try {
            const res = await fetch("/api/status");
            const data = await res.json();

            // Update Status & Safety Lock
            updateSafetyLock(data.running);

            if (isBotRunning) {
                botStatusDot.classList.add("active");
                botStatusText.innerText = "RUNNING";
                toggleBotBtn.className = "btn btn-stop";
                toggleBotBtn.innerHTML = '<i class="fa-solid fa-stop"></i> STOP BOT';
            } else {
                botStatusDot.classList.remove("active");
                botStatusText.innerText = "STOPPED";
                toggleBotBtn.className = "btn btn-start";
                toggleBotBtn.innerHTML = '<i class="fa-solid fa-play"></i> START BOT';
            }

            // Sync Connected Account UID Status
            if (data.user_uid) {
                currentConnectedUid = data.user_uid;
                connectBtnText.innerText = `Connected (UID: ${currentConnectedUid})`;
                openApiModalBtn.classList.add("connected");
                modalDisconnectBtn.style.display = "inline-block";
            }

            // Update Dual Balances
            const balances = data.balances || { USDT: 0.0, USDC: 0.0 };
            const usdt = balances.USDT || 0.0;
            const usdc = balances.USDC || 0.0;

            if (walletUsdt) walletUsdt.innerHTML = `$${usdt.toLocaleString('en-US', { minimumFractionDigits: 2 })} <small>USDT</small>`;
            if (walletUsdc) walletUsdc.innerHTML = `$${usdc.toLocaleString('en-US', { minimumFractionDigits: 2 })} <small>USDC</small>`;

            // Dynamic Config Sync for Top 4 Gauge Subtexts
            const cfg = data.config || {};
            const minVol = cfg.min_volatility_idx !== undefined ? cfg.min_volatility_idx : 0.10;
            const rsiOver = cfg.rsi_overbought !== undefined ? cfg.rsi_overbought : 65.0;
            const rsiUnder = cfg.rsi_oversold !== undefined ? cfg.rsi_oversold : 35.0;
            const minRatio = cfg.min_volume_ratio !== undefined ? cfg.min_volume_ratio : 1.10;

            if (gaugeVolIdxSub) gaugeVolIdxSub.innerText = `Min Threshold: ${minVol.toFixed(2)}%`;
            if (gaugeRsiSub) gaugeRsiSub.innerText = `Valid Zone: ${rsiUnder} - ${rsiOver}`;
            if (gaugeVolRatioSub) gaugeVolRatioSub.innerText = `Required: >= ${minRatio.toFixed(2)}x`;

            // Update Top 4 Gauge Cards Main Values
            const sig = data.latest_signal || "NEUTRAL";
            if (gaugeSignal) {
                gaugeSignal.innerText = sig;
                gaugeSignal.className = `gauge-value signal-${sig.toLowerCase()}`;
            }

            const metrics = data.latest_metrics || {};
            if (gaugeVolIdx) gaugeVolIdx.innerText = `${(metrics.volatility_idx || 0.0).toFixed(2)}%`;
            if (gaugeRsi) gaugeRsi.innerText = (metrics.rsi || 50.0).toFixed(1);
            if (gaugeVolRatio) gaugeVolRatio.innerText = `${(metrics.vol_ratio || 1.0).toFixed(2)}x`;

        } catch (e) {
            console.error("Error fetching bot status:", e);
        }
    }

    // Fetch live scanning report & sync all 4 checklist cards
    async function fetchScanningReport() {
        try {
            const res = await fetch("/api/scanning-report");
            const report = await res.json();
            if (!report) return;

            reportTime.innerText = `Last Scan: ${report.timestamp || 'Never'}`;
            reportSymbolLabel.innerText = `${report.symbol || 'BTCUSDT'} ${report.timeframe || '15'}m (Scan: ${report.scan_interval || 10}s | Trade Margin: $${report.trade_amount_usd || 10})`;

            // Update Decision Banner
            const sig = report.signal || "NEUTRAL";
            decisionTag.innerText = sig === "NEUTRAL" ? "PASS - NEUTRAL" : `${sig} TRIGGERED`;
            decisionBanner.className = `decision-banner ${sig}`;
            decisionReason.innerText = report.reason || "Scanner waiting for live market ticks.";

            // 1. EMA Checklist Card
            reportEmaFastLabel.innerText = report.ema_fast_period || 9;
            reportEmaSlowLabel.innerText = report.ema_slow_period || 21;
            reportEmaFast.innerText = `$${(report.ema_fast || 0).toLocaleString('en-US', { minimumFractionDigits: 2 })}`;
            reportEmaSlow.innerText = `$${(report.ema_slow || 0).toLocaleString('en-US', { minimumFractionDigits: 2 })}`;
            
            if (report.ema_bullish) {
                emaPill.innerText = "UPTREND (BULLISH)";
                emaPill.className = "status-pill pass";
            } else if (report.ema_bearish) {
                emaPill.innerText = "DOWNTREND (BEARISH)";
                emaPill.className = "status-pill fail";
            } else {
                emaPill.innerText = "FLAT";
                emaPill.className = "status-pill";
            }

            // 2. RSI Checklist Card
            reportRsi.innerText = (report.rsi || 50.0).toFixed(1);
            reportRsiZone.innerText = `${report.rsi_oversold || 35.0} - ${report.rsi_overbought || 65.0}`;
            if (report.rsi_valid) {
                rsiPill.innerText = "VALID RANGE";
                rsiPill.className = "status-pill pass";
            } else {
                rsiPill.innerText = "EXHAUSTED";
                rsiPill.className = "status-pill fail";
            }

            // 3. Volatility Index Checklist Card
            if (reportVolIdx) reportVolIdx.innerText = `${(report.vol_idx || 0.0).toFixed(2)}%`;
            if (reportMinVolIdx) reportMinVolIdx.innerText = `${(report.min_volatility_idx || 0.10).toFixed(2)}%`;
            if (volIdxPill) {
                if (report.vol_idx_valid) {
                    volIdxPill.innerText = "SUFFICIENT";
                    volIdxPill.className = "status-pill pass";
                } else {
                    volIdxPill.innerText = "TOO LOW";
                    volIdxPill.className = "status-pill fail";
                }
            }

            // 4. Volume Ratio Checklist Card
            if (reportVolRatio) reportVolRatio.innerText = `${(report.vol_ratio || 1.0).toFixed(2)}x`;
            if (reportMinVolRatio) reportMinVolRatio.innerText = `${(report.min_volume_ratio || 1.10).toFixed(2)}x`;
            if (volRatioPill) {
                if (report.vol_ratio_valid) {
                    volRatioPill.innerText = "EXPANDING";
                    volRatioPill.className = "status-pill pass";
                } else {
                    volRatioPill.innerText = "LOW VOLUME";
                    volRatioPill.className = "status-pill fail";
                }
            }

        } catch (e) {
            console.error("Error fetching scanning report:", e);
        }
    }

    // Modal Control Functions (API Modal)
    function openModal() {
        apiModal.classList.add("active");
        modalAlert.style.display = "none";
    }

    function closeModal() {
        apiModal.classList.remove("active");
    }

    function showModalAlert(message, type = "info") {
        modalAlert.className = `alert alert-${type}`;
        modalAlert.innerText = message;
        modalAlert.style.display = "block";
    }

    // Modal Control Functions (Donation Modal)
    function openDonateModal() {
        donateModal.classList.add("active");
    }

    function closeDonateModal() {
        donateModal.classList.remove("active");
    }

    // Copy XRP Address to Clipboard
    copyXrpAddressBtn.addEventListener("click", () => {
        const address = xrpAddressInput.value;
        navigator.clipboard.writeText(address).then(() => {
            copyXrpAddressBtn.classList.add("copied");
            copyBtnText.innerText = "Copied!";
            setTimeout(() => {
                copyXrpAddressBtn.classList.remove("copied");
                copyBtnText.innerText = "Copy";
            }, 2000);
        }).catch(err => {
            console.error("Failed to copy address:", err);
            xrpAddressInput.select();
            document.execCommand("copy");
            copyBtnText.innerText = "Copied!";
        });
    });

    // 3-Condition API Login Handler with Local Device SessionStorage
    modalConnectBtn.addEventListener("click", async () => {
        const uid = modalUid.value.trim();
        const apiKey = modalApiKey.value.trim();
        const apiSecret = modalApiSecret.value.trim();

        if (!uid || !apiKey || !apiSecret) {
            showModalAlert("⚠️ All 3 conditions are required: Please enter your Bybit Account UID, API Key, and API Secret.", "danger");
            return;
        }

        modalConnectBtn.disabled = true;
        modalConnectBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Verifying 3 Conditions...';
        showModalAlert("Verifying UID & testing Bybit API credentials...", "info");

        try {
            const res = await fetch("/api/account/connect", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    uid: uid,
                    api_key: apiKey,
                    api_secret: apiSecret
                })
            });

            const data = await res.json();

            if (res.ok && data.status === "success") {
                currentConnectedUid = uid;
                connectBtnText.innerText = `Connected (UID: ${uid})`;
                openApiModalBtn.classList.add("connected");

                // Save credentials ONLY on user's local browser device (sessionStorage)
                sessionStorage.setItem("bybit_user_creds", JSON.stringify({
                    uid: uid,
                    apiKey: apiKey,
                    apiSecret: apiSecret
                }));

                showModalAlert(data.message || `Connected successfully!`, "success");
                modalDisconnectBtn.style.display = "inline-block";

                setTimeout(() => {
                    closeModal();
                    fetchStatus();
                }, 1400);
            } else {
                showModalAlert(data.message || "Failed to verify 3 conditions with Bybit account.", "danger");
            }
        } catch (e) {
            showModalAlert(`Network Error: ${e.message}`, "danger");
        } finally {
            modalConnectBtn.disabled = false;
            modalConnectBtn.innerHTML = "Connect & Verify Account";
        }
    });

    // Disconnect Handler - Clears Local Device Storage & Resets Memory
    modalDisconnectBtn.addEventListener("click", async () => {
        await fetch("/api/account/disconnect", { method: "POST" });
        currentConnectedUid = null;
        connectBtnText.innerText = "Connect API Key";
        openApiModalBtn.classList.remove("connected");
        modalUid.value = "";
        modalApiKey.value = "";
        modalApiSecret.value = "";
        
        // Remove credentials from user's local browser device
        sessionStorage.removeItem("bybit_user_creds");

        modalDisconnectBtn.style.display = "none";
        if (walletUsdt) walletUsdt.innerHTML = "$0.00 <small>USDT</small>";
        if (walletUsdc) walletUsdc.innerHTML = "$0.00 <small>USDC</small>";
        showModalAlert("Account disconnected.", "info");
        fetchStatus();
    });

    // Fetch Console Log Messages
    async function fetchLogs() {
        try {
            const res = await fetch("/api/logs");
            const logs = await res.json();
            if (!logs || logs.length === 0) return;

            consoleOutput.innerHTML = logs.map(l => `
                <div class="log-entry ${l.level}">
                    <span class="log-time">[${l.time}]</span>
                    <span class="log-msg">${l.message}</span>
                </div>
            `).join('');

            consoleOutput.scrollTop = consoleOutput.scrollHeight;
        } catch (e) {
            console.error("Error fetching logs:", e);
        }
    }

    // Modal Triggers for API Key Modal
    openApiModalBtn.addEventListener("click", openModal);
    closeApiModalBtn.addEventListener("click", closeModal);
    apiModal.addEventListener("click", (e) => {
        if (e.target === apiModal) closeModal();
    });

    // Modal Triggers for Developer Donation Modal
    openDonateModalBtn.addEventListener("click", openDonateModal);
    closeDonateModalBtn.addEventListener("click", closeDonateModal);
    donateModal.addEventListener("click", (e) => {
        if (e.target === donateModal) closeDonateModal();
    });

    // Control Handlers
    toggleBotBtn.addEventListener("click", async () => {
        const endpoint = isBotRunning ? "/api/bot/stop" : "/api/bot/start";
        const res = await fetch(endpoint, { method: "POST" });
        const data = await res.json();
        if (!res.ok) {
            alert(data.message || "Failed to toggle bot status.");
        }
        fetchStatus();
        fetchScanningReport();
    });

    leverageSlider.addEventListener("input", (e) => {
        leverageVal.innerText = `${e.target.value}x`;
        autoSaveConfig();
    });

    // Auto-Save Event Listeners for All Form Inputs
    document.querySelectorAll(".auto-save").forEach(elem => {
        elem.addEventListener("change", autoSaveConfig);
        elem.addEventListener("keyup", autoSaveConfig);
    });

    // Initial Load & Interval Loop (3s update)
    fetchStatus();
    fetchScanningReport();
    fetchLogs();

    setInterval(fetchStatus, 3000);
    setInterval(fetchScanningReport, 3000);
    setInterval(fetchLogs, 3000);
});
