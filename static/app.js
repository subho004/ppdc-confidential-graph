"use strict";

const API = "/api/v1";
let cy = null;
let lastTop = [];
let activeBank = null; // { id, name, code }

function setStatus(msg, ok = true) {
  const pill = document.getElementById("status-pill");
  pill.textContent = msg;
  pill.className = ok ? "navbar-text text-info small" : "navbar-text text-warning small";
}

async function api(path, method = "GET", body = null) {
  setStatus(method + " " + path + " …");
  const opts = { method, headers: { "content-type": "application/json" } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(API + path, opts);
  const json = await res.json().catch(() => ({}));
  if (!res.ok) {
    setStatus((json.message || res.status) + "", false);
    throw new Error(json.message || res.status);
  }
  setStatus("ok: " + path);
  return json.data;
}

// --- Active bank (simulated input source) ------------------------------
let _bankCache = [];

async function loadBanks() {
  const page = await api("/banks/list?page_size=200");
  _bankCache = page.items || [];
  const sel = document.getElementById("active-bank");
  const current = activeBank ? activeBank.id : "";
  sel.innerHTML =
    '<option value="">— no bank selected —</option>' +
    _bankCache
      .map((b) => `<option value="${b.id}">${b.name} (${b.code})</option>`)
      .join("");
  if (current && _bankCache.some((b) => b.id === current)) sel.value = current;
  onBankChange();
  // Bank count feeds the metrics panel; refresh it now the cache is populated.
  refreshStats().catch(() => {});
}

function onBankChange() {
  const id = document.getElementById("active-bank").value;
  activeBank = _bankCache.find((b) => b.id === id) || null;
  const info = document.getElementById("active-bank-info");
  info.innerHTML = activeBank
    ? `Acting as <b>${activeBank.name}</b> <code>${activeBank.code}</code> — contributions below are submitted from this source.`
    : "Select an active bank above to contribute as that source.";
  info.className = activeBank ? "small text-primary mb-2" : "small text-muted mb-2";
}

function requireBank() {
  if (!activeBank) {
    setStatus("select an active bank first", false);
    throw new Error("no active bank");
  }
  return activeBank;
}

async function registerBank() {
  const name = document.getElementById("b-name").value.trim();
  const code = document.getElementById("b-code").value.trim().toUpperCase();
  if (!name || !code) return setStatus("name and code required", false);
  const bank = await api("/banks/register", "POST", { name, code });
  document.getElementById("b-name").value = "";
  document.getElementById("b-code").value = "";
  await loadBanks();
  document.getElementById("active-bank").value = bank.id;
  onBankChange();
  setStatus("registered + selected " + bank.code);
}

function randHex(n) {
  let s = "";
  for (let i = 0; i < n; i++) s += Math.floor(Math.random() * 10);
  return s;
}

async function contributeRecord() {
  const bank = requireBank();
  const ref = document.getElementById("r-ref").value.trim() || "rec-" + randHex(5);
  const rec = {
    local_ref: ref,
    phone: document.getElementById("r-phone").value.trim() || null,
    email: document.getElementById("r-email").value.trim() || null,
    pan: document.getElementById("r-pan").value.trim() || null,
    relationships: [],
  };
  const d = await api(`/banks/${bank.id}/simulate-contribution`, "POST", {
    records: [rec],
  });
  // Incremental adds use the fast HMAC PSI engine (identical match set to ECDH,
  // but instant) so the console stays responsive; the showcase ECDH path runs
  // in the one-click demo / full seed.
  await api("/entities/resolve", "POST", { psi_engine: "hmac" });
  await refreshStats();
  document.getElementById("b-out").textContent =
    `Ingested as ${bank.code}: batch ${d.batch_id.slice(0, 8)} (${d.record_count} record, ${d.token_count} tokens)`;
  ["r-ref", "r-phone", "r-email", "r-pan"].forEach((i) => (document.getElementById(i).value = ""));
}

async function contributeSample() {
  const bank = requireBank();
  const records = [];
  for (let i = 0; i < 10; i++) {
    const ref = "sample-" + randHex(6);
    records.push({
      local_ref: ref,
      phone: "9" + randHex(9),
      email: ref + "@example.test",
      pan: "ABCDE" + randHex(4) + "Z",
      relationships:
        i > 0 ? [{ dst_local_ref: records[i - 1].local_ref, edge_type: "shares", strength: 0.7 }] : [],
    });
  }
  const d = await api(`/banks/${bank.id}/simulate-contribution`, "POST", { records });
  await api("/entities/resolve", "POST", { psi_engine: "hmac" });
  await refreshStats();
  document.getElementById("b-out").textContent =
    `Pushed ${d.record_count} random records as ${bank.code} (batch ${d.batch_id.slice(0, 8)}).`;
}

async function loadBatches() {
  const bank = requireBank();
  const page = await api(`/banks/${bank.id}/contributions?page_size=50`);
  const items = page.items || [];
  document.getElementById("b-out").textContent = items.length
    ? items
        .map((b) => `${b.created_at.slice(0, 19)}  ${b.source}  ${b.record_count} recs  [${b.status}]`)
        .join("\n")
    : "No batches yet for " + bank.code;
}

function genParams() {
  return {
    banks: parseInt(document.getElementById("g-banks").value, 10),
    customers: parseInt(document.getElementById("g-customers").value, 10),
    seed: parseInt(document.getElementById("g-seed").value, 10),
  };
}

async function generate() {
  const d = await api("/datasets/generate", "POST", genParams());
  setStatus("generated " + d.files.map((f) => f.name + "(" + f.rows + ")").join(", "));
}

async function seed() {
  const d = await api("/datasets/seed", "POST");
  await refreshStats();
  await loadBanks();
  setStatus("seeded entities=" + d.entities_total + " edges=" + d.edges_loaded);
}

async function prune() {
  if (!confirm("Wipe all consortium data? (datasets are kept)")) return;
  await api("/admin/prune", "POST", { reset_keys: false });
  if (cy) cy.elements().remove();
  document.getElementById("graph-stats").textContent = "no graph";
  document.getElementById("top-list").innerHTML = "—";
  const metrics = document.getElementById("metrics");
  metrics.dataset.rich = "";
  metrics.innerHTML = "—";
  await loadBanks();
  setStatus("pruned");
}

async function oneClickDemo() {
  const d = await api("/demo/run", "POST", genParams());
  lastTop = d.flagged_top || [];
  renderTop(lastTop);
  renderMetrics(d);
  if (lastTop.length) await loadGraphForNode(lastTop[0].node_id);
  await refreshStats();
  await loadBanks();
  setStatus("demo complete — recall " + (d.validation.recall ?? "?"));
}

async function refreshStats() {
  const s = await api("/graph/stats");
  document.getElementById("graph-stats").textContent =
    s.nodes + " nodes · " + s.edges + " edges";
  renderBaseMetrics(s);
}

// Always-available metrics derived from graph stats + bank count. The one-click
// demo overrides this with the richer view (DP analytics + validation).
function renderBaseMetrics(s) {
  const el = document.getElementById("metrics");
  if (el.dataset.rich === "1") return; // don't clobber the demo's richer panel
  if (!s.nodes) {
    el.innerHTML = "—";
    return;
  }
  const edgeTypes = Object.entries(s.edge_types || {})
    .map(([k, v]) => `${k}: <b>${v}</b>`)
    .join(" · ") || "—";
  el.innerHTML = `
    <div>Banks (sources): <b>${_bankCache.length}</b></div>
    <div>Anonymous entities: <b>${s.nodes}</b> · Edges: <b>${s.edges}</b></div>
    <hr class="my-1"/>
    <div class="text-muted">Edge types — ${edgeTypes}</div>
    <div class="text-muted small mt-1">Run the one-click demo for DP + validation metrics.</div>`;
}

async function runPropagation() {
  const d = await api("/fraud/propagation/run", "POST", {
    algorithm: document.getElementById("p-algo").value,
    top_k: parseInt(document.getElementById("p-topk").value, 10),
  });
  lastTop = d.top || [];
  renderTop(lastTop);
  if (lastTop.length) await loadGraphForNode(lastTop[0].node_id);
  setStatus("propagation: " + d.scored_nodes + " scored nodes");
}

async function loadGraphForNode(nodeId) {
  const nb = await api("/graph/nodes/" + nodeId + "/neighborhood?hops=2");
  const scores = Object.fromEntries(lastTop.map((t) => [t.node_id, t.score]));
  const maxScore = Math.max(0.0001, ...Object.values(scores));
  const els = [];
  for (const n of nb.nodes) {
    const s = (scores[n.id] || 0) / maxScore;
    els.push({ data: { id: n.id, label: n.node_type, risk: s } });
  }
  for (const e of nb.edges) {
    els.push({
      data: { id: e.id, source: e.source, target: e.target, w: e.relationship_strength },
    });
  }
  drawGraph(els, nodeId);
}

function drawGraph(elements, center) {
  cy = cytoscape({
    container: document.getElementById("cy"),
    elements,
    style: [
      {
        selector: "node",
        style: {
          "background-color": (n) => riskColor(n.data("risk")),
          label: "data(label)",
          color: "#c9d1d9",
          "font-size": 6,
          width: 18,
          height: 18,
        },
      },
      {
        selector: "edge",
        style: {
          width: (e) => 1 + 3 * (e.data("w") || 0),
          "line-color": "#30363d",
          "curve-style": "haystack",
        },
      },
      { selector: ".pulse", style: { "background-color": "#f85149", width: 26, height: 26 } },
    ],
    layout: { name: "cose", animate: false },
  });
  if (center) cy.$id(center).addClass("pulse");
}

function riskColor(r) {
  if (!r) return "#388bfd";
  const g = Math.round(193 * (1 - r));
  return `rgb(220,${g},60)`;
}

async function animate() {
  if (!cy || !lastTop.length) {
    setStatus("run propagation first", false);
    return;
  }
  const seed = lastTop[0].node_id;
  cy.elements().removeClass("pulse");
  const visited = new Set();
  let frontier = [seed];
  for (let hop = 0; hop < 4 && frontier.length; hop++) {
    const next = [];
    for (const id of frontier) {
      if (visited.has(id)) continue;
      visited.add(id);
      cy.$id(id).addClass("pulse");
      cy.$id(id).connectedEdges().connectedNodes().forEach((n) => next.push(n.id()));
    }
    await new Promise((r) => setTimeout(r, 600));
    frontier = next;
  }
  setStatus("animation complete");
}

async function riskLookup() {
  const id = document.getElementById("q-id").value.trim() || (lastTop[0] && lastTop[0].node_id);
  if (!id) return setStatus("no entity id", false);
  const d = await api("/queries/risk", "POST", { anonymous_id: id, consumer: "ui" });
  document.getElementById("q-out").textContent = JSON.stringify(d, null, 2);
}

async function analytics() {
  try {
    const d = await api("/analytics/summary?consumer=ui");
    const b = await api("/analytics/budget/status?consumer=ui");
    document.getElementById("a-out").textContent =
      JSON.stringify({ summary: d, budget: b }, null, 2);
  } catch (e) {
    document.getElementById("a-out").textContent = "Budget likely exhausted: " + e.message;
  }
}

function renderTop(top) {
  const el = document.getElementById("top-list");
  if (!top.length) return (el.innerHTML = "—");
  const max = Math.max(...top.map((t) => t.score));
  el.innerHTML = top
    .slice(0, 15)
    .map((t) => {
      const pct = Math.round((100 * t.score) / max);
      return `<div class="row-item"><code>${t.node_id.slice(0, 8)}</code><span>${t.score.toFixed(4)}</span></div><div class="bar" style="width:${pct}%"></div>`;
    })
    .join("");
}

function renderMetrics(d) {
  const el = document.getElementById("metrics");
  el.dataset.rich = "1"; // mark as the rich demo view so refreshStats won't clobber it
  el.innerHTML = `
    <div>Banks: <b>${d.banks}</b> · Records: <b>${d.records}</b></div>
    <div>Anonymous entities: <b>${d.entities}</b> · Edges: <b>${d.edges}</b></div>
    <hr class="my-1"/>
    <div>DP total (noised): <b>${d.analytics.total_entities_noisy}</b></div>
    <div>DP flagged (noised): <b>${d.analytics.flagged_entities_noisy}</b></div>
    <div>ε remaining: <b>${d.analytics.epsilon_remaining}</b></div>
    <hr class="my-1"/>
    <div>Validation — precision <b>${d.validation.precision}</b>, recall <b>${d.validation.recall}</b>, F1 <b>${d.validation.f1}</b></div>`;
}

window.addEventListener("DOMContentLoaded", () => {
  refreshStats().catch(() => {});
  loadBanks().catch(() => {});
});
