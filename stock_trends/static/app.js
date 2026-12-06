const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n, d = 2) => (n === null || n === undefined ? "–" : Number(n).toFixed(d));
let chart = null;
let selected = null;
let seenAlertIds = null;

async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

function analystText(a) {
  if (!a) return "–";
  const parts = [];
  if (a.rating_key) parts.push(a.rating_key.replace("_", " "));
  if (a.rating_mean) parts.push(fmt(a.rating_mean, 1));
  return parts.join(" · ") || "–";
}

async function loadOverview() {
  const rows = await api("/api/overview");
  const tb = $("#holdings tbody");
  $("#emptyMsg").hidden = rows.length > 0;
  tb.innerHTML = rows.map((r) => {
    if (r.error) {
      return `<tr data-t="${esc(r.ticker)}"><td><b>${esc(r.ticker)}</b></td><td colspan="6" class="err">${esc(r.error)}</td>
        <td><button class="link" data-del="${esc(r.ticker)}">✕</button></td></tr>`;
    }
    const t = r.trend, h = r.holding || {};
    const ch = t.change_pct_20d;
    let pl = "–";
    if (h.shares && h.buy_price && t.last_close) {
      const v = (t.last_close - h.buy_price) * h.shares;
      pl = `<span class="${v >= 0 ? "pos" : "neg"}">${v >= 0 ? "+" : ""}${fmt(v)}</span>`;
    }
    const arrow = { up: "▲ Up", down: "▼ Down", sideways: "▶ Sideways", unknown: "?" }[t.trend];
    return `<tr data-t="${esc(r.ticker)}">
      <td><b>${esc(r.ticker)}</b><div class="muted">${esc(r.name || "")}</div></td>
      <td>${fmt(t.last_close)}</td>
      <td class="${ch >= 0 ? "pos" : "neg"}">${ch === null ? "–" : (ch >= 0 ? "+" : "") + fmt(ch) + "%"}</td>
      <td><span class="badge t-${t.trend}">${arrow}</span></td>
      <td>${esc(analystText(r.analysts))}</td>
      <td><span class="badge s-${r.status}">${r.status.toUpperCase()}</span></td>
      <td>${pl}</td>
      <td><button class="link" data-del="${esc(r.ticker)}" title="Remove">✕</button></td></tr>`;
  }).join("");
  if (!selected && rows.length) showDetail(rows[0].ticker);
}

async function showDetail(ticker) {
  selected = ticker;
  const r = await api(`/api/stock/${encodeURIComponent(ticker)}`);
  $("#detail").hidden = false;
  $("#detailTitle").textContent = `${r.ticker}${r.name ? " – " + r.name : ""}`;
  if (r.error) { $("#detailInfo").innerHTML = `<p class="err">${esc(r.error)}</p>`; return; }
  const s = r.series, n = s.dates.length, from = Math.max(0, n - 180);
  const slice = (a) => a.slice(from);
  if (chart) chart.destroy();
  chart = new Chart($("#chart"), {
    type: "line",
    data: {
      labels: slice(s.dates),
      datasets: [
        { label: "Close", data: slice(s.close), borderColor: "#111827", borderWidth: 1.5, pointRadius: 0 },
        { label: "Short avg", data: slice(s.sma_short), borderColor: "#2563eb", borderWidth: 1.5, pointRadius: 0 },
        { label: "Long avg", data: slice(s.sma_long), borderColor: "#f59e0b", borderWidth: 1.5, pointRadius: 0 },
      ],
    },
    options: { animation: false, interaction: { mode: "index", intersect: false }, scales: { x: { ticks: { maxTicksLimit: 10 } } } },
  });
  const a = r.analysts, t = r.trend;
  const counts = a.counts ? Object.entries(a.counts).map(([k, v]) => `${k.replace("_", " ")}: ${v}`).join(", ") : "not available";
  $("#detailInfo").innerHTML = `
    <p><b>Trend:</b> ${esc(t.trend)} ${t.crossover_date ? `· short average crossed below long average on <b>${esc(t.crossover_date)}</b>` : ""}</p>
    <p><b>Analyst ratings:</b> ${esc(counts)}</p>
    <p><b>Sell signals:</b></p>
    <ul>${a.reasons.length ? a.reasons.map((x) => `<li>${esc(x)}</li>`).join("") : "<li>None</li>"}</ul>`;
}

async function loadAlerts() {
  const list = await api("/api/alerts");
  const unread = list.filter((a) => !a.read).length;
  $("#unread").hidden = !unread;
  $("#unread").textContent = unread;
  $("#alerts").innerHTML = list.length
    ? list.map((a) => `<li class="${a.read ? "read" : ""}"><time>${new Date(a.created_at).toLocaleString()}</time>${esc(a.message)}</li>`).join("")
    : `<li class="read">No alerts yet.</li>`;
  if (seenAlertIds && "Notification" in window && Notification.permission === "granted") {
    list.filter((a) => !seenAlertIds.has(a.id)).forEach((a) => new Notification(`Sell alert: ${a.ticker}`, { body: a.message }));
  }
  seenAlertIds = new Set(list.map((a) => a.id));
}

async function loadSettings() {
  const s = await api("/api/settings");
  for (const [k, v] of Object.entries(s)) {
    const el = $(`#settingsForm [name=${k}]`);
    if (el) el.value = v;
  }
}

$("#addForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#formErr").textContent = "";
  try {
    await api("/api/holdings", { method: "POST", body: JSON.stringify({ tickers: $("#tickerIn").value, shares: $("#sharesIn").value, buy_price: $("#priceIn").value }) });
    e.target.reset();
    await loadOverview();
  } catch (err) { $("#formErr").textContent = err.message; }
});

$("#holdings").addEventListener("click", async (e) => {
  const del = e.target.closest("[data-del]");
  if (del) {
    e.stopPropagation();
    await api(`/api/holdings/${encodeURIComponent(del.dataset.del)}`, { method: "DELETE" });
    if (selected === del.dataset.del) { selected = null; $("#detail").hidden = true; }
    return loadOverview();
  }
  const row = e.target.closest("tr[data-t]");
  if (row) showDetail(row.dataset.t);
});

$("#settingsForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target));
  try {
    await api("/api/settings", { method: "POST", body: JSON.stringify(body) });
    $("#settingsMsg").textContent = "Saved.";
    await loadOverview();
    if (selected) showDetail(selected);
  } catch (err) { $("#settingsMsg").textContent = err.message; }
});

$("#checkBtn").addEventListener("click", async () => {
  $("#checkBtn").disabled = true;
  try { await api("/api/check", { method: "POST" }); await Promise.all([loadOverview(), loadAlerts()]); }
  finally { $("#checkBtn").disabled = false; }
});

$("#alerts").addEventListener("mouseenter", async () => {
  if (!$("#unread").hidden) { await api("/api/alerts/read", { method: "POST" }); loadAlerts(); }
});

$("#notifBtn").addEventListener("click", () => {
  if (!("Notification" in window)) return alert("This browser does not support notifications.");
  Notification.requestPermission().then((p) => { $("#notifBtn").textContent = p === "granted" ? "Notifications on" : "Notifications blocked"; });
});
if ("Notification" in window && Notification.permission === "granted") $("#notifBtn").textContent = "Notifications on";

loadSettings();
loadOverview();
loadAlerts();
setInterval(loadAlerts, 60 * 1000);
setInterval(loadOverview, 10 * 60 * 1000);
