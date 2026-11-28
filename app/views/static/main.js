
const API = "";
let token = localStorage.getItem("token") || null,
currentUser = JSON.parse(localStorage.getItem("user") || "null");
let charts = {};
let paperTraderRefreshTimer = null;

// ── Navegación ───────────────────────────────────────────
function show(name, el) {
document
    .querySelectorAll(".section")
    .forEach((s) => s.classList.remove("active"));
document
    .querySelectorAll(".nav-item")
    .forEach((n) => n.classList.remove("active"));
document.getElementById("section-" + name).classList.add("active");
if (el) el.classList.add("active");
const loaders = {
    dashboard: loadDashboard,
    backtest: () => {
    loadResults();
    loadStrategies();
    },
    portfolio: loadPortfolios,
    usuarios: loadUsers,
    roles: loadRoles,
    audit: loadAudit,
    eventos: loadEvents,
};
if (loaders[name]) loaders[name]();
}

// ── Toast ────────────────────────────────────────────────
function toast(msg, type = "success") {
const t = document.getElementById("toast");
t.textContent = msg;
t.className = "show " + type;
setTimeout(() => (t.className = ""), 3000);
}

// ── API helper ───────────────────────────────────────────
async function api(path, method = "GET", body = null) {
const headers = { "Content-Type": "application/json" };
if (token) headers["Authorization"] = "Bearer " + token;
const opts = { method, headers };
if (body) opts.body = JSON.stringify(body);
const res = await fetch(API + path, opts);

// Manejar respuestas no JSON (p.ej. HTML de error) para evitar
// "Unexpected token '<'" al parsear.
const ct = res.headers.get("content-type") || "";
let data = null;
if (ct.includes("application/json")) {
    data = await res.json();
} else {
    const text = await res.text();
    if (!text) {
    data = {};
    } else {
    // Intentar parsear JSON por si acaso, si falla, envolver en error
    try {
        data = JSON.parse(text);
    } catch (e) {
        data = { error: text };
    }
    }
}

if (!res.ok)
    throw new Error(data.error || data.msg || "Error " + res.status);
return data;
}

// ── Auth ─────────────────────────────────────────────────
async function login() {
const username = document.getElementById("l-user").value;
const password = document.getElementById("l-pass").value;
const err = document.getElementById("l-err");
try {
    const data = await fetch(API + "/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
    }).then((r) => r.json());
    if (data.error || data.msg) throw new Error(data.error || data.msg);
    token = data.access_token;
    currentUser = data.user;

    // Persistir token y usuario para evitar logout en refresh
    localStorage.setItem("token", token);
    localStorage.setItem("user", JSON.stringify(currentUser));

    document.getElementById("login-overlay").style.display = "none";
    document.getElementById("user-badge").textContent =
    currentUser.username + " · " + currentUser.role;
    if (currentUser.role !== "admin") {
    document.getElementById("nav-users").style.display = "none";
    document.getElementById("nav-roles").style.display = "none";
    }
    loadDashboard();
} catch (e) {
    err.textContent = e.message;
    err.style.display = "block";
}
}

async function logout() {
try {
    if (token) {
    // Llamar al endpoint para revocar la sesión en servidor
    await fetch(API + "/auth/logout", {
        method: "POST",
        headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + token,
        },
    });
    }
} catch (e) {
    console.warn("Logout request failed", e);
} finally {
    if (paperTraderRefreshTimer) {
    clearInterval(paperTraderRefreshTimer);
    paperTraderRefreshTimer = null;
    }
    token = null;
    currentUser = null;
    localStorage.removeItem("token");
    localStorage.removeItem("user");
    document.getElementById("login-overlay").style.display = "flex";
}
}

// Restaurar sesión al cargar la página
async function initAuth() {
if (!token) return;
try {
    // Validar token pidiendo /auth/me
    const me = await api("/auth/me");
    currentUser = me;
    localStorage.setItem("user", JSON.stringify(currentUser));
    document.getElementById("login-overlay").style.display = "none";
    document.getElementById("user-badge").textContent =
    currentUser.username + " · " + currentUser.role;
    if (currentUser.role !== "admin") {
    document.getElementById("nav-users").style.display = "none";
    document.getElementById("nav-roles").style.display = "none";
    }
    loadDashboard();
} catch (e) {
    // Token inválido o expirado
    localStorage.removeItem("token");
    localStorage.removeItem("user");
    token = null;
    currentUser = null;
    document.getElementById("login-overlay").style.display = "flex";
}
}

// Ejecutar restauración al inicio
window.addEventListener("load", () => {
initAuth();
});

// ── Dashboard ────────────────────────────────────────────
async function loadDashboard() {
try {
    loadPaperTraderChart();
    if (!paperTraderRefreshTimer) {
    paperTraderRefreshTimer = setInterval(() => {
        if (document.getElementById("section-dashboard").classList.contains("active")) {
        loadPaperTraderChart();
        }
    }, 60000);
    }

    // Portafolio
    const pfs = await api("/portfolio/");
    if (pfs.length) {
    const pf = pfs[0];
    document.getElementById("m-equity").textContent =
        "$" + Number(pf.total_equity).toFixed(2);
    const pnl = (pf.total_equity / pf.initial_cash - 1) * 100;
    const pnlEl = document.getElementById("m-pnl");
    pnlEl.textContent = (pnl >= 0 ? "+" : "") + pnl.toFixed(2) + "%";
    pnlEl.className = "metric-val " + (pnl >= 0 ? "g" : "r");

    // Posiciones
    const det = await api("/portfolio/" + pf.id);
    const tbody = document.getElementById("t-positions");
    tbody.innerHTML =
        (det.positions || [])
        .map(
            (p) => `
<tr>
    <td>${p.symbol}</td>
    <td>${p.asset_type || "—"}</td>
    <td>${Number(p.units).toFixed(4)}</td>
    <td>$${Number(p.avg_price).toFixed(2)}</td>
    <td>$${Number(p.current_value).toFixed(2)}</td>
</tr>`,
        )
        .join("") ||
        '<tr><td colspan="4" style="color:#64748b;text-align:center">Sin posiciones</td></tr>';

    // Equity chart
    const hist = await api("/portfolio/" + pf.id + "/history");
    renderEquityChart(hist);
    }

    // BTC precios
    const btc = await api("/portfolio/prices/BTC-USDT?limit=60");
    renderBTCChart(btc);

    // Usuarios
    try {
    const users = await api("/users/");
    document.getElementById("m-users").textContent = users.length;
    } catch {}

    // Mejor modelo
    try {
    const results = await api("/backtest/results?limit=10");
    if (results.length) {
        const best = results.reduce((a, b) =>
        (b.sharpe || 0) > (a.sharpe || 0) ? b : a,
        );
        document.getElementById("m-best").textContent =
        best.strategy_name || "ID " + best.strategy_id;
    }
    } catch {}

    document.getElementById("dash-sub").textContent =
    "Actualizado: " + new Date().toLocaleString();
} catch (e) {
    console.error(e);
}
}

function renderEquityChart(hist) {
const ctx = document.getElementById("chart-equity").getContext("2d");
if (charts.equity) charts.equity.destroy();
charts.equity = new Chart(ctx, {
    type: "line",
    data: {
    labels: hist.map((h) => h.date),
    datasets: [
        {
        data: hist.map((h) => h.equity),
        borderColor: "#7c6af7",
        backgroundColor: "rgba(124,106,247,.1)",
        borderWidth: 2,
        fill: true,
        tension: 0.3,
        pointRadius: 2,
        },
    ],
    },
    options: {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
        x: {
        grid: { display: false },
        ticks: { font: { size: 10 }, maxTicksLimit: 6 },
        },
        y: {
        grid: { color: "rgba(255,255,255,.05)" },
        ticks: { font: { size: 10 } },
        },
    },
    },
});
}

function renderBTCChart(prices) {
const ctx = document.getElementById("chart-btc").getContext("2d");
if (charts.btc) charts.btc.destroy();
const closes = prices.map((p) => p.close);
charts.btc = new Chart(ctx, {
    type: "line",
    data: {
    labels: prices.map((p) => p.date),
    datasets: [
        {
        data: closes,
        borderColor: "#f59e0b",
        backgroundColor: "rgba(245,158,11,.08)",
        borderWidth: 2,
        fill: true,
        tension: 0.3,
        pointRadius: 0,
        },
    ],
    },
    options: {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
        x: {
        grid: { display: false },
        ticks: { font: { size: 10 }, maxTicksLimit: 6 },
        },
        y: {
        grid: { color: "rgba(255,255,255,.05)" },
        ticks: { font: { size: 10 } },
        },
    },
    },
});
}

async function loadPaperTraderChart() {
const status = document.getElementById("paper-trader-status");
try {
    const data = await api("/backtest/paper-trader");
    const history = data.equity_history || [];
    if (!history.length) {
    status.textContent = "Sin datos de equity";
    if (charts.paperTrader) charts.paperTrader.destroy();
    return;
    }

    const ctx = document.getElementById("chart-paper-trader").getContext("2d");
    if (charts.paperTrader) charts.paperTrader.destroy();
    charts.paperTrader = new Chart(ctx, {
    type: "line",
    data: {
        labels: history.map((point) => point.date),
        datasets: [{
        label: "Equity",
        data: history.map((point) => Number(point.equity)),
        borderColor: "#34d399",
        backgroundColor: "rgba(52,211,153,.1)",
        borderWidth: 2,
        fill: true,
        tension: 0.25,
        pointRadius: 0,
        }],
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
        legend: { labels: { color: "#94a3b8", font: { size: 11 } } },
        },
        scales: {
        x: {
            grid: { display: false },
            ticks: { color: "#64748b", font: { size: 10 }, maxTicksLimit: 6 },
        },
        y: {
            grid: { color: "rgba(255,255,255,.05)" },
            ticks: { color: "#64748b", font: { size: 10 } },
        },
        },
    },
    });
    status.textContent = "Último dato: " + (data.updated_at || "—");
} catch (e) {
    status.textContent = e.message || "Paper trader no disponible";
    if (charts.paperTrader) {
    charts.paperTrader.destroy();
    charts.paperTrader = null;
    }
}
}

// ── Backtest ─────────────────────────────────────────────
function getBacktestSymbols() {
const symbols = document
    .getElementById("bt-symbols")
    .value.split(",")
    .map((symbol) => symbol.trim())
    .filter(Boolean);
if (!symbols.length) throw new Error("Indica al menos un símbolo para probar");
return symbols;
}

async function runCompare() {
const btn = document.getElementById("btn-compare");
const loading = document.getElementById("compare-loading");
btn.disabled = true;
btn.textContent = "Ejecutando...";
loading.style.display = "block";
document.getElementById("compare-cards").style.display = "none";
document.getElementById("card-chart-compare").style.display = "none";

try {
    const results = await api("/backtest/compare", "POST", {
    symbols: getBacktestSymbols(),
    });
    renderCompareCards(results);
    renderCompareChart(results);
    await loadResults();
    toast("Backtest completado");
} catch (e) {
    toast(e.message, "error");
} finally {
    btn.disabled = false;
    btn.textContent = "Ejecutar backtest";
    loading.style.display = "none";
}
}

function metricValue(result, ...keys) {
for (const key of keys) {
    if (result[key] !== undefined && result[key] !== null) {
    return Number(result[key]);
    }
}
return NaN;
}

function renderCompareCards(results) {
if (!results.length) {
    toast("El backtest no devolvió resultados", "error");
    return;
}
const best = results.reduce((a, b) =>
    metricValue(b, "Sharpe", "sharpe") > metricValue(a, "Sharpe", "sharpe") ? b : a,
);
const cards = document.getElementById("compare-cards");
cards.style.display = "grid";
const colors = { positive: "#34d399", negative: "#f87171" };
cards.innerHTML = results
    .map((r) => {
    const cagr = metricValue(r, "CAGR", "cagr");
    const sharpe = metricValue(r, "Sharpe", "sharpe");
    const maxDrawdown = metricValue(r, "Max Drawdown", "max_dd");
    const days = metricValue(r, "N Days", "n_days");
    return `
<div class="compare-card ${r.name === best.name ? "best" : ""}">
${r.name === best.name ? '<div style="font-size:10px;color:#34d399;margin-bottom:6px">★ MEJOR SHARPE</div>' : ""}
<div class="compare-name">${r.name}</div>
<div class="compare-metric">
<div class="val" style="color:${cagr >= 0 ? colors.positive : colors.negative}">
    ${Number.isFinite(cagr) ? (cagr * 100).toFixed(1) + "%" : "—"}
</div>
<div class="lbl">CAGR</div>
</div>
<div class="compare-metric">
<div class="val" style="color:${sharpe >= 1 ? colors.positive : "#f59e0b"}">
    ${Number.isFinite(sharpe) ? sharpe.toFixed(2) : "—"}
</div>
<div class="lbl">Sharpe</div>
</div>
<div class="compare-metric">
<div class="val r">${Number.isFinite(maxDrawdown) ? (maxDrawdown * 100).toFixed(1) + "%" : "—"}</div>
<div class="lbl">Max DD</div>
</div>
<div class="compare-metric">
<div class="val" style="color:#94a3b8">${Number.isFinite(days) ? days + "d" : "—"}</div>
<div class="lbl">Días</div>
</div>
</div>`;
    })
    .join("");
}

function renderCompareChart(results) {
document.getElementById("card-chart-compare").style.display = "block";
const ctx = document.getElementById("chart-compare").getContext("2d");
if (charts.compare) charts.compare.destroy();
const colors = ["#7c6af7", "#34d399", "#f59e0b", "#f87171"];
charts.compare = new Chart(ctx, {
    type: "bar",
    data: {
    labels: results.map((r) => r.name),
    datasets: [
        {
        label: "CAGR",
        data: results.map((r) => +(metricValue(r, "CAGR", "cagr") * 100).toFixed(2)),
        backgroundColor: colors.map((c) => c + "99"),
        borderColor: colors,
        borderWidth: 1,
        borderRadius: 4,
        },
        {
        label: "Sharpe × 10",
        data: results.map((r) => +(metricValue(r, "Sharpe", "sharpe") * 10).toFixed(2)),
        backgroundColor: "rgba(96,165,250,.3)",
        borderColor: "#60a5fa",
        borderWidth: 1,
        borderRadius: 4,
        type: "line",
        yAxisID: "y1",
        },
    ],
    },
    options: {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
        legend: { labels: { color: "#94a3b8", font: { size: 11 } } },
    },
    scales: {
        x: {
        grid: { display: false },
        ticks: { color: "#64748b", font: { size: 10 } },
        },
        y: {
        grid: { color: "rgba(255,255,255,.05)" },
        ticks: { color: "#64748b", font: { size: 10 } },
        title: {
            display: true,
            text: "CAGR %",
            color: "#64748b",
            font: { size: 10 },
        },
        },
        y1: {
        position: "right",
        grid: { display: false },
        ticks: { color: "#60a5fa", font: { size: 10 } },
        title: {
            display: true,
            text: "Sharpe ×10",
            color: "#60a5fa",
            font: { size: 10 },
        },
        },
    },
    },
});
}

async function loadResults() {
try {
    const results = await api("/backtest/results?limit=20");
    document.getElementById("t-results").innerHTML = results
    .map(
        (r) => `
<tr>
<td>${r.strategy_name || "ID " + r.strategy_id}</td>
<td class="${r.cagr >= 0 ? "g" : "r"}">${r.cagr !== null ? (r.cagr * 100).toFixed(2) + "%" : "—"}</td>
<td class="${r.sharpe >= 1 ? "g" : ""}">${r.sharpe !== null ? r.sharpe.toFixed(3) : "—"}</td>
<td class="r">${r.max_dd !== null ? (r.max_dd * 100).toFixed(2) + "%" : "—"}</td>
<td>${r.calmar !== null ? r.calmar.toFixed(3) : "—"}</td>
<td>${r.n_days || "—"}</td>
<td style="color:#64748b;font-size:11px">${r.run_at ? r.run_at.slice(0, 16) : "—"}</td>
</tr>`,
    )
    .join("");
    if (!results.length) {
    document.getElementById("t-results").innerHTML =
        '<tr><td colspan="7" style="color:#64748b;text-align:center">Sin resultados guardados</td></tr>';
    }
} catch (e) {
    toast(e.message, "error");
}
}

const scenarioColors = ["#7c6af7", "#34d399", "#f59e0b", "#f87171"];

async function runWalkForward() {
const button = document.getElementById("btn-walk-forward");
button.disabled = true;
button.textContent = "Calculando...";
try {
    const scenarios = await api("/backtest/walk-forward", "POST", {
    symbols: getBacktestSymbols(),
    });
    if (!scenarios.length) {
    throw new Error("No se generaron ventanas walk-forward con los datos disponibles");
    }
    renderWalkForward(scenarios);
} catch (e) {
    toast(e.message, "error");
} finally {
    button.disabled = false;
    button.textContent = "Ejecutar walk-forward";
}
}

function renderWalkForward(scenarios) {
const windowsByScenario = scenarios.map((scenario) => scenario.per_window || []);
const windowCount = Math.max(...windowsByScenario.map((windows) => windows.length));
if (!windowCount) {
    throw new Error("El walk-forward no devolvió métricas por ventana");
}
const labels = Array.from({ length: windowCount }, (_, index) => `Ventana ${index + 1}`);
const cagrDatasets = scenarios.map((scenario, index) => ({
    label: scenario.scenario,
    data: windowsByScenario[index].map((windowResult) =>
    metricValue(windowResult, "CAGR", "cagr") * 100
    ),
    backgroundColor: scenarioColors[index % scenarioColors.length] + "99",
    borderColor: scenarioColors[index % scenarioColors.length],
    borderWidth: 1,
    borderRadius: 3,
}));
const sharpeDatasets = scenarios.map((scenario, index) => ({
    label: scenario.scenario,
    data: windowsByScenario[index].map((windowResult) =>
    metricValue(windowResult, "Sharpe", "sharpe")
    ),
    borderColor: scenarioColors[index % scenarioColors.length],
    backgroundColor: scenarioColors[index % scenarioColors.length],
    borderWidth: 2,
    tension: 0.25,
    pointRadius: 3,
    spanGaps: true,
}));

document.getElementById("walk-forward-results").style.display = "block";
if (charts.walkForwardCagr) charts.walkForwardCagr.destroy();
if (charts.walkForwardSharpe) charts.walkForwardSharpe.destroy();
charts.walkForwardCagr = new Chart(
    document.getElementById("chart-wf-cagr").getContext("2d"),
    {
    type: "bar",
    data: { labels, datasets: cagrDatasets },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
        legend: { labels: { color: "#94a3b8", font: { size: 10 } } },
        },
        scales: {
        x: { grid: { display: false }, ticks: { color: "#64748b" } },
        y: {
            grid: { color: "rgba(255,255,255,.05)" },
            ticks: { color: "#64748b", callback: (value) => value + "%" },
        },
        },
    },
    },
);
charts.walkForwardSharpe = new Chart(
    document.getElementById("chart-wf-sharpe").getContext("2d"),
    {
    type: "line",
    data: { labels, datasets: sharpeDatasets },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
        legend: { labels: { color: "#94a3b8", font: { size: 10 } } },
        },
        scales: {
        x: { grid: { display: false }, ticks: { color: "#64748b" } },
        y: { grid: { color: "rgba(255,255,255,.05)" }, ticks: { color: "#64748b" } },
        },
    },
    },
);
}

async function runMonteCarlo() {
const button = document.getElementById("btn-montecarlo");
button.disabled = true;
button.textContent = "Simulando...";
try {
    const result = await api("/backtest/montecarlo", "POST", {
    symbols: getBacktestSymbols(),
    simulations: 1000,
    block_size: 20,
    });
    renderMonteCarlo(result);
} catch (e) {
    toast(e.message, "error");
} finally {
    button.disabled = false;
    button.textContent = "Ejecutar simulación";
}
}

function renderMonteCarlo(result) {
const outcomes = result.final_equities || [];
if (!outcomes.length) {
    throw new Error("La simulación no devolvió resultados para graficar");
}
const binCount = Math.min(30, outcomes.length);
const min = Math.min(...outcomes);
const max = Math.max(...outcomes);
const width = (max - min) / binCount || 1;
const bins = Array(binCount).fill(0);
outcomes.forEach((value) => {
    const index = Math.min(binCount - 1, Math.floor((value - min) / width));
    bins[index] += 1;
});
const labels = bins.map((_, index) => {
    const lower = min + index * width;
    const upper = lower + width;
    return `$${Math.round(lower).toLocaleString("es-CO")}–$${Math.round(upper).toLocaleString("es-CO")}`;
});
const money = (value) =>
    "$" + Number(value).toLocaleString("es-CO", { maximumFractionDigits: 0 });
const markers = [
    { value: result.p5, label: "P5", color: "#f87171" },
    { value: result.mean, label: "Media", color: "#60a5fa" },
    { value: result.p95, label: "P95", color: "#34d399" },
].map((marker) => ({
    ...marker,
    index: Math.min(binCount - 1, Math.max(0, Math.floor((marker.value - min) / width))),
}));

document.getElementById("montecarlo-summary").textContent =
    `${result.simulations} simulaciones · P5 ${money(result.p5)} · Media ${money(result.mean)} · P95 ${money(result.p95)}`;
document.getElementById("montecarlo-results").style.display = "block";
if (charts.monteCarlo) charts.monteCarlo.destroy();
const percentileMarkerPlugin = {
    id: "percentileMarkers",
    afterDraw(chart, args, options) {
    const x = chart.scales.x;
    const area = chart.chartArea;
    if (!x || !area) return;
    const context = chart.ctx;
    options.markers.forEach((marker) => {
        const pixel = x.getPixelForValue(marker.index);
        context.save();
        context.strokeStyle = marker.color;
        context.fillStyle = marker.color;
        context.setLineDash([4, 4]);
        context.beginPath();
        context.moveTo(pixel, area.top);
        context.lineTo(pixel, area.bottom);
        context.stroke();
        context.setLineDash([]);
        context.font = "11px system-ui";
        context.fillText(marker.label, pixel + 3, area.top + 14);
        context.restore();
    });
    },
};
charts.monteCarlo = new Chart(
    document.getElementById("chart-montecarlo").getContext("2d"),
    {
    type: "bar",
    data: {
        labels,
        datasets: [{
        label: "Simulaciones",
        data: bins,
        backgroundColor: "rgba(124,106,247,.55)",
        borderColor: "#7c6af7",
        borderWidth: 1,
        borderRadius: 3,
        }],
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
        legend: { display: false },
        percentileMarkers: { markers },
        },
        scales: {
        x: {
            grid: { display: false },
            ticks: { color: "#64748b", maxRotation: 45, minRotation: 45, maxTicksLimit: 8 },
        },
        y: { grid: { color: "rgba(255,255,255,.05)" }, ticks: { color: "#64748b" } },
        },
    },
    plugins: [percentileMarkerPlugin],
    },
);
}

async function loadStrategies() {
try {
    const strats = await api("/backtest/strategies");
    document.getElementById("t-strategies").innerHTML = strats
    .map(
        (s) => `
<tr>
<td>${s.name}</td>
<td style="font-size:11px;color:#64748b">${JSON.stringify(s.config)}</td>
</tr>`,
    )
    .join("");
} catch (e) {}
}

async function saveStrategy() {
try {
    await api("/backtest/strategies", "POST", {
    name: document.getElementById("s-name").value,
    description: document.getElementById("s-desc").value,
    config: {
        use_regime: document.getElementById("s-regime").value === "true",
        use_vol_target: document.getElementById("s-vol").value === "true",
    },
    });
    toast("Estrategia guardada");
    loadStrategies();
} catch (e) {
    toast(e.message, "error");
}
}

// ── Portafolio ───────────────────────────────────────────
async function loadPortfolios() {
try {
    const pfs = await api("/portfolio/");
    document.getElementById("t-portfolios").innerHTML = pfs
    .map(
        (p) => `
<tr>
<td>${p.id}</td>
<td>${p.name}</td>
<td>$${Number(p.cash).toFixed(2)}</td>
<td>$${Number(p.positions_value).toFixed(2)}</td>
<td class="g">$${Number(p.total_equity).toFixed(2)}</td>
<td><span class="badge ${p.mode === "paper" ? "badge-user" : "badge-warn"}">${p.mode}</span></td>
<td>
    ${p.mode === "paper" ? `<button class="btn btn-primary btn-sm" onclick="executePortfolio(${p.id})">Ejecutar modelo</button>` : '<span class="badge badge-warn">Live no disponible</span>'}
    <button class="btn btn-ghost btn-sm" onclick="loadOrders(${p.id})">Órdenes</button>
    <button class="btn btn-ghost btn-sm" onclick="recordEquity(${p.id})">Registrar equity</button>
</td>
</tr>`,
    )
    .join("");
} catch (e) {
    toast(e.message, "error");
}
}

async function createPortfolio() {
try {
    await api("/portfolio/", "POST", {
    name: document.getElementById("p-name").value,
    initial_cash: +document.getElementById("p-cash").value,
    mode: document.getElementById("p-mode").value,
    });
    toast("Portafolio creado");
    loadPortfolios();
} catch (e) {
    toast(e.message, "error");
}
}

async function fetchModelPrices() {
try {
    const results = await api("/portfolio/prices/fetch", "POST", {
    symbols: ["BTC/USDT", "ETH/USDT", "SOL/USDT", "AVAX/USDT", "LINK/USDT"],
    since_date: "2024-01-01",
    });
    const saved = results.reduce((total, result) => total + Number(result.saved || 0), 0);
    toast(`Histórico listo: ${saved} precios nuevos; los datos existentes se conservaron`);
} catch (e) {
    toast(e.message, "error");
}
}

async function prepareMarketAsset() {
const symbols = [
    ...new Set(
    document
        .getElementById("asset-symbol")
        .value.split(",")
        .map((symbol) => symbol.trim().toUpperCase())
        .filter(Boolean),
    ),
];
if (!symbols.length) {
    toast("Ingresa al menos un símbolo separado por coma", "error");
    return;
}

const button = document.getElementById("btn-prepare-assets");
const resultElement = document.getElementById("asset-import-result");
const sinceDate = document.getElementById("asset-since").value;
if (!sinceDate) {
    toast("Selecciona la fecha desde la que cargar el histórico", "error");
    return;
}

button.disabled = true;
button.textContent = "Registrando y cargando...";
resultElement.textContent = "";
try {
    const assetType = document.getElementById("asset-type").value;
    const outcomes = [];
    for (const [index, symbol] of symbols.entries()) {
    resultElement.textContent = `Procesando ${symbol} (${index + 1}/${symbols.length})...`;
    try {
        await api("/portfolio/assets", "POST", {
        symbol,
        asset_type: assetType,
        });
        const results = await api("/portfolio/prices/fetch", "POST", {
        symbols: [symbol],
        since_date: sinceDate,
        });
        const result = results[0];
        outcomes.push({
        symbol,
        success: true,
        message: `${Number(result.saved || 0)} precios nuevos, ${Number(result.skipped || 0)} omitidos`,
        });
    } catch (e) {
        outcomes.push({ symbol, success: false, message: e.message });
    }
    }

    const completed = outcomes.filter((outcome) => outcome.success);
    const failed = outcomes.filter((outcome) => !outcome.success);
    resultElement.textContent = outcomes
    .map((outcome) => `${outcome.symbol}: ${outcome.message}`)
    .join("\n");
    if (completed.length) {
    document.getElementById("bt-symbols").value = completed
        .map((outcome) => outcome.symbol)
        .join(", ");
    }
    toast(
    `${completed.length}/${symbols.length} instrumentos listos${failed.length ? `; ${failed.length} con error, revisa el detalle` : ""}`,
    failed.length ? "error" : "success",
    );
} finally {
    button.disabled = false;
    button.textContent = "Registrar y cargar histórico";
}
}

async function addPosition() {
try {
    await api(
    "/portfolio/" +
        document.getElementById("pos-pfid").value +
        "/positions",
    "POST",
    {
        symbol: document.getElementById("pos-sym").value,
        asset_type: document.getElementById("pos-type").value,
        units: +document.getElementById("pos-units").value,
        price: +document.getElementById("pos-price").value,
    },
    );
    toast("Posición agregada");
    loadPortfolios();
} catch (e) {
    toast(e.message, "error");
}
}

async function recordEquity(id) {
try {
    const r = await api("/portfolio/" + id + "/equity", "POST");
    toast("Equity registrada: $" + Number(r.equity).toFixed(2));
} catch (e) {
    toast(e.message, "error");
}
}

async function executePortfolio(id) {
try {
    const result = await api("/portfolio/" + id + "/execute", "POST", {});
    const orders = result.orders || [];
    toast(
    result.already_executed
        ? `La señal del ${result.signal_date} ya fue ejecutada; no se crearon órdenes nuevas`
        : orders.length
        ? `Modelo ejecutado: ${orders.length} orden(es)`
        : "Modelo ejecutado: no se requieren cambios",
    );
    renderOrders(result.orders || [], `Ejecución ${result.model} · señal ${result.signal_date}`);
    await loadPortfolios();
} catch (e) {
    toast(e.message, "error");
}
}

async function loadOrders(id) {
try {
    const orders = await api("/portfolio/" + id + "/orders");
    renderOrders(orders, `Historial de órdenes · portafolio ${id}`);
} catch (e) {
    toast(e.message, "error");
}
}

function renderOrders(orders, title) {
const card = document.getElementById("order-results");
const tbody = document.getElementById("t-orders");
document.getElementById("order-results-title").textContent = title;
tbody.replaceChildren();
if (!orders.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 7;
    cell.style.cssText = "color:#64748b;text-align:center";
    cell.textContent = "No se generaron órdenes";
    row.appendChild(cell);
    tbody.appendChild(row);
} else {
    orders.forEach((order) => {
    const row = document.createElement("tr");
    const sideCell = document.createElement("td");
    sideCell.className = order.side === "buy" ? "g" : "r";
    sideCell.textContent = order.side === "buy" ? "Compra" : "Venta";
    [
        order.signal_date,
        order.symbol,
        null,
        Number(order.units).toFixed(8),
        "$" + Number(order.price).toFixed(4),
        "$" + Number(order.fee).toFixed(4),
        order.strategy,
    ].forEach((value, index) => {
        if (index === 2) {
        row.appendChild(sideCell);
        } else {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.appendChild(cell);
        }
    });
    tbody.appendChild(row);
    });
}
card.style.display = "";
}

// ── Usuarios ─────────────────────────────────────────────
async function loadUsers() {
try {
    const users = await api("/users/");
    document.getElementById("t-users").innerHTML = users
    .map(
        (u) => `
<tr>
<td>${u.id}</td>
<td>${u.username}</td>
<td>${u.email || "—"}</td>
<td><span class="badge badge-${u.role}">${u.role}</span></td>
<td><span class="badge badge-ok">${u.active ? "Activo" : "Inactivo"}</span></td>
<td style="font-size:11px;color:#64748b">${u.created_at ? u.created_at.slice(0, 10) : "—"}</td>
<td>
<button class="btn btn-ghost btn-sm" onclick="startEditUser(${u.id})">Editar</button>
<button class="btn btn-sm" onclick="toggleActive(${u.id}, ${u.active})">${u.active ? "Desactivar" : "Activar"}</button>
<button class="btn btn-danger btn-sm" onclick="deleteUser(${u.id},'${u.username}')">Eliminar</button>
</td>
</tr>`,
    )
    .join("");
} catch (e) {
    toast(e.message, "error");
}
}

let editingUserId = null;

function validateEmail(email) {
// Simple regex para validación básica
const re =
    /^(([^<>()[\]\\.,;:\s@\"]+(\.[^<>()[\]\\.,;:\s@\"]+)*)|(".+"))@(([^<>()[\]\\.,;:\s@\"]+\.)+[^<>()[\]\\.,;:\s@\"]{2,})$/i;
return re.test(String(email).toLowerCase());
}

async function createUser() {
try {
    const username = document.getElementById("u-user").value.trim();
    const email = document.getElementById("u-email").value.trim();
    const password = document.getElementById("u-pass").value;
    const role = document.getElementById("u-role").value;
    const active = document.getElementById("u-active").checked;

    // Validaciones
    if (!username) return toast("Username es requerido", "error");
    if (!email || !validateEmail(email))
    return toast("Email inválido", "error");
    if (!editingUserId && (!password || password.length < 6))
    return toast("Password mínimo 6 caracteres", "error");
    if (
    editingUserId &&
    password &&
    password.length > 0 &&
    password.length < 6
    )
    return toast("Password mínimo 6 caracteres", "error");

    const payload = { username, email, role, active };
    if (password) payload.password = password;

    if (editingUserId) {
    // Update
    await api(`/users/${editingUserId}`, "PUT", payload);
    toast("Usuario actualizado");
    } else {
    // Create
    await api("/users/", "POST", payload);
    toast("Usuario creado");
    }

    // Limpiar formulario y estado
    cancelEdit();
    loadUsers();
} catch (e) {
    toast(e.message || e, "error");
}
}

async function deleteUser(id, name) {
if (!confirm('¿Eliminar usuario "' + name + '"?')) return;
try {
    await api("/users/" + id, "DELETE");
    toast("Usuario eliminado");
    // Si estaba en modo edición sobre este usuario, cancelar
    if (editingUserId === id) cancelEdit();
    loadUsers();
} catch (e) {
    toast(e.message, "error");
}
}

async function toggleActive(id, currentActive) {
try {
    const newActive = !currentActive;
    const u = await api(`/users/${id}/active`, "PATCH", {
    active: newActive,
    });
    toast(newActive ? "Usuario activado" : "Usuario desactivado");
    // Si el usuario que editamos fue cambiado, actualizar formulario
    if (editingUserId === id) startEditUser(id);
    loadUsers();
} catch (e) {
    toast(e.message || e, "error");
}
}

function startEditUser(id) {
// Buscar datos del usuario en la lista cargada (fallaafe a petición rápida)
// Hacer petición para obtener usuario actual
(async () => {
    try {
    const u = await api(`/users/${id}`);
    document.getElementById("u-user").value = u.username || "";
    document.getElementById("u-email").value = u.email || "";
    document.getElementById("u-pass").value = ""; // no mostrar hash
    document.getElementById("u-role").value = u.role || "user";
    document.getElementById("u-active").checked = !!u.active;
    editingUserId = id;
    document.getElementById("u-submit").textContent = "Guardar cambios";
    document.getElementById("u-cancel").style.display = "inline-block";
    // Scroll to form
    document
        .getElementById("u-user")
        .scrollIntoView({ behavior: "smooth", block: "center" });
    } catch (e) {
    toast(e.message, "error");
    }
})();
}

function cancelEdit() {
editingUserId = null;
document.getElementById("u-user").value = "";
document.getElementById("u-email").value = "";
document.getElementById("u-pass").value = "";
document.getElementById("u-role").value = "user";
document.getElementById("u-active").checked = true;
document.getElementById("u-submit").textContent = "Crear usuario";
document.getElementById("u-cancel").style.display = "none";
}

// ── Roles ────────────────────────────────────────────────
async function loadRoles() {
try {
    const roles = await api("/roles/");
    document.getElementById("roles-list").innerHTML = roles
    .map(
        (r) => `
<div style="margin-bottom:14px">
<div style="font-weight:500;margin-bottom:6px">
    <span class="badge badge-${r.name}">${r.name}</span>
</div>
<div style="display:flex;flex-wrap:wrap;gap:4px">
    ${r.permissions.map((p) => `<span class="badge" style="background:#1e2235;color:#94a3b8">${p}</span>`).join("")}
</div>
</div>`,
    )
    .join("");

    const perms = await api("/roles/permissions");
    document.getElementById("perms-list").innerHTML = perms
    .map(
        (p) => `
<div style="padding:6px 0;border-bottom:1px solid #2d3148;font-size:12px">
<span style="color:#a78bfa;font-weight:500">${p.name}</span>
<span style="color:#64748b;margin-left:8px">${p.description || ""}</span>
</div>`,
    )
    .join("");
} catch (e) {
    toast(e.message, "error");
}
}

// ── Auditoría ────────────────────────────────────────────
async function loadAudit() {
try {
    const [logs, stats] = await Promise.all([
    api("/audit/"),
    api("/audit/stats"),
    ]);

    document.getElementById("t-audit").innerHTML = logs
    .map(
        (l) => `
<tr>
<td style="font-size:11px;color:#64748b">${l.timestamp ? l.timestamp.slice(0, 16) : "—"}</td>
<td>${l.username || "system"}</td>
<td><span class="badge badge-ok">${l.action}</span></td>
<td>${l.entity || "—"}</td>
<td style="color:#64748b">${l.entity_id || "—"}</td>
<td><span class="badge ${l.status === "success" ? "badge-ok" : "badge-warn"}">${l.status}</span></td>
</tr>`,
    )
    .join("");

    const userAct = stats
    .filter((s) => s.entity === "User")
    .reduce((a, s) => a + s.count, 0);
    const roleAct = stats
    .filter((s) => s.entity === "Role")
    .reduce((a, s) => a + s.count, 0);
    const sigAct = stats
    .filter((s) => s.entity === "Signal" || s.entity === "Regime")
    .reduce((a, s) => a + s.count, 0);

    document
    .getElementById("stat-user")
    .querySelector(".metric-val").textContent = userAct;
    document
    .getElementById("stat-role")
    .querySelector(".metric-val").textContent = roleAct;
    document
    .getElementById("stat-signal")
    .querySelector(".metric-val").textContent = sigAct;
} catch (e) {
    toast(e.message, "error");
}
}

// ── Eventos ──────────────────────────────────────────────
async function loadEvents() {
try {
    const events = await api("/users/events");
    const list = document.getElementById("events-list");
    if (!events.length) {
    list.innerHTML =
        "<p style='color:#64748b;font-size:13px'>Sin eventos registrados</p>";
    return;
    }
    list.innerHTML = [...events]
    .reverse()
    .map(
        (e) => `
<div class="event-item">
<div class="event-name">${e.name}</div>
<div style="font-size:12px;color:#94a3b8;margin:2px 0">${JSON.stringify(e.data)}</div>
<div class="event-time">${e.timestamp}</div>
</div>`,
    )
    .join("");
} catch (e) {
    toast(e.message, "error");
}
}
