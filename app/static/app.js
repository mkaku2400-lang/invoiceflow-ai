/* InvoiceFlow AI - dashboard (vanilla JS, no build step) */
"use strict";

const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  box: '<path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8M12 13v8"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
  sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  alert: '<path d="M12 3l10 18H2z"/><path d="M12 10v4M12 17.5v.5"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  scan: '<path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2M7 12h10"/>',
  match: '<circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/><circle cx="12" cy="18" r="3"/><path d="M8.5 7.5l2.3 8M15.5 7.5l-2.3 8M9 6h6"/>',
  download: '<path d="M12 4v12M7 11l5 5 5-5"/><path d="M4 20h16"/>',
  zoomin: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5M11 8v6M8 11h6"/>',
  zoomout: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5M8 11h6"/>',
  send: '<path d="M22 2L11 13M22 2l-7 20-4-9-9-4z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
};
function icon(name) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ""}</svg>`;
}
function hydrateIcons(root = document) {
  root.querySelectorAll("i[data-icon]").forEach((el) => { if (!el.innerHTML) el.innerHTML = icon(el.dataset.icon); });
}
const I = (n) => `<i data-icon="${n}">${icon(n)}</i>`;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (sel, root = document) => root.querySelector(sel);
const view = $("#view");

/* ---------------------------------------------------------------- helpers */
async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {},
    ...opts,
    body: opts.body && !(opts.body instanceof FormData) ? JSON.stringify(opts.body) : opts.body,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}
function toast(msg, kind = "") {
  const t = document.createElement("div");
  t.className = `toast ${kind}`;
  t.textContent = msg;
  $("#toasts").appendChild(t);
  setTimeout(() => t.remove(), 4200);
}
function money(v, cur = "") {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  return (cur === "USD" || cur === "" ? "$" : cur + " ") + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function shortDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}
function when(ts) {
  if (!ts) return "";
  const d = new Date(ts);
  return d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}
const STATUS = {
  needs_review: "Needs review", exception: "Exception", awaiting_approval: "Awaiting approval",
  approved: "Approved", posted: "Posted (sim.)", rejected: "Rejected", new: "Processing",
};
const statusChip = (s) => `<span class="chip st-${s}">${esc(STATUS[s] || s)}</span>`;
function confClass(c, source) {
  if (source === "user") return "user";
  return c >= 0.9 ? "hi" : c >= 0.8 ? "mid" : "lo";
}
function confPill(f) {
  if (f.source === "user") return `<span class="cpill user">${I("user")} confirmed</span>`;
  if (f.value === null && f.confidence >= 1) return `<span class="cpill hi">n/a</span>`;
  return `<span class="cpill ${confClass(f.confidence)}">${Math.round(f.confidence * 100)}%</span>`;
}
const role = () => $("#role").value;
function modal(html) {
  $("#modal-body").innerHTML = html;
  $("#modal").hidden = false;
  hydrateIcons($("#modal"));
  return new Promise((resolve) => {
    $("#modal").onclick = (e) => {
      const act = e.target.closest("[data-act]");
      if (e.target.id === "modal" || (act && act.dataset.act === "cancel")) { $("#modal").hidden = true; resolve(null); }
      else if (act && act.dataset.act === "ok") {
        const ta = $("#modal textarea");
        $("#modal").hidden = true;
        resolve(ta ? ta.value : true);
      }
    };
  });
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#modal").hidden = true; });

/* ---------------------------------------------------------------- theme, nav */
function setTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("if-theme", t); } catch (e) {}
  $("#theme-btn").innerHTML = icon(t === "dark" ? "sun" : "moon");
}
$("#theme-btn").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
$("#menu-btn").onclick = () => $("#sidebar").classList.toggle("open");
try { const r = localStorage.getItem("if-role"); if (r) $("#role").value = r; } catch (e) {}
$("#role").onchange = () => { try { localStorage.setItem("if-role", role()); } catch (e) {} route(); };
$("#reset-btn").onclick = async () => {
  const ok = await modal(`<h3>Reset the demo?</h3><p>All uploads and changes are removed and the 14 fictional sample invoices are processed again. This takes a few seconds.</p>
    <div class="acts"><button class="btn ghost" data-act="cancel">Cancel</button><button class="btn" data-act="ok">${I("refresh")} Reset demo</button></div>`);
  if (!ok) return;
  view.innerHTML = `<div class="empty"><div class="spinner" style="margin:0 auto 10px"></div>Processing the sample invoices…</div>`;
  try { await api("/api/demo/reset", { method: "POST" }); toast("Demo data reloaded.", "ok"); } catch (e) { toast(e.message, "bad"); }
  location.hash = "#/";
  route();
};

/* ---------------------------------------------------------------- router */
const routes = { "": dashboard, invoices: invoiceList, invoice: review, orders, integrations, audit: auditPage, settings: settingsPage };
async function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  const name = parts[0] || "";
  const fn = routes[name] || dashboard;
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active",
    a.dataset.route === (name === "" ? "dashboard" : name === "invoice" ? "invoices" : name)));
  $("#sidebar").classList.remove("open");
  try { await fn(...parts.slice(1)); } catch (e) { view.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  hydrateIcons(view);
  refreshBadge();
}
window.addEventListener("hashchange", () => { window.scrollTo(0, 0); route(); });
async function refreshBadge() {
  try {
    const s = await api("/api/summary");
    const n = (s.counts.needs_review || 0) + (s.counts.exception || 0);
    $("#nav-review").textContent = n || "";
  } catch (e) {}
}
const crumbs = (html) => { $("#crumbs").innerHTML = html; };

/* ---------------------------------------------------------------- upload */
function bindDrop(el) {
  const input = document.createElement("input");
  input.type = "file"; input.multiple = true; input.accept = ".pdf,.png,.jpg,.jpeg";
  el.onclick = () => input.click();
  input.onchange = () => upload(input.files);
  el.ondragover = (e) => { e.preventDefault(); el.classList.add("over"); };
  el.ondragleave = () => el.classList.remove("over");
  el.ondrop = (e) => { e.preventDefault(); el.classList.remove("over"); upload(e.dataTransfer.files); };
}
async function upload(files) {
  if (!files || !files.length) return;
  const fd = new FormData();
  [...files].forEach((f) => fd.append("files", f));
  toast(`Reading ${files.length} file(s)…`);
  try {
    const r = await api("/api/invoices/upload", { method: "POST", body: fd });
    r.errors.forEach((e) => toast(e, "bad"));
    if (r.processed.length === 1) location.hash = `#/invoice/${r.processed[0].id}`;
    else if (r.processed.length) { toast(`${r.processed.length} invoices processed.`, "ok"); location.hash = "#/invoices"; route(); }
  } catch (e) { toast(e.message, "bad"); }
}

/* ---------------------------------------------------------------- dashboard */
async function dashboard() {
  crumbs("<b>Dashboard</b>");
  const [s, health] = await Promise.all([api("/api/summary"), api("/api/health")]);
  const c = s.counts;
  const order = [["posted", "var(--violet)"], ["approved", "var(--ok)"], ["awaiting_approval", "var(--info)"],
    ["needs_review", "var(--warn)"], ["exception", "var(--bad)"], ["rejected", "var(--faint)"]];
  const pipe = order.map(([k, col]) => c[k] ? `<span style="width:${(c[k] / s.total) * 100}%;background:${col}" title="${STATUS[k]}: ${c[k]}"></span>` : "").join("");
  const legend = order.map(([k, col]) => `<span><i class="dot" style="background:${col}"></i>${STATUS[k]} <b>${c[k] || 0}</b></span>`).join("");
  const maxSpend = Math.max(1, ...s.spend.map((x) => Number(x[1])));
  view.innerHTML = `
  <section class="hero">
    <div class="card">
      <h1>Invoices in. Clean, checked bills out.</h1>
      <p>Every value shows where it came from on the document and how sure the system is. Anything uncertain is sent to a person, never guessed.
      Math, tax, duplicates and the PO / goods receipt / invoice match are checked before anyone approves.</p>
      <div class="pill-row">
        <span class="feature">${I("eye")} Click a field, see its source</span>
        <span class="feature">${I("shield")} Duplicate + math checks</span>
        <span class="feature">${I("match")} Three-way match</span>
        <span class="feature">${I("user")} Approval rules</span>
        <span class="feature">${I("download")} QuickBooks / Xero export</span>
      </div>
    </div>
    <div class="drop" id="drop">
      <div class="big">${I("upload")}</div>
      <b>Drop invoices here</b>
      <small>PDF, PNG or JPG · up to 10 files · ${health.ocr ? "scans are read with OCR" : "OCR not installed here: PDFs only"}</small>
      <div class="warn-note">Public demo: please upload sample or fictional invoices only. Files are visible to other visitors until reset.</div>
      <small class="try">No invoice at hand? Download a fictional one to try:
        <a href="/static/try/granitefield_GFE-5531_scan.jpg" download>scanned JPG</a> ·
        <a href="/static/try/cedarsage_CS-790.pdf" download>PDF with an error</a></small>
    </div>
  </section>
  <section class="grid kpis">
    ${kpi("Invoices processed", s.total, "from PDFs and scans", "var(--accent-soft)")}
    ${kpi("Need a person", (c.needs_review || 0), "low-confidence fields", "var(--warn-soft)")}
    ${kpi("Exceptions", (c.exception || 0), "failed a check", "var(--bad-soft)")}
    ${kpi("Duplicates caught", s.duplicates, "with reasons", "var(--bad-soft)")}
    ${kpi("Held for checking", money(s.at_risk), "not paid until resolved", "var(--warn-soft)")}
    ${kpi("Clean & payable", money(s.payable), "passed checks: approving or approved", "var(--ok-soft)")}
  </section>
  <section class="two mt">
    <div class="card">
      <h3>${I("file")} Pipeline <span class="sub">${s.total} invoices</span></h3>
      <div class="pipeline">${pipe}</div>
      <div class="legend">${legend}</div>
      <h3 class="mt">${I("grid")} Spend by vendor <span class="sub">open + approved</span></h3>
      <div class="bars">${s.spend.slice(0, 7).map(([v, amt]) => `
        <div class="bar-row"><span class="name" title="${esc(v)}">${esc(v)}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${(Number(amt) / maxSpend) * 100}%"></div></div>
        <span class="amt num">${money(amt)}</span></div>`).join("") || '<div class="muted">No approved spend yet.</div>'}
      </div>
    </div>
    <div class="card">
      <h3>${I("clock")} Upcoming payments <span class="sub">by due date</span></h3>
      <div class="list">${s.upcoming.map((u) => {
        const cls = u.days < 0 ? "late" : u.days <= 7 ? "soon" : "";
        const txt = u.days < 0 ? `${-u.days} days late` : u.days === 0 ? "due today" : `in ${u.days} days`;
        return `<a class="list-row" href="#/invoice/${u.id}" style="color:inherit">
          <div><b>${esc(u.vendor)}</b><small>${esc(u.invoice_number)} · due ${shortDate(u.due_date)} · ${STATUS[u.status]}</small></div>
          <span class="days ${cls}">${txt}</span><span class="num">${money(u.total)}</span></a>`;
      }).join("") || '<div class="muted">Nothing approved yet.</div>'}</div>
    </div>
  </section>`;
  bindDrop($("#drop"));
  $("#drop .try").addEventListener("click", (e) => e.stopPropagation());
}
const kpi = (label, value, hint, glow) =>
  `<div class="card kpi" style="--glow:${glow}"><div class="label">${label}</div><div class="value num">${value}</div><div class="hint">${hint}</div></div>`;

/* ---------------------------------------------------------------- invoice list */
let listFilter = "all";
async function invoiceList() {
  crumbs("<b>Invoices</b>");
  const rows = await api("/api/invoices");
  const tabs = [["all", "All"], ["needs_review", "Needs review"], ["exception", "Exceptions"], ["awaiting_approval", "Awaiting approval"],
    ["approved", "Approved"], ["posted", "Posted"], ["rejected", "Rejected"]];
  const count = (k) => k === "all" ? rows.length : rows.filter((r) => r.status === k).length;
  const shown = rows.filter((r) => listFilter === "all" || r.status === listFilter);
  view.innerHTML = `
  <div class="row" style="justify-content:space-between;margin-bottom:14px">
    <div class="tabs" style="margin:0">${tabs.map(([k, l]) => `<button class="tab ${listFilter === k ? "on" : ""}" data-f="${k}">${l} <span class="n">${count(k)}</span></button>`).join("")}</div>
    <button class="btn" id="up-btn">${I("upload")} Upload</button>
  </div>
  <div class="table-wrap"><table>
    <thead><tr><th>#</th><th>Vendor</th><th>Invoice</th><th>Due</th><th class="r">Total</th><th>Read by</th><th>Lowest confidence</th><th>Flags</th><th>Status</th></tr></thead>
    <tbody>${shown.map(rowHtml).join("") || `<tr><td colspan="9" class="empty">No invoices here.</td></tr>`}</tbody>
  </table></div>`;
  view.querySelectorAll(".tab").forEach((b) => (b.onclick = () => { listFilter = b.dataset.f; invoiceList().then(() => hydrateIcons(view)); }));
  view.querySelectorAll("tr[data-id]").forEach((tr) => (tr.onclick = () => (location.hash = `#/invoice/${tr.dataset.id}`)));
  const fake = document.createElement("div"); bindDrop(fake); $("#up-btn").onclick = () => fake.click();
}
function rowHtml(r) {
  const pct = Math.round((r.min_conf || 0) * 100);
  const col = r.min_conf >= 0.9 ? "var(--ok)" : r.min_conf >= 0.8 ? "var(--warn)" : "var(--bad)";
  const flags = [];
  if (r.duplicate) flags.push(`<span class="chip c-bad">Duplicate?</span>`);
  if (r.review) flags.push(`<span class="chip c-warn">${r.review} to confirm</span>`);
  if (r.exceptions && !r.duplicate) flags.push(`<span class="chip c-bad">${r.exceptions} issue${r.exceptions > 1 ? "s" : ""}</span>`);
  if (r.match === "matched") flags.push(`<span class="chip c-ok">3-way ✓</span>`);
  if (r.match === "mismatch" || r.match === "po_not_found") flags.push(`<span class="chip c-bad">PO mismatch</span>`);
  return `<tr class="click" data-id="${r.id}">
    <td class="muted num">${r.id}</td>
    <td class="vendor-cell"><b>${esc(r.vendor || "Unknown vendor")}</b><small>${esc(r.file_name)}</small></td>
    <td><b class="num">${esc(r.invoice_number || "—")}</b><br><small class="muted">${shortDate(r.invoice_date)}</small></td>
    <td class="muted">${shortDate(r.due_date)}</td>
    <td class="r num"><b>${money(r.total, r.currency)}</b></td>
    <td><span class="chip ${r.source === "ocr" ? "c-info" : ""}">${r.source === "ocr" ? "OCR (scan)" : "PDF text"}</span></td>
    <td><span class="conf"><span class="track"><span class="fill" style="width:${pct}%;background:${col}"></span></span><span class="num">${pct}%</span></span></td>
    <td><div class="flags">${flags.join("")}</div></td>
    <td>${statusChip(r.status)}</td></tr>`;
}

/* ---------------------------------------------------------------- review */
const FIELD_ORDER = ["vendor", "invoice_number", "invoice_date", "due_date", "po_number", "currency", "subtotal", "tax_rate", "tax", "shipping", "total"];
const LABELS = { vendor: "Vendor", invoice_number: "Invoice number", invoice_date: "Invoice date", due_date: "Due date", po_number: "PO number",
  currency: "Currency", subtotal: "Subtotal", tax_rate: "Tax rate %", tax: "Tax", shipping: "Shipping", total: "Total", discount: "Discount" };
let zoom = 1;
let showAll = false;

async function review(id) {
  const inv = await api(`/api/invoices/${id}`);
  const audit = await api(`/api/audit?invoice_id=${id}`);
  const f = inv.data.fields || {};
  const ch = inv.checks || {};
  const items = inv.data.line_items || [];
  const page = (inv.data.pages || [])[0] || {};
  crumbs(`<a href="#/invoices">Invoices</a> / <b>${esc(inv.invoice_number || "#" + inv.id)}</b>`);
  const reviewRefs = new Set((ch.review || []).map((r) => r.ref));
  const failRefs = new Set((ch.math || []).filter((m) => m.status === "fail").flatMap((m) => m.refs));

  // boxes on the document
  const boxes = [];
  FIELD_ORDER.forEach((k) => { if (f[k] && f[k].bbox) boxes.push({ ref: `field:${k}`, label: LABELS[k], ...f[k] }); });
  items.forEach((it, i) => { if (it.bbox) boxes.push({ ref: `line:${i}`, label: `Line ${i + 1}`, ...it }); });
  const boxHtml = boxes.map((b) => {
    const [x0, y0, x1, y1] = b.bbox;
    const pad = 0.004;
    return `<div class="box ${confClass(b.confidence, b.source)} dim" data-ref="${b.ref}" style="left:${(x0 - pad) * 100}%;top:${(y0 - pad) * 100}%;width:${(x1 - x0 + 2 * pad) * 100}%;height:${(y1 - y0 + 2 * pad) * 100}%">
      <span class="tag">${esc(b.label)} · ${b.source === "user" ? "confirmed" : Math.round(b.confidence * 100) + "%"}</span></div>`;
  }).join("");

  const fieldsHtml = FIELD_ORDER.filter((k) => f[k]).map((k) => {
    const x = f[k];
    const need = reviewRefs.has(`field:${k}`) || failRefs.has(`field:${k}`);
    const note = x.note ? `<div class="note ${need ? "" : "calm"}">${esc(x.note)}</div>` : "";
    const placeholder = x.value === null ? (x.confidence >= 1 ? "not on invoice" : "not found: type it in") : "";
    return `<div class="field ${need ? "need" : ""}" data-ref="field:${k}">
      <div class="top">${LABELS[k]} ${confPill(x)}</div>
      <input data-field="${k}" value="${esc(x.value ?? "")}" placeholder="${placeholder}" ${locked(inv) ? "disabled" : ""}>
      ${note}</div>`;
  }).join("");

  const linesHtml = items.length ? `<div class="table-wrap"><table class="lines"><thead><tr><th>Description</th><th class="r">Qty</th><th class="r">Unit price</th><th class="r">Amount</th><th></th></tr></thead><tbody>
    ${items.map((it, i) => `<tr data-ref="line:${i}" class="${failRefs.has(`line:${i}`) ? "bad" : ""}">
      <td><input data-line="${i}" data-k="description" value="${esc(it.description)}" ${locked(inv) ? "disabled" : ""}></td>
      <td><input class="r num" data-line="${i}" data-k="qty" value="${esc(it.qty ?? "")}" ${locked(inv) ? "disabled" : ""}></td>
      <td><input class="r num" data-line="${i}" data-k="unit_price" value="${esc(it.unit_price ?? "")}" ${locked(inv) ? "disabled" : ""}></td>
      <td><input class="r num" data-line="${i}" data-k="amount" value="${esc(it.amount ?? "")}" ${locked(inv) ? "disabled" : ""}></td>
      <td>${confPill(it)}</td></tr>`).join("")}</tbody></table></div>`
    : `<div class="muted">No line item table found on this document.</div>`;

  const checksHtml = (ch.math || []).map((m) => `<div class="check ${m.status} ${m.refs.length ? "link" : ""}" data-refs="${m.refs.join(",")}">
      <span class="ic">${I(m.status === "pass" ? "check" : m.status === "fail" ? "x" : "alert")}</span>
      <div><b>${esc(m.label)}</b><span>${esc(m.detail)}</span></div></div>`).join("");
  const risksHtml = (ch.risks || []).map((r) => `<div class="check warn"><span class="ic">${I("alert")}</span><div><b>Risk</b><span>${esc(r)}</span></div></div>`).join("");
  const dupHtml = (ch.duplicates || []).map((d) => `<div class="dup"><b>${I("copy")} ${d.kind === "exact" ? "Duplicate" : "Possible duplicate"} of
      <a href="#/invoice/${d.invoice_id}">${esc(d.label)}</a></b> <span class="muted">(${esc(STATUS[d.status] || d.status)})</span>
      <ul>${d.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div>`).join("");

  const m = ch.match || {};
  const matchCls = { matched: "ok", mismatch: "bad", po_not_found: "bad", not_received: "warn", no_po: "info" }[m.status] || "info";
  const matchHtml = `<div class="banner ${matchCls}" style="margin-bottom:10px">${I("match")}<div><b>${{ matched: "Matched", mismatch: "Does not match", po_not_found: "PO not found", not_received: "Goods not received", no_po: "No PO" }[m.status] || ""}</b><p>${esc(m.summary)}</p></div></div>
    ${(m.lines || []).length ? `<div class="table-wrap"><table class="match"><thead><tr><th>Item</th><th class="r">PO qty</th><th class="r">Received</th><th class="r">Billed</th><th class="r">PO price</th><th class="r">Billed price</th><th>Result</th></tr></thead><tbody>
      ${m.lines.map((l) => `<tr data-ref="${esc(l.ref || "")}" style="cursor:pointer"><td>${esc(l.description)}</td><td class="r num">${esc(l.po_qty ?? "—")}</td><td class="r num">${esc(l.received_qty ?? "—")}</td>
        <td class="r num">${esc(l.invoice_qty ?? "—")}</td><td class="r num">${esc(l.po_price ?? "—")}</td><td class="r num">${esc(l.invoice_price ?? "—")}</td>
        <td>${l.status === "ok" ? `<span class="chip c-ok">${I("check")} OK</span>` : `<span class="chip c-bad">${I("x")} No</span>`}</td></tr>
        ${l.notes.length ? `<tr class="note-row" data-ref="${esc(l.ref || "")}"><td colspan="7" class="${l.status === "ok" ? "okn" : "notes"}">${esc(l.notes.join(" "))}</td></tr>` : ""}`).join("")}
      </tbody></table></div>` : ""}`;

  const needed = ch.approvers || [];
  const done = inv.approvals || [];
  const chain = `<div class="chain">
    <div class="muted" style="font-size:12.5px;margin-bottom:4px">${esc(ch.rule || "")}</div>
    ${done.map((a) => `<div class="step done"><span class="dotc">${I("check")}</span><div><b>${esc(a.role)}</b> approved<small>${esc(a.by)} · ${when(a.ts)}${a.note ? " · " + esc(a.note) : ""}</small></div></div>`).join("")}
    ${needed.filter((r) => !done.some((a) => a.role === r)).map((r, i) => `<div class="step ${i === 0 && inv.status === "awaiting_approval" ? "next" : ""}"><span class="dotc">${I("user")}</span><div><b>${esc(r)}</b><small>${i === 0 ? (inv.status === "awaiting_approval" ? "waiting" : "once the invoice is reviewed and clean") : "after the step above"}</small></div></div>`).join("")}
    ${!needed.length && !done.length ? '<div class="muted">No approver needed for this amount.</div>' : ""}
  </div>`;

  view.innerHTML = `
  <div class="review-head">
    <div><h2>${esc(inv.vendor || "Unknown vendor")}</h2>
      <div class="meta">${esc(inv.invoice_number || "no number")} · ${esc(inv.file_name)} · ${page.source === "ocr" ? "read with OCR" : "read from PDF text layer"}</div></div>
    ${statusChip(inv.status)}
    <div class="total"><b class="num">${money(inv.total, inv.currency)}</b><small>due ${shortDate(inv.due_date)}</small></div>
  </div>
  <div class="split">
    <div class="doc-pane">
      <div class="doc-toolbar">
        <span class="src">${I("scan")} Click any field on the right to see where it was read. Box colour = confidence.</span>
        <button class="btn ghost sm" id="all-boxes">${I("eye")} ${showAll ? "Hide" : "Show"} all</button>
        <button class="icon-btn" id="zo" aria-label="Zoom out">${I("zoomout")}</button>
        <button class="icon-btn" id="zi" aria-label="Zoom in">${I("zoomin")}</button>
        <a class="btn ghost sm" href="/api/invoices/${inv.id}/file" target="_blank">Original</a>
      </div>
      <div class="doc-frame"><div class="doc ${showAll ? "show-boxes" : ""}" id="doc" style="width:${zoom * 100}%">
        ${page.image ? `<img src="/api/pages/${esc(page.image)}" alt="Invoice page">` : ""}${boxHtml}</div></div>
    </div>
    <div>
      ${nextStep(inv)}
      <div class="card section"><h3>${I("file")} Extracted fields <span class="sub">edit any value · Enter saves</span></h3><div class="fields">${fieldsHtml}</div></div>
      <div class="card section"><h3>${I("grid")} Line items <span class="sub">${items.length} lines</span></h3>${linesHtml}</div>
      <div class="card section"><h3>${I("shield")} Checks</h3>${dupHtml}<div class="checks">${checksHtml}${risksHtml}</div></div>
      <div class="card section"><h3>${I("match")} Three-way match <span class="sub">PO · goods receipt · invoice</span></h3>${matchHtml}</div>
      <div class="card section"><h3>${I("user")} Approval</h3>${chain}</div>
      <div class="card section"><h3>${I("history")} History</h3><div class="timeline">${audit.map((a) => `<div class="tl"><time>${when(a.ts)}</time><div><b>${esc(a.action.replace(/_/g, " "))}</b> · <span>${esc(a.actor)}</span><br><span>${esc(a.detail)}</span></div></div>`).join("")}</div></div>
    </div>
  </div>`;
  bindReview(inv);
}
const locked = (inv) => ["approved", "posted", "rejected"].includes(inv.status);

function nextStep(inv) {
  const ch = inv.checks || {};
  const r = role();
  if (inv.status === "needs_review") {
    const n = ch.review.length;
    return `<div class="banner warn">${I("eye")}<div><b>${n} value${n > 1 ? "s" : ""} need${n > 1 ? "" : "s"} a person</b>
      <p>${ch.review.map((x) => esc(x.label)).join(", ")}: the system is not sure enough, so it did not guess. Check against the document, correct if needed, then confirm.</p>
      ${ch.exceptions.length ? `<p style="margin-top:6px;color:var(--bad)">Also ${ch.exceptions.length} failed check(s) below.</p>` : ""}
      <div class="acts"><button class="btn warn" data-do="confirm">${I("check")} Confirm values as shown</button>
      <button class="btn bad" data-do="reject">${I("x")} Reject</button></div></div></div>`;
  }
  if (inv.status === "exception") {
    return `<div class="banner bad">${I("alert")}<div><b>Stopped before approval</b>
      <p>${ch.exceptions.map(esc).join("<br>")}</p>
      <div class="acts"><button class="btn bad" data-do="reject">${I("x")} Reject invoice</button>
      <button class="btn ghost" data-do="override">Override with a reason</button></div></div></div>`;
  }
  if (inv.status === "awaiting_approval") {
    const done = (inv.approvals || []).map((a) => a.role);
    const next = (ch.approvers || []).find((a) => !done.includes(a));
    const can = next === r;
    return `<div class="banner info">${I("user")}<div><b>Waiting for ${esc(next)} approval</b>
      <p>${esc(ch.rule)}${inv.override ? ` Exception overridden: “${esc(inv.override.reason)}”.` : ""}</p>
      <div class="acts"><button class="btn ok" data-do="approve" ${can ? "" : "disabled"}>${I("check")} Approve as ${esc(next)}</button>
      <button class="btn bad" data-do="reject">${I("x")} Reject</button>
      ${can ? "" : `<span class="muted" style="font-size:12px;align-self:center">Switch “Acting as” (top right) to ${esc(next)} to approve.</span>`}</div></div></div>`;
  }
  if (inv.status === "approved") {
    return `<div class="banner ok">${I("check")}<div><b>Approved${(inv.approvals[0] || {}).role === "Auto-approval" ? " automatically" : ""}</b>
      <p>${esc((inv.approvals.at(-1) || {}).note || "All approvals collected.")} Ready to send to your accounting system.</p>
      <div class="acts"><button class="btn" data-do="post" data-t="quickbooks">${I("send")} Post to QuickBooks</button>
      <button class="btn ghost" data-do="post" data-t="xero">${I("send")} Post to Xero</button>
      <span class="sim">SIMULATION</span></div></div></div>`;
  }
  if (inv.status === "posted") {
    return `<div class="banner violet">${I("send")}<div><b>Posted to ${esc(inv.posted_to === "xero" ? "Xero" : "QuickBooks")} <span class="sim">SIMULATION</span></b>
      <p>The bill payload was built and logged; nothing was sent to a real account. See it under Export &amp; sync.</p>
      <div class="acts"><button class="btn ghost" data-do="payload" data-t="${esc(inv.posted_to)}">${I("eye")} View payload</button></div></div></div>`;
  }
  if (inv.status === "rejected") {
    return `<div class="banner bad">${I("x")}<div><b>Rejected</b><p>${esc(inv.rejected_reason || "")}</p></div></div>`;
  }
  return "";
}

function highlight(ref, scroll = true) {
  document.querySelectorAll(".box.active, .field.active, .lines tr.active").forEach((e) => e.classList.remove("active"));
  if (!ref) return;
  const box = document.querySelector(`.box[data-ref="${ref}"]`);
  document.querySelectorAll(`[data-ref="${ref}"]`).forEach((e) => e.classList.add("active"));
  if (box && scroll) {
    const frame = $(".doc-frame");
    const top = box.offsetTop - frame.clientHeight / 3;
    frame.scrollTo({ top, behavior: "smooth" });
  }
}

function bindReview(inv) {
  const id = inv.id;
  view.querySelectorAll(".field").forEach((el) => {
    el.addEventListener("click", () => highlight(el.dataset.ref));
    el.querySelector("input").addEventListener("focus", () => highlight(el.dataset.ref));
  });
  view.querySelectorAll(".lines tr[data-ref]").forEach((tr) => tr.addEventListener("click", () => highlight(tr.dataset.ref)));
  view.querySelectorAll(".box").forEach((b) => b.addEventListener("click", () => {
    highlight(b.dataset.ref, false);
    const target = view.querySelector(`.field[data-ref="${b.dataset.ref}"], .lines tr[data-ref="${b.dataset.ref}"]`);
    if (target) target.scrollIntoView({ behavior: "smooth", block: "center" });
  }));
  view.querySelectorAll(".check.link").forEach((c) => c.addEventListener("click", () => highlight(c.dataset.refs.split(",")[0])));
  const save = async (fn) => { try { await fn(); await route(); } catch (e) { toast(e.message, "bad"); } };
  view.querySelectorAll("input[data-field]").forEach((inp) => {
    const orig = inp.value;
    const commit = () => { if (inp.value !== orig) save(async () => { await api(`/api/invoices/${id}/fields`, { method: "PATCH", body: { field: inp.dataset.field, value: inp.value, role: role() } }); toast("Saved and re-checked.", "ok"); }); };
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") commit(); });
    inp.addEventListener("blur", commit);
  });
  view.querySelectorAll("input[data-line]").forEach((inp) => {
    const orig = inp.value;
    const commit = () => { if (inp.value !== orig) save(async () => { await api(`/api/invoices/${id}/lines/${inp.dataset.line}`, { method: "PATCH", body: { [inp.dataset.k]: inp.value, role: role() } }); toast("Line saved and re-checked.", "ok"); }); };
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") commit(); });
    inp.addEventListener("blur", commit);
  });
  $("#all-boxes").onclick = () => { showAll = !showAll; route(); };
  $("#zi").onclick = () => { zoom = Math.min(2.5, zoom + 0.25); $("#doc").style.width = zoom * 100 + "%"; };
  $("#zo").onclick = () => { zoom = Math.max(0.5, zoom - 0.25); $("#doc").style.width = zoom * 100 + "%"; };
  view.querySelectorAll("[data-do]").forEach((b) => b.addEventListener("click", async () => {
    const act = b.dataset.do;
    if (act === "confirm") save(async () => { await api(`/api/invoices/${id}/confirm-all`, { method: "POST", body: { role: role() } }); toast("Values confirmed. Checks re-run.", "ok"); });
    if (act === "approve") save(async () => { await api(`/api/invoices/${id}/approve`, { method: "POST", body: { role: role() } }); toast(`Approved as ${role()}.`, "ok"); });
    if (act === "reject") {
      const reason = await modal(`<h3>Reject this invoice?</h3><p>The vendor will need to send a corrected invoice. The reason is saved in the audit log.</p>
        <textarea placeholder="e.g. Duplicate of NOS-1001, already paid"></textarea>
        <div class="acts"><button class="btn ghost" data-act="cancel">Cancel</button><button class="btn bad" data-act="ok">Reject</button></div>`);
      if (reason !== null) save(async () => { await api(`/api/invoices/${id}/reject`, { method: "POST", body: { reason, role: role() } }); toast("Invoice rejected.", "ok"); });
    }
    if (act === "override") {
      const reason = await modal(`<h3>Override the exception?</h3><p>The invoice goes to normal approval (never auto-approved). Your reason is saved in the audit log.</p>
        <textarea placeholder="e.g. Price increase agreed by phone with the vendor on Dec 2"></textarea>
        <div class="acts"><button class="btn ghost" data-act="cancel">Cancel</button><button class="btn warn" data-act="ok">Override and send to approval</button></div>`);
      if (reason !== null) save(async () => { await api(`/api/invoices/${id}/override`, { method: "POST", body: { reason, role: role() } }); toast("Sent to approval.", "ok"); });
    }
    if (act === "post" || act === "payload") {
      const t = b.dataset.t;
      const p = await api(`/api/invoices/${id}/payload/${t}`);
      const ok = await modal(`<h3>${t === "xero" ? "Xero" : "QuickBooks Online"} bill <span class="sim">SIMULATION</span></h3>
        <p>${esc(p.would_call)}<br>In a real setup this is sent with your OAuth connection. In this demo it is only built and logged.</p>
        <pre class="code">${esc(JSON.stringify(p.body, null, 2))}</pre>
        <div class="acts"><button class="btn ghost" data-act="cancel">Close</button>${act === "post" ? `<button class="btn" data-act="ok">${I("send")} Log simulated post</button>` : ""}</div>`);
      if (ok && act === "post") save(async () => { await api(`/api/invoices/${id}/post/${t}`, { method: "POST" }); toast("Simulated post logged.", "ok"); });
    }
  }));
  const ch = inv.checks || {};
  const firstRef = ((ch.review || [])[0] || {}).ref
    || ((ch.math || []).find((m) => m.status === "fail") || { refs: [] }).refs[0]
    || (((ch.match || {}).lines || []).find((l) => l.status === "fail") || {}).ref;
  if (firstRef && !locked(inv)) setTimeout(() => highlight(firstRef), 300);
  view.querySelectorAll(".match tr[data-ref]").forEach((tr) => tr.addEventListener("click", () => highlight(tr.dataset.ref)));
}

/* ---------------------------------------------------------------- POs */
async function orders() {
  crumbs("<b>Purchase orders &amp; goods receipts</b>");
  const m = await api("/api/master");
  const rec = (po) => m.receipts.filter((r) => r.po_number === po);
  view.innerHTML = `<p class="muted" style="margin-top:0">Fictional master data used for the three-way match. In a real project this comes from your ERP or accounting system.</p>
  <div class="table-wrap"><table><thead><tr><th>PO</th><th>Vendor</th><th>Date</th><th>Lines (ordered → received)</th><th>Receipt</th></tr></thead><tbody>
  ${m.purchase_orders.map((p) => {
    const rs = rec(p.po_number);
    return `<tr><td><b class="num">${esc(p.po_number)}</b></td><td>${esc(p.vendor)}</td><td class="muted">${shortDate(p.date)}</td>
      <td>${p.lines.map((l, i) => {
        const got = rs.reduce((s, r) => s + Number((r.lines[i] || {}).qty_received || 0), 0);
        return `<div style="font-size:12.5px">${esc(l.description)} · <span class="num">${l.qty} @ ${money(l.unit_price)}</span> → <span class="num ${got < l.qty ? "" : "muted"}" style="${got < l.qty ? "color:var(--warn);font-weight:700" : ""}">${got} received</span></div>`;
      }).join("")}</td>
      <td>${rs.map((r) => `<span class="chip c-ok">${esc(r.receipt_number)}</span>`).join(" ") || '<span class="chip c-warn">none</span>'}</td></tr>`;
  }).join("")}</tbody></table></div>
  <h3 class="mt">Vendor list</h3>
  <div class="table-wrap"><table><thead><tr><th>Vendor</th><th>Email</th><th>Expense account</th><th>Code</th></tr></thead><tbody>
  ${m.vendors.map((v) => `<tr><td><b>${esc(v.name)}</b></td><td class="muted">${esc(v.email)}</td><td>${esc(v.category)}</td><td class="num">${esc(v.account_code)}</td></tr>`).join("")}
  </tbody></table></div>`;
}

/* ---------------------------------------------------------------- integrations */
async function integrations() {
  crumbs("<b>Export &amp; sync</b>");
  const log = await api("/api/sync-log");
  view.innerHTML = `
  <div class="grid int-grid">
    <div class="card int-card"><div class="logo2" style="background:#2ca01c">QB</div><b>QuickBooks Online</b> <span class="sim">SIMULATION</span>
      <p>Approved invoices become Bills (vendor, dates, lines, expense account). The API payload is built and logged, not sent. Real posting needs your QuickBooks OAuth app.</p>
      <a class="btn ghost" href="/api/export/quickbooks.csv">${I("download")} Bill import CSV</a></div>
    <div class="card int-card"><div class="logo2" style="background:#13b5ea">X</div><b>Xero</b> <span class="sim">SIMULATION</span>
      <p>Approved invoices become ACCPAY bills with account codes and tax type. CSV matches Xero's bill import columns.</p>
      <a class="btn ghost" href="/api/export/xero.csv">${I("download")} Bill import CSV</a></div>
    <div class="card int-card"><div class="logo2" style="background:#217346">XL</div><b>Excel report</b> <span class="chip c-ok">real file</span>
      <p>All invoices with status, totals, three-way match result and issues, plus every line item on a second sheet.</p>
      <div class="row"><a class="btn ghost" href="/api/export/invoices.xlsx?scope=all">${I("download")} All invoices</a>
      <a class="btn ghost" href="/api/export/invoices.xlsx">${I("download")} Approved only</a></div></div>
  </div>
  <h3 class="mt">Sync log</h3>
  <div class="table-wrap"><table><thead><tr><th>When</th><th>Target</th><th>Invoice</th><th>Result</th><th></th></tr></thead><tbody>
  ${log.map((l, i) => `<tr><td class="muted">${when(l.ts)}</td><td><b>${l.target === "xero" ? "Xero" : "QuickBooks"}</b></td>
    <td><a href="#/invoice/${l.invoice_id}">${esc(l.vendor)} · ${esc(l.invoice_number)}</a></td><td><span class="sim">${esc(l.result)}</span></td>
    <td><button class="btn ghost sm" data-i="${i}">${I("eye")} Payload</button></td></tr>`).join("") || '<tr><td colspan="5" class="empty">Nothing posted yet. Approve an invoice and press “Post”.</td></tr>'}
  </tbody></table></div>`;
  view.querySelectorAll("[data-i]").forEach((b) => (b.onclick = () => {
    const p = log[b.dataset.i].payload;
    modal(`<h3>Payload <span class="sim">SIMULATION</span></h3><p>${esc(p.would_call)}</p><pre class="code">${esc(JSON.stringify(p.body, null, 2))}</pre>
      <div class="acts"><button class="btn ghost" data-act="cancel">Close</button></div>`);
  }));
}

/* ---------------------------------------------------------------- audit + settings */
async function auditPage() {
  crumbs("<b>Audit log</b>");
  const rows = await api("/api/audit?limit=500");
  view.innerHTML = `<p class="muted" style="margin-top:0">Every upload, correction, approval, override, export and simulated post is recorded with who and when. Corrections keep the old value.</p>
  <div class="table-wrap"><table><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Invoice</th><th>Detail</th></tr></thead><tbody>
  ${rows.map((a) => `<tr><td class="muted" style="white-space:nowrap">${when(a.ts)}</td><td>${esc(a.actor)}</td><td><span class="chip">${esc(a.action.replace(/_/g, " "))}</span></td>
    <td>${a.invoice_id ? `<a href="#/invoice/${a.invoice_id}">#${a.invoice_id}</a>` : ""}</td><td class="muted">${esc(a.detail)}</td></tr>`).join("")}
  </tbody></table></div>`;
}

async function settingsPage() {
  crumbs("<b>Rules</b>");
  const s = await api("/api/settings");
  const fmt = (v) => Number(v).toLocaleString("en-US");
  view.innerHTML = `<div class="card">
    <h3>${I("sliders")} Approval and check rules <span class="sub">changes re-check every open invoice</span></h3>
    <div class="form">
      <label>Auto-approve up to ($)<input name="auto_approve_limit" value="${esc(s.auto_approve_limit)}"><small>Only when the PO and goods receipt match and every check passes.</small></label>
      <label>Two approvers above ($)<input name="two_level_limit" value="${esc(s.two_level_limit)}"><small>Above this, approver 1 and then approver 2.</small></label>
      <label>Approver 1<input name="approver_1" value="${esc(s.approver_1)}"></label>
      <label>Approver 2<input name="approver_2" value="${esc(s.approver_2)}"></label>
      <label>PO price tolerance (%)<input name="price_tolerance_pct" value="${esc(s.price_tolerance_pct)}"><small>Invoice price may differ from the PO by this much.</small></label>
      <label>Confidence needed (0.50–0.99)<input name="review_threshold" value="${esc(s.review_threshold)}"><small>Below this, a person must confirm the value.</small></label>
    </div>
    <div class="rule-viz">
      <div><b>≤ $${fmt(s.auto_approve_limit)}</b>Auto-approved if matched and clean</div>
      <div><b>$${fmt(s.auto_approve_limit)} – $${fmt(s.two_level_limit)}</b>${esc(s.approver_1)}</div>
      <div><b>&gt; $${fmt(s.two_level_limit)}</b>${esc(s.approver_1)} → ${esc(s.approver_2)}</div>
    </div>
    <div class="row mt"><button class="btn" id="save">${I("check")} Save rules</button></div>
  </div>`;
  $("#save").onclick = async () => {
    const body = {};
    view.querySelectorAll(".form input").forEach((i) => (body[i.name] = i.value));
    try { await api("/api/settings", { method: "PUT", body }); toast("Rules saved. Open invoices re-checked.", "ok"); route(); } catch (e) { toast(e.message, "bad"); }
  };
}

/* ---------------------------------------------------------------- start */
setTheme(document.documentElement.dataset.theme || "dark");
hydrateIcons();
route();
