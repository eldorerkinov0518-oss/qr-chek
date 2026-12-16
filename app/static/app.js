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
  const r = await fetch(path, o);
  let data = null;
  try { data = await r.json(); } catch { data = null; }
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
  if (!$("#view-sozlamalar").hidden) loadSettings();
}));

/* ---------- navigatsiya ---------- */
function show(view) {
  if (!["cheklar", "hisobot", "sozlamalar"].includes(view)) view = "cheklar";
  $$(".view").forEach((v) => (v.hidden = v.id !== "view-" + view));
  $$(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  if (view === "cheklar") setTimeout(() => $("#scan").focus(), 50);
  if (view === "hisobot") loadReport();
  if (view === "sozlamalar") loadSettings();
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
      <td><div class="b">${esc(r.seller || t("waitingSoliq"))}</div><div class="sub clamp">${esc(r.status === "pending" ? "№" + r.number : (r.first_item || "") + " · " + t("products", { n: r.items_count }))}</div></td>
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
    <button class="btn sm" data-a="refresh">${t("bRefresh")}</button>
    <button class="btn sm primary" data-a="soliq">${t("bSoliq")}</button>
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
    busy(e.target, true);
    try { const x = await api(`/api/kabinet/verify/${id}`, { method: "POST" }); toast(tm(x.message), x.ok ? "ok" : x.status ? "bad" : "warn"); load(); } catch (er) { toast(er.message, "bad"); } finally { busy(e.target, false); }
  };
}

async function delReceipt(id) {
  if (!confirm(t("delConfirm"))) return;
  await api(`/api/receipts/${id}`, { method: "DELETE" });
  S.sel = null; S.checked.delete(id);
  load(false);
}

function busy(btn, on) { if (!btn) return; btn.disabled = on; if (on) { btn.dataset.t = btn.textContent; btn.textContent = t("wait"); } else if (btn.dataset.t) btn.textContent = btn.dataset.t; }

/* ---------- my.soliq.uz ---------- */
async function kabinetFill(id, btn) {
  busy(btn, true);
  try {
    const x = await api(`/api/kabinet/fill/${id}`, { method: "POST" });
    if (x.already) { toast(tm(x.message), "ok"); load(); return; }
    const mm = x.fill.mismatches;
    toast(mm.length ? t("attention") + mm.map(tm).join("; ") : tm(x.message), mm.length || !x.fill.rrn_filled ? "warn" : "ok");
  } catch (e) { toast(e.message, "bad"); } finally { busy(btn, false); }
}

async function refreshStatuses(ids, btn) {
  busy(btn, true);
  const st = toastSticky(t("refreshing"));
  try { await api("/api/kabinet/refresh", { method: "POST", body: { ids } }); toast(t("refreshed"), "ok"); load(); }
  catch (e) { toast(e.message, "bad"); }
  finally { st.remove(); busy(btn, false); }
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
    try {
      await api("/api/kabinet/open", { method: "POST" });
      await api("/api/kabinet/send", { method: "POST", body: { ids, confirm: true } });
      pollJob();
    } catch (e) { toast(e.message, "bad"); }
  };
}

async function pollJob() {
  const st = toastSticky(t("sending"));
  for (;;) {
    await new Promise((r) => setTimeout(r, 1500));
    const { job } = await api("/api/kabinet/state");
    st.textContent = t("sendingN", { d: job.done, t: job.total });
    if (!job.running) {
      st.remove();
      const ok = job.results.filter((r) => r.ok).length, bad = job.results.length - ok;
      toast(bad ? t("doneSome", { ok, bad }) : t("doneAll", { ok }), bad ? "warn" : "ok");
      job.results.filter((r) => !r.ok).forEach((r) => toast(`${r.seller || "—"}: ${tm(r.message)}`, "bad"));
      S.checked.clear();
      load();
      return;
    }
  }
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
  scanTimer = setTimeout(() => { if (/[?&](s|ы)=\d{6,}/i.test(scan.value)) submitScan(scan.value); }, 400);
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
  const f = $("#settingsForm");
  for (const k of ["name", "inn", "address", "vat_code", "account", "mfo"]) f[k].value = st.company[k] || "";
  f.fuel_liter.checked = !!st.fuel_liter;
  f.auto_export.checked = !!st.auto_export;
  f.export_dir.value = st.export_dir || "";
  f.lan_enabled.checked = !!st.lan_enabled;
  f.lan_pin.value = st.lan_pin || "";
  f.tg_token.value = "";
  f.tg_token.placeholder = st.tg_token_set ? t("setTokenSet") : "123456:ABC-…";
  $("#botStatus").textContent = st.tg_token_set ? `${st.bot_name || "Bot"} — ${tm(st.bot_status)}` : t("setNoToken");
  $("#lanUrls").innerHTML = st.lan_urls.length ? st.lan_urls.map((u) => `<code>${esc(u)}</code>`).join(" ") : t("setNoLan");
  $("#tgUsers").innerHTML = (st.tg_allowed || []).map((u) => `<li>${esc(u)} <button type="button" class="linkbtn" data-rm="${esc(u)}">${t("setRemove")}</button></li>`).join("") || `<li class="muted">${t("setNobody")}</li>`;
  $("#tgReq").innerHTML = (st.tg_requests || []).filter((r) => !(st.tg_allowed || []).includes(r.id)).map((r) => `<li>${esc(r.name)} ${r.username ? "@" + esc(r.username) : ""} (${esc(r.id)}) <button type="button" class="linkbtn" data-ok="${esc(r.id)}">${t("setAllow")}</button></li>`).join("") || `<li class="muted">${t("setNoReq")}</li>`;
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
    fuel_liter: f.fuel_liter.checked, auto_export: f.auto_export.checked, export_dir: f.export_dir.value.trim(),
    lan_enabled: f.lan_enabled.checked, lan_pin: f.lan_pin.value.trim(),
  };
  if (body.lan_enabled && body.lan_pin.length < 4) { toast(t("pinErr"), "bad"); return; }
  if (f.tg_token.value.trim()) body.tg_token = f.tg_token.value.trim();
  await api("/api/settings", { method: "PUT", body });
  toast(t("saved"), "ok");
  setTimeout(loadSettings, 1500);
};

/* ---------- boshlash ---------- */
(async () => {
  renderLang();
  emptyDetail();
  S.month = new Date().toISOString().slice(0, 7);
  api("/api/settings").then((st) => { S.settings = st; renderLang(); }).catch(() => {});
  await load(false).catch((e) => toast(e.message, "bad"));
  show((location.hash || "#cheklar").slice(1));
  setInterval(() => { if (!$("#view-cheklar").hidden && !document.hidden && !$(".modal:not([hidden])")) load(); }, 15000); // botdan kelgan cheklar
})();
