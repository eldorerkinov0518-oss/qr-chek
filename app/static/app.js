"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (x, d = 2) => Number(x || 0).toLocaleString("ru-RU", { minimumFractionDigits: d, maximumFractionDigits: d });
const qtyf = (x) => Number(x || 0).toLocaleString("ru-RU", { maximumFractionDigits: 3 });
const fmtDt = (dt) => (dt ? `${dt.slice(8, 10)}.${dt.slice(5, 7)}` : "");
const fmtTime = (dt) => (dt ? dt.slice(11, 16) : "");
const fmtDate = (d) => (d && /^\d{4}-\d{2}-\d{2}/.test(d) ? `${d.slice(8, 10)}.${d.slice(5, 7)}.${d.slice(0, 4)}` : d || "");

const S = { month: "", rows: [], sel: null, checked: new Set(), settings: {} };

async function api(path, opts = {}) {
  const o = { ...opts, headers: { ...(opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(opts.headers || {}) } };
  if (o.body && typeof o.body !== "string" && !(o.body instanceof FormData)) o.body = JSON.stringify(o.body);
  let r;
  try { r = await fetch(path, o); } catch (e) { netLost(); throw e; }
  let data = null;
  try { data = await r.json(); } catch { data = null; }
  if (r.status === 401 && data && data.login) showLogin(data.no_admin);
  if (!r.ok) { const e = new Error(tm((data && data.message) || `${t("errPrefix")} ${r.status}`)); e.data = data; e.status = r.status; throw e; }
  return data;
}

function toast(text, kind = "") {
  const d = document.createElement("div");
  d.className = "toast " + kind;
  d.textContent = text;
  $("#toasts").appendChild(d);
  setTimeout(() => d.remove(), kind === "bad" ? 8000 : 5000);
}
function toastSticky(text) { const d = document.createElement("div"); d.className = "toast"; d.textContent = text; $("#toasts").appendChild(d); return d; }

/* ---------- til ---------- */
function renderLang() {
  applyI18n();
  $$(".lang button").forEach((b) => b.classList.toggle("on", b.dataset.lang === LANG));
  if (S.settings.company && S.settings.company.name) $("#companyName").textContent = S.settings.company.name;
}
$$(".lang button").forEach((b) => (b.onclick = () => {
  setLang(b.dataset.lang);
  renderLang();
  load();
  if (!$("#view-hisobot").hidden) loadReport();
  if (!$("#view-fakturalar").hidden) loadFakturas();
  if (!$("#view-sozlamalar").hidden) loadSettings();
}));

/* ---------- navigatsiya ---------- */
function show(view) {
  if (!["cheklar", "fakturalar", "hisobot", "sozlamalar"].includes(view)) view = "cheklar";
  $$(".view").forEach((v) => (v.hidden = v.id !== "view-" + view));
  $$(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  if (view === "cheklar") setTimeout(() => $("#scan").focus(), 50);
  if (view === "hisobot") loadReport();
  if (view === "sozlamalar") loadSettings();
  if (view === "fakturalar") { loadFakturas().catch((e) => toast(e.message, "bad")); setTimeout(() => $("#fScan").focus(), 50); }
}
$$(".nav a").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); history.replaceState(null, "", "#" + a.dataset.view); show(a.dataset.view); }));

/* ---------- cheklar roʻyxati ---------- */
async function load(keepSel = true) {
  const d = await api("/api/receipts" + (S.month ? `?month=${S.month}` : ""));
  S.rows = d.receipts;
  fillMonths(d.months);
  const s = d.summary;
  $("#kCount").textContent = s.count;
  $("#kCountSub").textContent = s.pending ? t("pendingN", { n: s.pending }) : s.warnings ? t("checkN", { n: s.warnings }) : " ";
  $("#kCountSub").className = "k-s" + (s.warnings || s.pending ? " bad" : "");
  $("#kTotal").textContent = money(s.total, 0);
  $("#kNet").textContent = money(s.net, 0);
  $("#kVat").textContent = money(s.vat, 0);
  $("#subtitle").textContent = t("subtitle", { m: monthName(S.month), n: s.count });
  renderRows();
  if (keepSel && S.sel && S.rows.some((r) => r.id === S.sel)) openDetail(S.sel);
  else if (!S.sel || !S.rows.some((r) => r.id === S.sel)) emptyDetail();
}
function emptyDetail() { $("#detail").innerHTML = `<div class="empty"><div class="empty-h">${t("pickH")}</div><div class="muted">${t("pickP")}</div></div>`; }

function fillMonths(months) {
  const cur = new Date().toISOString().slice(0, 7);
  const all = [...new Set([cur, ...months])].sort().reverse();
  for (const sel of [$("#month"), $("#month2")]) {
    const v = sel.value || S.month;
    sel.innerHTML = `<option value="">${t("allMonths")}</option>` + all.map((m) => `<option value="${m}">${monthName(m)}</option>`).join("");
    sel.value = v;
  }
}

function chip(r) {
  if (r.status === "pending") return `<span class="chip pend">${t("stPending")}</span>`;
  if (r.soliq_status === "registered") return `<span class="chip ok" title="${esc(fmtDate(r.soliq_date))}">✓ ${t("stSoliqReg")}</span>`;
  if (r.soliq_status === "deleted") return `<span class="chip bad">${t("stSoliqDel")}</span>`;
  if (!(r.vat > 0)) return `<span class="chip exp" title="${esc(t("stNoVatTip"))}">${t("stNoVat")}</span>`;
  if (r.warnings && r.warnings.length) return `<span class="chip warn">${t("stCheck")}</span>`;
  if (!r.rrn) return `<span class="chip warn">${t("stNoRrn")}</span>`;
  return `<span class="chip ready">${t("stReady")}</span>`;
}

function renderRows() {
  $("#empty").hidden = S.rows.length > 0;
  $("#rows").innerHTML = S.rows.map((r) => `
    <tr data-id="${r.id}" class="${r.id === S.sel ? "sel" : ""}">
      <td><label class="sr" for="c${r.id}">${t("pick")}</label><input type="checkbox" id="c${r.id}" class="pick" data-id="${r.id}" ${S.checked.has(r.id) ? "checked" : ""}>
        <span class="b">${fmtDt(r.dt)}</span> <span class="muted">${fmtTime(r.dt)}</span></td>
      <td><div class="b">${esc(r.seller || t("waitingSoliq"))}</div><div class="sub clamp">${esc(r.status === "pending" ? "№" + r.number : (r.first_item || "") + " · " + t("products", { n: r.items_count }))}</div>${isServer() && r.created_by_name ? `<div class="sub">${esc(t("byWhom", { n: r.created_by_name }))}</div>` : ""}</td>
      <td class="r b num">${r.status === "ok" ? money(r.total, 0) : "—"}</td>
      <td>${chip(r)}</td>
    </tr>`).join("");
  updateBatchBar();
}

$("#rows").addEventListener("click", (e) => {
  if (e.target.classList.contains("pick")) {
    const id = +e.target.dataset.id;
    e.target.checked ? S.checked.add(id) : S.checked.delete(id);
    updateBatchBar();
    return;
  }
  if (e.target.tagName === "LABEL") return;
  const tr = e.target.closest("tr");
  if (tr) openDetail(+tr.dataset.id);
});

function updateBatchBar() {
  let bar = $("#batchBar");
  if (!S.checked.size) { if (bar) bar.remove(); return; }
  if (!bar) {
    bar = document.createElement("div");
    bar.id = "batchBar";
    bar.className = "batch";
    $(".list").prepend(bar);
  }
  bar.innerHTML = `<span>${t("selected", { n: `<b>${S.checked.size}</b>` })}</span>
    <button class="btn sm" data-a="1c">${t("b1c")}</button>
    <button class="btn sm" data-a="xlsx">${t("bExcel")}</button>
    ${canSend() ? `<button class="btn sm" data-a="refresh">${t("bRefresh")}</button>` : ""}
    ${canSend() ? `<button class="btn sm primary" data-a="soliq">${t("bSoliq")}</button>` : ""}
    <button class="btn sm ghost icon-x" data-a="clear" title="${esc(t("bCancel"))}" aria-label="${esc(t("bCancel"))}">✕</button>`;
  bar.onclick = (e) => {
    const a = e.target.dataset.a;
    const ids = [...S.checked].join(",");
    if (a === "1c") location.href = `/export/1c?ids=${ids}`;
    if (a === "xlsx") location.href = `/export/reestr.xlsx?ids=${ids}`;
    if (a === "soliq") confirmBatch();
    if (a === "refresh") refreshStatuses([...S.checked], e.target);
    if (a === "clear") { S.checked.clear(); renderRows(); }
  };
}

/* ---------- chek tafsiloti ---------- */
async function openDetail(id) {
  S.sel = id;
  $$("#rows tr").forEach((tr) => tr.classList.toggle("sel", +tr.dataset.id === id));
  const r = await api(`/api/receipts/${id}`);
  const box = $("#detail");
  if (r.status === "pending") {
    box.innerHTML = `<div class="d-h"><div><div class="sub">${t("receiptNo", { n: esc(r.number) })} · ${fmtDt(r.dt)} ${fmtTime(r.dt)}</div><h2>${t("notFormed")}</h2></div></div>
      <div class="note-box info"><div class="t2">${t("stPending")}</div>${esc(tm(r.error))}<div class="row"><button class="btn sm primary" id="dRetry">${t("retry")}</button><a class="btn sm" href="${esc(r.url)}" target="_blank" rel="noopener">${t("openSoliq")}</a></div></div>
      <div class="d-f"><button class="btn danger" id="dDel">${t("del")}</button></div>`;
    $("#dRetry").onclick = async () => { const x = await api(`/api/receipts/${id}/retry`, { method: "POST" }); toast(x.ok ? t("gotIt") : tm(x.message), x.ok ? "ok" : "warn"); load(); };
    $("#dDel").onclick = () => delReceipt(id);
    return;
  }
  const items = r.items.map((it) => {
    const tonna = it.unit.toLowerCase().startsWith("тонн");
    return `<tr><td><div class="b">${esc(it.name)}</div><div class="sub">${t("thMxik")} ${esc(it.mxik)} · ${esc(it.mxik_name)}</div></td>
      <td class="r num">${qtyf(it.qty)}<div class="${tonna ? "unit-warn" : "sub"}"><button class="linkbtn unit" data-i="${it.i}" data-u="${esc(it.unit)}" title="${esc(t("unitTip"))}">${esc(it.unit || "—")}</button></div></td>
      <td class="r num">${money(it.net)}</td><td class="r num">${money(it.vat)}<div class="sub">${it.vat_rate}%</div></td><td class="r b num">${money(it.total)}</td></tr>`;
  }).join("");
  const warns = r.warnings.length ? `<div class="note-box"><div class="t2">${t("checkH")}</div>${r.warnings.map((w) => esc(tm(w))).join("<br>")}</div>` : "";
  const isCard = r.card > 0, hasVat = r.vat > 0;
  let soliqBox;
  if (!hasVat) soliqBox = `<div class="note-box info"><div class="t2">${t("noVatH")}</div>${t("noVatP")}</div>`;
  else if (r.soliq_status === "registered") soliqBox = `<div class="note-box ok"><div class="t2">✓ ${t("soliqRegH")}</div>${t("soliqDate", { d: esc(fmtDate(r.soliq_date)) })}${r.rrn ? " · RRN " + esc(r.rrn) : ""}<div class="row"><button class="btn sm" id="dVerify">${t("bRefresh")}</button></div></div>`;
  else if (r.soliq_status === "deleted") soliqBox = `<div class="note-box bad"><div class="t2">${t("soliqDelH")}</div>${t("soliqDate", { d: esc(fmtDate(r.soliq_date)) })}<div class="row"><button class="btn sm primary" id="dFill">${t("fillForm")}</button><button class="btn sm" id="dVerify">${t("bRefresh")}</button></div></div>`;
  else soliqBox = `<div class="soliq-box"><div class="t2">${t("soliqBoxH")}</div>
        <div class="rrn-row"><label>${t("rrnLabel")}<input id="dRrn" inputmode="numeric" maxlength="12" placeholder="${esc(t("rrnPh"))}" value="${esc(r.rrn)}"></label>
        <button class="btn sm" id="dRrnSave">${t("save")}</button></div>
        <div class="row"><button class="btn sm primary" id="dFill" ${isCard ? "" : `disabled title="${esc(t("notCard"))}"`}>${t("fillForm")}</button><button class="btn sm" id="dVerify">${t("checkSent")}</button></div></div>`;
  box.innerHTML = `
    <div class="d-h"><div><div class="sub">${t("receiptNo", { n: esc(r.number) })} · ${fmtDate(r.dt)} ${r.dt.slice(11, 19)}</div>
      <h2>${esc(r.seller)}</h2><div class="sub addr">${t("thStir")} ${esc(r.stir)} · ${esc(r.address)}</div></div>
      <div class="r"><div class="sub">${t("payment")}</div><div class="b pay">${isCard ? t("card") + (r.card_type ? " · " + esc(r.card_type) : "") : t("cash")}</div>
      <a href="${esc(r.url)}" target="_blank" rel="noopener" class="small">${t("openSoliq")}</a></div></div>
    <div class="scroll-x"><table class="t"><thead><tr><th scope="col" style="width:40%">${t("thProduct")}</th><th scope="col" class="r" style="width:13%">${t("thQty")}</th><th scope="col" class="r" style="width:17%">${t("thNet")}</th><th scope="col" class="r" style="width:14%">${t("thVat")}</th><th scope="col" class="r" style="width:16%">${t("total")}</th></tr></thead>
    <tbody>${items}</tbody><tfoot><tr><td>${t("total")}</td><td><br></td><td class="r num">${money(r.net)}</td><td class="r num">${money(r.vat)}</td><td class="r num">${money(r.total)}</td></tr></tfoot></table></div>
    ${warns}${soliqBox}
    <div class="d-f"><a class="btn" href="/export/1c?ids=${id}">${t("b1c")}${r.exported_1c ? " ✓" : ""}</a>
    <button class="btn" id="dNote">${r.note ? t("note") + ": " + esc(r.note.slice(0, 24)) : t("addNote")}</button><button class="btn danger" id="dDel">${t("del")}</button></div>`;
  $$(".unit", box).forEach((b) => (b.onclick = async () => {
    const u = prompt(t("unitPrompt"), b.dataset.u);
    if (u === null) return;
    await api(`/api/receipts/${id}/unit`, { method: "POST", body: { item: +b.dataset.i, unit: u } });
    openDetail(id);
  }));
  $("#dNote").onclick = async () => { const n = prompt(t("notePrompt"), r.note || ""); if (n === null) return; await api(`/api/receipts/${id}/note`, { method: "POST", body: { note: n } }); openDetail(id); };
  $("#dDel").onclick = () => delReceipt(id);
  if ($("#dRrnSave")) $("#dRrnSave").onclick = async () => {
    try { await api(`/api/receipts/${id}/rrn`, { method: "POST", body: { rrn: $("#dRrn").value } }); toast(t("rrnSaved"), "ok"); load(); } catch (e) { toast(e.message, "bad"); }
  };
  if ($("#dFill")) $("#dFill").onclick = (e) => kabinetFill(id, e.target);
  if ($("#dVerify")) $("#dVerify").onclick = async (e) => {
    try { runJobs((await api(`/api/kabinet/verify/${id}`, { method: "POST" })).items, e.target); } catch (er) { toast(er.message, "bad"); }
  };
  if (!canSend()) $$("#dFill, #dVerify, #dRrnSave", box).forEach((b) => (b.hidden = true));
}

async function delReceipt(id) {
  if (!confirm(t("delConfirm"))) return;
  await api(`/api/receipts/${id}`, { method: "DELETE" });
  S.sel = null; S.checked.delete(id);
  load(false);
}

function busy(btn, on) { if (!btn) return; btn.disabled = on; if (on) { btn.dataset.t = btn.textContent; btn.textContent = t("wait"); } else if (btn.dataset.t) btn.textContent = btn.dataset.t; }

/* ---------- my.soliq.uz (navbat orqali) ---------- */
const isServer = () => S.settings.mode === "server";
const canSend = () => !S.settings.me || S.settings.me.can_send_soliq;

/* API javobidagi elementlar: {id, job} — navbatga qoʻyildi; {id, ok, message} — darhol javob */
async function runJobs(items, btn) {
  items.filter((x) => !x.job).forEach((x) => toast(`${x.seller ? x.seller + ": " : ""}${tm(x.message)}`, x.ok ? "ok" : "warn"));
  const ids = items.filter((x) => x.job).map((x) => x.job);
  if (!ids.length) { load(); return; }
  busy(btn, true);
  const st = toastSticky(isServer() ? t("queued") : t("jobRunning"));
  let warned = false;
  try {
    for (;;) {
      await new Promise((r) => setTimeout(r, 1500));
      const { jobs } = await api(`/api/jobs?ids=${ids.join(",")}`);
      const done = jobs.filter((j) => j.status === "done" || j.status === "error");
      st.textContent = `${t("jobRunning")} ${done.length}/${ids.length}`;
      if (isServer() && !warned) {
        const k = await api("/api/kabinet/state").catch(() => ({}));
        if (k.agent_online === false) { toast(t("jobWait"), "warn"); warned = true; }
      }
      if (done.length === ids.length) {
        const ok = done.filter((j) => j.status === "done").length, bad = done.length - ok;
        if (done.length === 1) toast(`${done[0].seller ? done[0].seller + ": " : ""}${tm(done[0].message)}`, bad ? "bad" : "ok");
        else {
          toast(bad ? t("jobsDone", { ok, bad }) : t("jobsDoneAll", { ok }), bad ? "warn" : "ok");
          done.filter((j) => j.status === "error").forEach((j) => toast(`${j.seller || "—"}: ${tm(j.message)}`, "bad"));
        }
        break;
      }
    }
  } catch (e) { toast(e.message, "bad"); }
  finally { st.remove(); busy(btn, false); load(); }
}

async function kabinetFill(id, btn) {
  try { runJobs((await api(`/api/kabinet/fill/${id}`, { method: "POST" })).items, btn); } catch (e) { toast(e.message, "bad"); }
}

async function refreshStatuses(ids, btn) {
  try { runJobs((await api("/api/kabinet/refresh", { method: "POST", body: { ids } })).items, btn); } catch (e) { toast(e.message, "bad"); }
}

function confirmBatch() {
  const rows = S.rows.filter((r) => S.checked.has(r.id));
  const why = (r) => (r.status !== "ok" ? t("whyNotLoaded") : r.soliq_status === "registered" ? t("whySent") : !(r.vat > 0) ? t("whyNoVat") : "");
  const m = document.createElement("div");
  m.className = "modal";
  m.innerHTML = `<div class="dialog wide"><div class="dlg-h"><h2>${t("batchH")}</h2><button class="icon" aria-label="${esc(t("close"))}" data-x>✕</button></div>
    <p class="muted small" style="margin-top:0">${t("batchP")}</p>
    <div class="scroll-x"><table class="t"><thead><tr><th scope="col" style="width:38%">${t("thSeller")}</th><th scope="col" class="r" style="width:16%">${t("thTotal")}</th><th scope="col" class="r" style="width:14%">${t("thVat")}</th><th scope="col" style="width:32%">RRN</th></tr></thead>
    <tbody>${rows.map((r) => `<tr><td>${esc(r.seller || "—")}<div class="sub">${fmtDt(r.dt)} ${fmtTime(r.dt)}</div></td><td class="r num">${money(r.total, 0)}</td><td class="r num">${money(r.vat)}</td>
      <td>${why(r) ? `<span class="chip exp">${why(r)}</span>` : r.rrn ? `<span class="small num">${esc(r.rrn)}</span>` : `<label class="sr" for="rr${r.id}">RRN</label><input class="rrn-in" id="rr${r.id}" data-id="${r.id}" inputmode="numeric" maxlength="12" placeholder="${esc(t("rrnInPh"))}">`}</td></tr>`).join("")}</tbody></table></div>
    <div class="form-err" id="bErr"></div>
    <div class="dlg-f"><button class="btn" data-x>${t("bCancel")}</button><button class="btn primary" id="bGo"></button></div></div>`;
  document.body.appendChild(m);
  const readyIds = () => rows.filter((r) => !why(r) && (r.rrn || /^\d{12}$/.test(($(`#rr${r.id}`, m) || {}).value || ""))).map((r) => r.id);
  const refresh = () => { const n = readyIds().length; $("#bGo", m).textContent = t("sendN", { n }); $("#bGo", m).disabled = !n; $("#bErr", m).textContent = ""; };
  refresh();
  m.addEventListener("input", (e) => { if (e.target.classList.contains("rrn-in")) { e.target.value = e.target.value.replace(/\D/g, ""); refresh(); } });
  m.addEventListener("click", (e) => { if (e.target.dataset.x !== undefined || e.target === m) m.remove(); });
  $("#bGo", m).onclick = async () => {
    const ids = readyIds();
    try {
      for (const inp of $$(".rrn-in", m)) if (/^\d{12}$/.test(inp.value)) await api(`/api/receipts/${inp.dataset.id}/rrn`, { method: "POST", body: { rrn: inp.value } });
    } catch (e) { $("#bErr", m).textContent = e.message; return; }
    m.remove();
    S.checked.clear();
    try { runJobs((await api("/api/kabinet/send", { method: "POST", body: { ids, confirm: true } })).items); } catch (e) { toast(e.message, "bad"); }
  };
}

/* ---------- login (server) ---------- */
let SETUP = false; // ichki serverda birinchi administratorni yaratish
function showLogin(noAdmin) {
  $("#loginModal").hidden = false;
  $("#loginErr").textContent = noAdmin ? t("loginNoAdmin") : "";
  renderLoginMode();
  setTimeout(() => $("#loginForm").username.focus(), 50);
  fetch("/api/me").then((r) => r.json()).then((d) => {
    if (!d || !d.login) return;
    SETUP = !!d.setup;
    $("#loginErr").textContent = SETUP ? "" : d.no_admin ? t("loginNoAdmin") : $("#loginErr").textContent;
    renderLoginMode();
  }).catch(() => {});
}
function renderLoginMode() {
  renderLang();
  $("#setupHint").hidden = $("#setupName").hidden = !SETUP;
  $("#loginTitle").textContent = t(SETUP ? "setupH" : "loginH");
  $("#loginBtn").textContent = t(SETUP ? "setupGo" : "loginGo");
  $("#loginForm").password.autocomplete = SETUP ? "new-password" : "current-password";
}
$("#loginForm").onsubmit = async (e) => {
  e.preventDefault();
  try { await api(SETUP ? "/api/setup-admin" : "/api/login", { method: "POST", body: Object.fromEntries(new FormData(e.target)) }); location.reload(); }
  catch (er) { $("#loginErr").textContent = er.message; }
};
$("#btnLogout").onclick = async () => { await api("/api/logout", { method: "POST" }).catch(() => {}); location.reload(); };

function applyMode() {
  const st = S.settings, srv = st.mode === "server", meU = st.me || {};
  document.body.classList.toggle("server", srv);
  $("#userBox").hidden = !srv;
  if (srv) {
    $("#uName").textContent = meU.full_name || meU.username || "";
    $("#uRole").textContent = meU.role === "admin" ? t("uAdmin") : meU.can_view_all ? t("uViewAll") : t("uOwnOnly");
  }
  const navSet = $('.nav a[data-view="sozlamalar"]');
  navSet.hidden = srv && meU.role !== "admin";
}

/* Server ishlamasa — ichki baza (Windows dasturi). Ichki bazada ishlaganda server tiklangani koʻrsatiladi. */
function netBanner(html, kind) {
  const b = $("#netBanner");
  if (!html) { b.hidden = true; b.innerHTML = ""; return; }
  b.className = "net-banner " + kind; b.innerHTML = html; b.hidden = false;
}
function netLost() {
  if (!isServer()) return;
  netBanner(`<b>${t("lostH")}</b> ${t("lostP")} <a class="btn sm" href="http://127.0.0.1:8765/#offline">${t("lostGo")}</a>`, "bad");
}
function localServerBanner(a) {
  if (!a || !a.server) { netBanner(""); return; }
  const wait = a.unsynced ? " " + t("offWait", { n: a.unsynced }) : "";
  if (!a.connected) netBanner(`<b>${t("offH")}</b> ${t("offP")}${wait}`, "warn");
  else if (location.hash === "#offline" || a.unsynced) netBanner(`<b>${t("onH")}</b> ${a.unsynced ? wait : t("onSynced")} <a class="btn sm primary" href="${esc(a.server)}/">${t("onGo")}</a>`, "ok");
  else netBanner("");
}

/* ---------- avtomatik yangilanish ---------- */
let updBusy = false, updSkip = "";
async function checkUpdate() {
  if (updBusy) return;
  let u;
  try { u = await api("/api/update"); } catch { return; }
  const b = $("#updBanner");
  if (!u.available || u.latest === updSkip) { b.hidden = true; return; }
  b.className = "net-banner ok";
  b.innerHTML = `<b>${t("updH", { v: esc(u.latest) })}</b> ${t("updCur", { c: esc(u.current) })} <button class="btn sm primary" id="updGo">${t("updGo")}</button><button class="btn sm ghost" id="updLater">${t("updLater")}</button>`;
  b.hidden = false;
  $("#updLater").onclick = () => { updSkip = u.latest; b.hidden = true; };
  $("#updGo").onclick = () => runUpdate(u);
}
async function runUpdate(u) {
  const b = $("#updBanner");
  const fail = (msg) => { updBusy = false; b.className = "net-banner bad"; b.innerHTML = `<b>${t("updFail")}</b> ${esc(tm(msg || ""))} <a class="btn sm" href="${esc(u.page)}" target="_blank" rel="noopener">${t("updManual")}</a>`; };
  updBusy = true;
  b.className = "net-banner warn";
  b.innerHTML = `<b>${t("updRun")}</b>`;
  try { await api("/api/update/install", { method: "POST" }); } catch (e) { fail(e.message); return; }
  const started = Date.now();
  const tick = async () => {
    try {
      const h = await (await fetch("/health", { cache: "no-store" })).json();
      if (h.version === u.latest) { try { sessionStorage.setItem("updDone", h.version); } catch { /* xotira yoʻq */ } location.reload(); return; }
      const st = await (await fetch("/api/update", { cache: "no-store" })).json();
      if (st && st.error && !st.installing) { fail(st.error); return; }
    } catch { /* dastur qayta ishga tushyapti */ }
    if (Date.now() - started > 8 * 60000) { fail(""); return; }
    setTimeout(tick, 3000);
  };
  setTimeout(tick, 5000);
}

async function updateAgentState() {
  try {
    const k = await api("/api/kabinet/state");
    let txt, on = true;
    if (k.server) netBanner(""); else localServerBanner(k.agent);
    if (k.server) { on = k.agent_online; txt = (on ? t("agentOn") : t("agentOff")) + (k.queue ? " · " + t("queueN", { n: k.queue }) : ""); }
    else if (k.agent && k.agent.server) { on = k.agent.connected; txt = on ? t("srvConnected", { u: k.agent.server.replace(/^https?:\/\//, "") }) : tm(k.agent.last_error) || t("srvNot"); }
    else { txt = t("via") + (k.queue ? " · " + t("queueN", { n: k.queue }) : ""); }
    $("#agentState").textContent = txt;
    $("#agentDot").classList.toggle("off", !on);
  } catch { /* login oynasi */ }
}

/* ---------- kiritish: skaner, havola ---------- */
const scan = $("#scan");
let scanTimer = null;
async function submitScan(text) {
  text = text.trim();
  if (!text) return;
  scan.value = "";
  setState(t("loadingSoliq"), true);
  try {
    handleResult(await api("/api/scan", { method: "POST", body: { text } }));
  } catch (e) {
    toast(e.message, e.status === 409 ? "warn" : "bad");
    if (e.status === 409 && e.data && e.data.id) openDetail(e.data.id);
  } finally { setState(t("scanReady"), false); scan.focus(); }
}
function setState(txt, b) { $("#scanState").textContent = txt; $("#scanState").classList.toggle("busy", b); }
function handleResult(x) {
  if (x.ok && x.row) {
    toast(`✓ ${x.row.seller} · ${money(x.row.total, 0)} · ${t("thVat")} ${money(x.row.vat)}`, "ok");
    S.sel = x.row.id;
    load();
  } else if (x.pending) { toast(tm(x.message), "warn"); load(); }
  else if (x.slip) { toast(tm(x.message), x.ok ? "ok" : "warn"); load(); }
  else toast(tm(x.message || t("errPrefix")), x.id ? "warn" : "bad");
}
scan.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); clearTimeout(scanTimer); submitScan(scan.value); } });
scan.addEventListener("input", () => {
  // Skaner Enter yubormasa: toʻliq havola kelganda oʻzi yuboriladi
  clearTimeout(scanTimer);
  scanTimer = setTimeout(() => { if (/[?&](s|ы)=\d{6,}|(tinOrPinfl|ештЩкЗштад)=\d{9,14}/i.test(scan.value)) submitScan(scan.value); }, 400);
});
document.addEventListener("keydown", (e) => {
  // Skaner har doim maydonga yozsin
  const tag = document.activeElement.tagName;
  if ($("#view-cheklar").hidden || ["INPUT", "TEXTAREA", "SELECT"].includes(tag) || e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1 || $(".modal:not([hidden])")) return;
  scan.focus();
});

/* ---------- rasm ---------- */
$("#btnImg").onclick = () => $("#fileImg").click();
$("#fileImg").onchange = (e) => { uploadImages([...e.target.files]); e.target.value = ""; };
const dz = $("#dropzone");
["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
dz.addEventListener("drop", (e) => uploadImages([...e.dataTransfer.files].filter((f) => f.type.startsWith("image/"))));
document.addEventListener("paste", (e) => {
  const imgs = [...(e.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
  if (imgs.length) { e.preventDefault(); uploadImages(imgs); }
});
async function uploadImages(files) {
  if (!files.length) return;
  setState(t("readingImgs", { n: files.length }), true);
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f, f.name || "rasm.png"));
  try {
    const { results } = await api("/api/image", { method: "POST", body: fd });
    results.forEach(handleResult);
    const failed = results.find((r) => !r.ok && r.guess && r.guess.terminal);
    if (failed) openManual(failed.guess);
    load();
  } catch (e) { toast(e.message, "bad"); } finally { setState(t("scanReady"), false); }
}

/* ---------- kamera ---------- */
let camStream = null, camLast = "", camLastAt = 0;
$("#btnCam").onclick = async () => {
  if (!navigator.mediaDevices?.getUserMedia || !window.isSecureContext) {
    // Telefonda http orqali jonli kamera ishlamaydi — telefonning oʻz kamerasi bilan suratga olish
    const fi = document.createElement("input");
    fi.type = "file"; fi.accept = "image/*"; fi.capture = "environment"; fi.multiple = true;
    fi.onchange = () => uploadImages([...fi.files]);
    fi.click();
    return;
  }
  $("#camModal").hidden = false;
  $("#camMsg").textContent = t("camP");
  try {
    camStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1280 } } });
    const v = $("#video");
    v.srcObject = camStream;
    await v.play();
    camLoop();
  } catch (e) { $("#camMsg").textContent = t("camFail") + e.message; }
};
function camLoop() {
  if (!camStream) return;
  const v = $("#video"), c = $("#camCanvas");
  if (v.videoWidth) {
    c.width = v.videoWidth; c.height = v.videoHeight;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(v, 0, 0);
    const img = ctx.getImageData(0, 0, c.width, c.height);
    const code = jsQR(img.data, img.width, img.height, { inversionAttempts: "dontInvert" });
    if (code && code.data && (code.data !== camLast || Date.now() - camLastAt > 8000)) {
      camLast = code.data; camLastAt = Date.now();
      $("#camMsg").textContent = t("camRead");
      submitScan(code.data).then(() => ($("#camMsg").textContent = t("camNext")));
    }
  }
  setTimeout(camLoop, 250);
}
function camStop() { if (camStream) camStream.getTracks().forEach((tr) => tr.stop()); camStream = null; $("#camModal").hidden = true; }
$("#camClose").onclick = camStop;

/* ---------- qoʻlda ---------- */
function openManual(g = {}) {
  const f = $("#manForm");
  f.reset();
  ["terminal", "number", "sign", "date", "time"].forEach((k) => { if (g[k]) f[k].value = g[k]; });
  $("#manErr").textContent = "";
  $("#manModal").hidden = false;
  f.terminal.focus();
}
$("#btnManual").onclick = () => openManual();
$("#manClose").onclick = $("#manCancel").onclick = () => ($("#manModal").hidden = true);
$("#manForm").addEventListener("input", () => ($("#manErr").textContent = ""));
$("#manForm").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target, body = Object.fromEntries(new FormData(f));
  if (!/^[A-Za-z]{2}\d{6,}$/.test(body.terminal.trim())) { $("#manErr").textContent = t("manErrTerm"); return; }
  if (!/^\d{2}[.\-/]\d{2}[.\-/]\d{4}$/.test(body.date.trim())) { $("#manErr").textContent = t("manErrDate"); return; }
  const btn = f.querySelector("[type=submit]");
  busy(btn, true);
  try { handleResult(await api("/api/manual", { method: "POST", body })); $("#manModal").hidden = true; }
  catch (er) { $("#manErr").textContent = er.message; }
  finally { busy(btn, false); }
};

/* ---------- eksport ---------- */
$("#month").onchange = (e) => { S.month = e.target.value; S.checked.clear(); load(false); };
$("#btnReestr").onclick = () => (location.href = "/export/reestr.xlsx" + (S.month ? `?month=${S.month}` : ""));
$("#btn1c").onclick = () => (location.href = "/export/1c" + (S.month ? `?month=${S.month}` : ""));

/* ---------- hisobot ---------- */
$("#month2").onchange = loadReport;
$("#btnReestr2").onclick = () => (location.href = "/export/reestr.xlsx" + ($("#month2").value ? `?month=${$("#month2").value}` : ""));
async function loadReport() {
  const m = $("#month2").value || S.month || new Date().toISOString().slice(0, 7);
  $("#month2").value = m;
  const d = await api(`/api/report?month=${m}`);
  const tot = (a, k) => a.reduce((s, x) => s + x[k], 0);
  $("#repSellers").innerHTML = d.sellers.map((x) => `<tr><td class="b">${esc(x.seller)}</td><td class="num">${esc(x.stir)}</td><td class="r num">${x.count}</td><td class="r num">${money(x.net)}</td><td class="r num">${money(x.vat)}</td><td class="r b num">${money(x.total)}</td></tr>`).join("")
    + (d.sellers.length ? `<tr class="tot"><td class="b">${t("total")}</td><td><br></td><td class="r b num">${tot(d.sellers, "count")}</td><td class="r b num">${money(tot(d.sellers, "net"))}</td><td class="r b num">${money(tot(d.sellers, "vat"))}</td><td class="r b num">${money(tot(d.sellers, "total"))}</td></tr>` : `<tr><td>${t("repEmpty")}</td><td><br></td><td><br></td><td><br></td><td><br></td><td><br></td></tr>`);
  $("#repGoods").innerHTML = d.goods.map((x) => `<tr><td class="small num">${esc(x.mxik)}</td><td>${esc(x.name)}</td><td class="r num">${qtyf(x.qty)} <span class="sub">${esc(x.unit)}</span></td><td class="r num">${money(x.net)}</td><td class="r num">${money(x.vat)}</td><td class="r b num">${money(x.total)}</td></tr>`).join("");
}

/* ---------- sozlamalar ---------- */
async function loadSettings() {
  const st = (S.settings = await api("/api/settings"));
  applyMode();
  const f = $("#settingsForm");
  for (const k of ["name", "inn", "address", "vat_code", "account", "mfo"]) f[k].value = (st.company || {})[k] || "";
  f.fuel_liter.checked = !!st.fuel_liter;
  f.auto_export.checked = !!st.auto_export;
  f.export_dir.value = st.export_dir || "";
  f.lan_enabled.checked = !!st.lan_enabled;
  f.lan_pin.value = st.lan_pin || "";
  f.tg_token.value = "";
  f.tg_token.placeholder = st.tg_token_set ? t("setTokenSet") : "123456:ABC-…";
  $("#botStatus").textContent = st.tg_token_set ? `${st.bot_name || "Bot"} — ${tm(st.bot_status)}` : t("setNoToken");
  $("#lanUrls").innerHTML = (st.lan_urls || []).length ? st.lan_urls.map((u) => `<code>${esc(u)}</code>`).join(" ") : t("setNoLan");
  $("#tgUsers").innerHTML = (st.tg_allowed || []).map((u) => `<li>${esc(u)} <button type="button" class="linkbtn" data-rm="${esc(u)}">${t("setRemove")}</button></li>`).join("") || `<li class="muted">${t("setNobody")}</li>`;
  $("#tgReq").innerHTML = (st.tg_requests || []).filter((r) => !(st.tg_allowed || []).includes(r.id)).map((r) => `<li>${esc(r.name)} ${r.username ? "@" + esc(r.username) : ""} (${esc(r.id)}) ${isServer() ? `<span class="muted small">— ${t("tgAttach")}</span>` : `<button type="button" class="linkbtn" data-ok="${esc(r.id)}">${t("setAllow")}</button>`}</li>`).join("") || `<li class="muted">${t("setNoReq")}</li>`;
  if (isServer()) {
    loadUsers();
    const k = await api("/api/kabinet/state").catch(() => ({}));
    $("#agentCardState").textContent = k.agent_online ? t("agentOn") : t("agentOff");
  } else {
    const ag = st.agent || {};
    $("#srvUrl").value = st.server_url || $("#srvUrl").placeholder;
    $("#srvToken").value = "";
    $("#srvToken").placeholder = st.server_agent_token_set ? t("setTokenSet") : "agt_…";
    $("#srvState").textContent = st.server_url ? (ag.connected ? t("srvConnected", { u: st.server_url }) : (tm(ag.last_error) || t("srvNot")) + " — " + st.server_url) : t("srvNot");
    $("#srvOpen").hidden = !st.server_url;
    if (st.server_url) $("#srvOpen").href = st.server_url;
    $("#srvMigrate").hidden = $("#srvDisconnect").hidden = !st.server_url;
  }
  renderLang();
}
$("#settingsForm").addEventListener("click", async (e) => {
  const rm = e.target.dataset.rm, ok = e.target.dataset.ok;
  if (!rm && !ok) return;
  let allowed = [...(S.settings.tg_allowed || [])];
  allowed = rm ? allowed.filter((x) => x !== rm) : [...new Set([...allowed, ok])];
  await api("/api/settings", { method: "PUT", body: { tg_allowed: allowed } });
  loadSettings();
});
$("#settingsForm").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  const body = {
    company: Object.fromEntries(["name", "inn", "address", "vat_code", "account", "mfo"].map((k) => [k, f[k].value.trim()])),
    fuel_liter: f.fuel_liter.checked,
  };
  if (!isServer()) Object.assign(body, { auto_export: f.auto_export.checked, export_dir: f.export_dir.value.trim(), lan_enabled: f.lan_enabled.checked, lan_pin: f.lan_pin.value.trim() });
  if (body.lan_enabled && body.lan_pin.length < 4) { toast(t("pinErr"), "bad"); return; }
  if (f.tg_token.value.trim()) body.tg_token = f.tg_token.value.trim();
  try { await api("/api/settings", { method: "PUT", body }); toast(t("saved"), "ok"); } catch (er) { toast(er.message, "bad"); }
  setTimeout(loadSettings, 1500);
};

/* server: foydalanuvchilar */
async function loadUsers() {
  const { users } = await api("/api/users");
  S.users = users;
  const urls = (isServer() && S.settings.lan_urls) || [];
  $("#srvAddr").hidden = !urls.length;
  $("#srvAddrList").innerHTML = urls.map((u) => `<code class="token">${esc(u)}</code>`).join(" ");
  $("#usersRows").innerHTML = users.map((u) => `<tr><td class="b">${esc(u.full_name || "—")}${u.tg_id ? `<div class="sub">Telegram ${esc(u.tg_id)}</div>` : ""}</td><td>${esc(u.username)}</td>
    <td><span class="chip role">${u.role === "admin" ? t("uAdmin") : t("uUser")}</span></td>
    <td class="small">${u.role === "admin" ? "" : `${u.can_view_all ? t("uViewAll") : t("uOwnOnly")}${u.can_send_soliq ? " · " + t("uSend") : ""}`}${u.active ? "" : ` <span class="chip bad">✕ ${t("uActive")}</span>`}</td>
    <td class="r"><button type="button" class="linkbtn" data-edit="${u.id}">${t("uEdit")}</button></td></tr>`).join("");
}
$("#usersRows").addEventListener("click", (e) => {
  const id = +e.target.dataset.edit;
  if (!id) return;
  const u = S.users.find((x) => x.id === id), f = $("#userForm");
  f.id.value = u.id; f.full_name.value = u.full_name; f.username.value = u.username; f.username.disabled = true;
  f.password.value = ""; f.tg_id.value = u.tg_id || ""; f.role.value = u.role;
  f.can_view_all.checked = u.can_view_all; f.can_send_soliq.checked = u.can_send_soliq; f.active.checked = u.active;
  $("#userFormH").textContent = t("uEdit") + ": " + u.username;
  $("#uPassLabel").textContent = t("uPassNew");
  f.scrollIntoView({ behavior: "smooth", block: "center" });
});
$("#userForm").addEventListener("reset", () => {
  const f = $("#userForm");
  f.username.disabled = false;
  setTimeout(() => { f.id.value = ""; $("#userFormH").textContent = t("uAdd"); $("#uPassLabel").textContent = t("uPass"); $("#userErr").textContent = ""; }, 0);
});
$("#userForm").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target, id = f.id.value;
  const body = { full_name: f.full_name.value.trim(), username: f.username.value.trim(), password: f.password.value, tg_id: f.tg_id.value.trim(),
    role: f.role.value, can_view_all: f.can_view_all.checked, can_send_soliq: f.can_send_soliq.checked, active: f.active.checked };
  try {
    await api(id ? `/api/users/${id}` : "/api/users", { method: id ? "PUT" : "POST", body });
    toast(t("saved"), "ok"); f.reset(); loadUsers();
  } catch (er) { $("#userErr").textContent = er.message; }
};
$("#agentNew").onclick = async () => {
  if (!confirm(t("agentNewConfirm"))) return;
  const { token } = await api("/api/agent-token", { method: "POST" });
  $("#agentToken").textContent = token;
  $("#agentTokenBox").hidden = false;
};

/* desktop: serverga ulanish */
$("#srvConnect").onclick = async (e) => {
  const url = $("#srvUrl").value.trim() || $("#srvUrl").placeholder, token = $("#srvToken").value.trim();
  busy(e.target, true);
  try {
    const x = await api("/api/server/connect", { method: "POST", body: { url, token } });
    toast(t("srvDone"), "ok");
    setTimeout(() => (location.href = x.server_url + "/"), 1500); // oyna darhol server saytiga oʻtadi
  }
  catch (er) { toast(er.message, "bad"); } finally { busy(e.target, false); }
};
$("#srvDisconnect").onclick = async () => { await api("/api/server/disconnect", { method: "POST" }); loadSettings(); };
$("#srvMigrate").onclick = async (e) => {
  busy(e.target, true);
  try { const x = await api("/api/server/migrate", { method: "POST" }); toast(t("srvMigrated", { a: x.added, u: x.updated, t: x.total }), "ok"); }
  catch (er) { toast(er.message, "bad"); } finally { busy(e.target, false); }
};

/* ---------- boshlash ---------- */
(async () => {
  renderLang();
  emptyDetail();
  S.month = new Date().toISOString().slice(0, 7);
  try { S.settings = await api("/api/settings"); } catch (e) { if (e.status === 401) return; }
  applyMode();
  renderLang();
  await load(false).catch((e) => toast(e.message, "bad"));
  show((location.hash || "#cheklar").slice(1));
  updateAgentState();
  try { const v = sessionStorage.getItem("updDone"); if (v) { sessionStorage.removeItem("updDone"); toast(t("updDone", { v }), "ok"); } } catch { /* xotira yoʻq */ }
  checkUpdate();
  setInterval(checkUpdate, 30 * 60000);
  setInterval(() => {
    if (document.hidden || updBusy || $(".modal:not([hidden])")) return;
    if (!$("#view-cheklar").hidden) load(); // botdan va boshqa xodimlardan kelgan cheklar
    updateAgentState();
  }, 15000);
})();
