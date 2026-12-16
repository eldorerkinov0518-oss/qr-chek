"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (x, d = 2) => Number(x || 0).toLocaleString("ru-RU", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/,/g, ",");
const qtyf = (x) => Number(x || 0).toLocaleString("ru-RU", { maximumFractionDigits: 3 });
const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentyabr", "oktyabr", "noyabr", "dekabr"];
const monthName = (m) => (m ? `${MONTHS[+m.slice(5, 7) - 1]} ${m.slice(0, 4)}` : "Barcha oylar");
const fmtDt = (dt) => (dt ? `${dt.slice(8, 10)}.${dt.slice(5, 7)}` : "");
const fmtTime = (dt) => (dt ? dt.slice(11, 16) : "");

const S = { month: "", rows: [], sel: null, checked: new Set(), settings: {} };

async function api(path, opts = {}) {
  const o = { ...opts, headers: { ...(opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(opts.headers || {}) } };
  if (o.body && typeof o.body !== "string" && !(o.body instanceof FormData)) o.body = JSON.stringify(o.body);
  const r = await fetch(path, o);
  let data = null;
  try { data = await r.json(); } catch { data = null; }
  if (!r.ok) { const e = new Error((data && data.message) || `Xato ${r.status}`); e.data = data; e.status = r.status; throw e; }
  return data;
}

function toast(text, kind = "") {
  const d = document.createElement("div");
  d.className = "toast " + kind;
  d.textContent = text;
  $("#toasts").appendChild(d);
  setTimeout(() => d.remove(), kind === "bad" ? 7000 : 4500);
}

/* ---------- navigatsiya ---------- */
function show(view) {
  $$(".view").forEach((v) => (v.hidden = v.id !== "view-" + view));
  $$(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  if (view === "cheklar") setTimeout(() => $("#scan").focus(), 50);
  if (view === "hisobot") loadReport();
  if (view === "sozlamalar") loadSettings();
}
$$(".nav a").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); history.replaceState(null, "", "#" + a.dataset.view); show(a.dataset.view); }));

/* ---------- cheklar ro'yxati ---------- */
async function load(keepSel = true) {
  const d = await api("/api/receipts" + (S.month ? `?month=${S.month}` : ""));
  S.rows = d.receipts;
  fillMonths(d.months);
  const s = d.summary;
  $("#kCount").textContent = s.count;
  $("#kCountSub").textContent = s.pending ? `${s.pending} ta kutilmoqda` : s.warnings ? `${s.warnings} tasini tekshiring` : " ";
  $("#kCountSub").className = "k-s" + (s.warnings || s.pending ? " bad" : "");
  $("#kTotal").textContent = money(s.total, 0);
  $("#kNet").textContent = money(s.net, 0);
  $("#kVat").textContent = money(s.vat, 0);
  $("#subtitle").textContent = `${monthName(S.month)} · ${s.count} ta chek`;
  renderRows();
  if (keepSel && S.sel && S.rows.some((r) => r.id === S.sel)) openDetail(S.sel);
  else if (!S.rows.length) $("#detail").innerHTML = `<div class="empty"><div class="empty-h">Chekni tanlang</div><div class="muted">Mahsulotlar va QQS shu yerda ko'rinadi.</div></div>`;
}

function fillMonths(months) {
  const cur = new Date().toISOString().slice(0, 7);
  const all = [...new Set([cur, ...months])].sort().reverse();
  for (const sel of [$("#month"), $("#month2")]) {
    const v = sel.value || S.month;
    sel.innerHTML = `<option value="">Barcha oylar</option>` + all.map((m) => `<option value="${m}">${monthName(m)}</option>`).join("");
    sel.value = v;
  }
}

function chip(r) {
  if (r.status === "pending") return `<span class="chip pend">Kutilmoqda</span>`;
  if (r.soliq_sent) return `<span class="chip ok">Soliqda ✓</span>`;
  if (r.warnings && r.warnings.length) return `<span class="chip warn">Tekshiring</span>`;
  if (!(r.vat > 0)) return `<span class="chip exp" title="Sotuvchi QQS to'lovchi emas — my.soliq.uz ga yuborilmaydi">QQSsiz</span>`;
  if (!r.rrn) return `<span class="chip warn">RRN yo'q</span>`;
  return `<span class="chip ok">Tayyor</span>`;
}

function renderRows() {
  $("#empty").hidden = S.rows.length > 0;
  $("#rows").innerHTML = S.rows.map((r) => `
    <tr data-id="${r.id}" class="${r.id === S.sel ? "sel" : ""}">
      <td><label class="sr" for="c${r.id}">Tanlash</label><input type="checkbox" id="c${r.id}" class="pick" data-id="${r.id}" ${S.checked.has(r.id) ? "checked" : ""}>
        ${fmtDt(r.dt)} <span class="muted">${fmtTime(r.dt)}</span></td>
      <td><div class="b">${esc(r.seller || "Soliqdan kutilmoqda")}</div><div class="sub">${esc(r.status === "pending" ? "№" + r.number : (r.first_item || "") + " · " + r.items_count + " mahsulot")}</div></td>
      <td class="r b">${r.status === "ok" ? money(r.total, 0) : "—"}</td>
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
  bar.innerHTML = `<span><b>${S.checked.size}</b> ta tanlandi</span>
    <button class="btn sm" data-a="1c">1C fayl</button>
    <button class="btn sm" data-a="xlsx">Excel</button>
    <button class="btn sm primary" data-a="soliq">my.soliq.uz ga yuborish</button>
    <button class="btn sm" data-a="clear">Bekor</button>`;
  bar.onclick = (e) => {
    const a = e.target.dataset.a;
    const ids = [...S.checked].join(",");
    if (a === "1c") location.href = `/export/1c?ids=${ids}`;
    if (a === "xlsx") location.href = `/export/reestr.xlsx?ids=${ids}`;
    if (a === "soliq") confirmBatch();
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
    box.innerHTML = `<div class="d-h"><div><div class="sub">Chek №${esc(r.number)} · ${fmtDt(r.dt)} ${fmtTime(r.dt)}</div><h2>Soliqda hali shakllanmagan</h2></div></div>
      <div class="note-box info"><div class="t2">Kutilmoqda</div>${esc(r.error)}<div class="row"><button class="btn sm primary" id="dRetry">Qayta urinish</button><a class="btn sm" href="${esc(r.url)}" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;text-decoration:none">Soliqda ochish</a></div></div>
      <div class="d-f"><button class="btn danger" id="dDel">O'chirish</button></div>`;
    $("#dRetry").onclick = async () => { const x = await api(`/api/receipts/${id}/retry`, { method: "POST" }); toast(x.ok ? "Chek olindi" : x.message, x.ok ? "ok" : "warn"); load(); };
    $("#dDel").onclick = () => delReceipt(id);
    return;
  }
  const items = r.items.map((it) => {
    const tonna = it.unit.toLowerCase().startsWith("тонн");
    return `<tr><td><div class="b">${esc(it.name)}</div><div class="sub">MXIK ${esc(it.mxik)} · ${esc(it.mxik_name)}</div></td>
      <td class="r">${qtyf(it.qty)}<div class="${tonna ? "unit-warn" : "sub"}"><button class="linkbtn unit" data-i="${it.i}" data-u="${esc(it.unit)}" title="O'lchov birligini o'zgartirish">${esc(it.unit || "—")}</button></div></td>
      <td class="r">${money(it.net)}</td><td class="r">${money(it.vat)}<div class="sub">${it.vat_rate}%</div></td><td class="r b">${money(it.total)}</td></tr>`;
  }).join("");
  const warns = r.warnings.length ? `<div class="note-box"><div class="t2">Tekshiring</div>${r.warnings.map(esc).join("<br>")}</div>` : "";
  const isCard = r.card > 0, hasVat = r.vat > 0;
  const soliqBox = !hasVat ? `<div class="note-box info"><div class="t2">QQSsiz chek</div>Sotuvchi QQS to'lovchi emas (QQS 0%), shuning uchun bu chek my.soliq.uz ga korporativ karta cheki sifatida yuborilmaydi. 1C fayl va reestrga kiradi.</div>` : r.soliq_sent
    ? `<div class="note-box info"><div class="t2">my.soliq.uz da ro'yxatga olingan ✓</div>${esc(r.soliq_sent.replace("T", " "))}</div>`
    : `<div class="soliq-box"><div class="t2">my.soliq.uz — korporativ karta cheki</div>
        <div class="rrn-row"><label>RRN (bank cheki)<input id="dRrn" inputmode="numeric" maxlength="12" placeholder="12 xonali raqam" value="${esc(r.rrn)}"></label>
        <button class="btn sm" id="dRrnSave">Saqlash</button></div>
        <div class="row"><button class="btn sm primary" id="dFill" ${isCard ? "" : "disabled title='Karta bilan to‘lanmagan'"}>Formani to'ldirish</button><button class="btn sm" id="dVerify">Yuborildimi?</button></div></div>`;
  box.innerHTML = `
    <div class="d-h"><div><div class="sub">Chek №${esc(r.number)} · ${fmtDt(r.dt)}.${r.dt.slice(0, 4)} ${r.dt.slice(11, 19)}</div>
      <h2>${esc(r.seller)}</h2><div class="sub" style="font-size:13px">STIR ${esc(r.stir)} · ${esc(r.address)}</div></div>
      <div class="r"><div class="sub">To'lov</div><div class="b" style="font-size:13px;margin-top:4px">${isCard ? "Bank kartasi" + (r.card_type ? " · " + esc(r.card_type) : "") : "Naqd"}</div>
      <a href="${esc(r.url)}" target="_blank" rel="noopener" class="small">Soliqda ochish</a></div></div>
    <div class="scroll-x"><table class="t"><thead><tr><th scope="col" style="width:40%">Mahsulot</th><th scope="col" class="r" style="width:13%">Soni</th><th scope="col" class="r" style="width:17%">QQSsiz</th><th scope="col" class="r" style="width:14%">QQS</th><th scope="col" class="r" style="width:16%">Jami</th></tr></thead>
    <tbody>${items}</tbody><tfoot><tr><td>Jami</td><td><br></td><td class="r">${money(r.net)}</td><td class="r">${money(r.vat)}</td><td class="r">${money(r.total)}</td></tr></tfoot></table></div>
    ${warns}${soliqBox}
    <div class="d-f"><a class="btn" href="/export/1c?ids=${id}" style="display:inline-flex;align-items:center;text-decoration:none">1C fayl${r.exported_1c ? " ✓" : ""}</a>
    <button class="btn" id="dNote">${r.note ? "Izoh: " + esc(r.note.slice(0, 24)) : "Izoh qo'shish"}</button><button class="btn danger" id="dDel">O'chirish</button></div>`;
  $$(".unit", box).forEach((b) => (b.onclick = async () => {
    const u = prompt("O'lchov birligi (masalan: литр, шт, кг). Bo'sh qoldirsangiz soliqdagi kabi bo'ladi:", b.dataset.u);
    if (u === null) return;
    await api(`/api/receipts/${id}/unit`, { method: "POST", body: { item: +b.dataset.i, unit: u } });
    openDetail(id);
  }));
  $("#dNote").onclick = async () => { const n = prompt("Izoh:", r.note || ""); if (n === null) return; await api(`/api/receipts/${id}/note`, { method: "POST", body: { note: n } }); openDetail(id); };
  $("#dDel").onclick = () => delReceipt(id);
  if ($("#dRrnSave")) {
    $("#dRrnSave").onclick = async () => {
      try { await api(`/api/receipts/${id}/rrn`, { method: "POST", body: { rrn: $("#dRrn").value } }); toast("RRN saqlandi", "ok"); load(); } catch (e) { toast(e.message, "bad"); }
    };
    $("#dFill").onclick = (e) => kabinetFill(id, e.target);
    $("#dVerify").onclick = async (e) => {
      busy(e.target, true);
      try { const x = await api(`/api/kabinet/verify/${id}`, { method: "POST" }); toast(x.message, x.ok ? "ok" : "warn"); load(); } catch (er) { toast(er.message, "bad"); } finally { busy(e.target, false); }
    };
  }
}

async function delReceipt(id) {
  if (!confirm("Chekni o'chirasizmi? Bu amalni qaytarib bo'lmaydi.")) return;
  await api(`/api/receipts/${id}`, { method: "DELETE" });
  S.sel = null; S.checked.delete(id);
  load(false);
}

function busy(btn, on) { if (!btn) return; btn.disabled = on; if (on) { btn.dataset.t = btn.textContent; btn.textContent = "Kuting…"; } else if (btn.dataset.t) btn.textContent = btn.dataset.t; }

/* ---------- my.soliq.uz ---------- */
async function kabinetFill(id, btn) {
  busy(btn, true);
  try {
    const x = await api(`/api/kabinet/fill/${id}`, { method: "POST" });
    if (x.already) { toast(x.message, "ok"); load(); return; }
    const mm = x.fill.mismatches;
    toast(mm.length ? "Diqqat: " + mm.join("; ") : x.message, mm.length || !x.fill.rrn_filled ? "warn" : "ok");
  } catch (e) { toast(e.message, "bad"); } finally { busy(btn, false); }
}

function confirmBatch() {
  const rows = S.rows.filter((r) => S.checked.has(r.id));
  const why = (r) => (r.status !== "ok" ? "Soliqdan hali olinmagan" : r.soliq_sent ? "Avval yuborilgan" : !(r.vat > 0) ? "QQSsiz chek — yuborilmaydi" : "");
  const m = document.createElement("div");
  m.className = "modal";
  m.innerHTML = `<div class="dialog wide"><div class="dlg-h"><h2>my.soliq.uz ga yuborish</h2><button class="icon" aria-label="Yopish" data-x>✕</button></div>
    <p class="muted small" style="margin-top:0">Dastur har bir chekni formaga kiritadi, summa va QQS ni saytdagi bilan solishtiradi, mos kelsa «Юбориш» ni bosadi va ro'yxatdan tekshiradi. RRN yo'q cheklar uchun bank chekidagi 12 xonali RRN ni shu yerda yozing.</p>
    <div class="scroll-x"><table class="t"><thead><tr><th scope="col" style="width:38%">Sotuvchi</th><th scope="col" class="r" style="width:16%">Jami</th><th scope="col" class="r" style="width:14%">QQS</th><th scope="col" style="width:32%">RRN</th></tr></thead>
    <tbody>${rows.map((r) => `<tr data-id="${r.id}"><td>${esc(r.seller || "—")}<div class="sub">${fmtDt(r.dt)} ${fmtTime(r.dt)}</div></td><td class="r">${money(r.total, 0)}</td><td class="r">${money(r.vat)}</td>
      <td>${why(r) ? `<span class="chip exp">${why(r)}</span>` : r.rrn ? `<span class="small">${esc(r.rrn)}</span>` : `<label class="sr" for="rr${r.id}">RRN</label><input class="rrn-in" id="rr${r.id}" data-id="${r.id}" inputmode="numeric" maxlength="12" placeholder="RRN (12 raqam)">`}</td></tr>`).join("")}</tbody></table></div>
    <div class="form-err" id="bErr"></div>
    <div class="dlg-f"><button class="btn" data-x>Bekor qilish</button><button class="btn primary" id="bGo"></button></div></div>`;
  document.body.appendChild(m);
  const readyIds = () => rows.filter((r) => !why(r) && (r.rrn || /^\d{12}$/.test(($(`#rr${r.id}`, m) || {}).value || ""))).map((r) => r.id);
  const refresh = () => { const n = readyIds().length; $("#bGo", m).textContent = `${n} ta chekni yuborish`; $("#bGo", m).disabled = !n; $("#bErr", m).textContent = ""; };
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
  const t = toastSticky("my.soliq.uz ga yuborilmoqda…");
  for (;;) {
    await new Promise((r) => setTimeout(r, 1500));
    const { job } = await api("/api/kabinet/state");
    t.textContent = `my.soliq.uz: ${job.done}/${job.total}`;
    if (!job.running) {
      t.remove();
      const ok = job.results.filter((r) => r.ok).length;
      toast(`Tugadi: ${ok} ta yuborildi, ${job.results.length - ok} ta yo'q`, ok === job.results.length ? "ok" : "warn");
      job.results.filter((r) => !r.ok).forEach((r) => toast(`${r.seller || "Chek"}: ${r.message}`, "bad"));
      S.checked.clear();
      load();
      return;
    }
  }
}
function toastSticky(text) { const d = document.createElement("div"); d.className = "toast"; d.textContent = text; $("#toasts").appendChild(d); return d; }

/* ---------- kiritish: skaner, havola ---------- */
const scan = $("#scan");
let scanTimer = null;
async function submitScan(text) {
  text = text.trim();
  if (!text) return;
  scan.value = "";
  setState("Soliqdan olinmoqda…", true);
  try {
    const x = await api("/api/scan", { method: "POST", body: { text } });
    handleResult(x);
  } catch (e) {
    toast(e.message, e.status === 409 ? "warn" : "bad");
    if (e.status === 409 && e.data && e.data.id) openDetail(e.data.id);
  } finally { setState("Tayyor", false); scan.focus(); }
}
function setState(t, b) { $("#scanState").textContent = t; $("#scanState").classList.toggle("busy", b); }
function handleResult(x) {
  if (x.ok && x.row) {
    toast(`✓ ${x.row.seller} · ${money(x.row.total, 0)} · QQS ${money(x.row.vat)}`, "ok");
    S.sel = x.row.id;
    load();
  } else if (x.pending) { toast(x.message, "warn"); load(); }
  else if (x.slip) { toast(x.message, x.ok ? "ok" : "warn"); load(); }
  else toast(x.message || "Xato", "bad");
}
scan.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); clearTimeout(scanTimer); submitScan(scan.value); } });
scan.addEventListener("input", () => {
  // Skaner Enter yubormasa: to'liq havola kelganda o'zi yuboriladi
  clearTimeout(scanTimer);
  scanTimer = setTimeout(() => { if (/[?&](s|ы)=\d{6,}/i.test(scan.value) || /^https?:\/\/\S+&s=\d+$/i.test(scan.value)) submitScan(scan.value); }, 400);
});
document.addEventListener("keydown", (e) => {
  // Skaner har doim maydonga yozsin: boshqa joyda bosilgan harflar ham shu yerga
  const tag = document.activeElement.tagName;
  if ($("#view-cheklar").hidden || ["INPUT", "TEXTAREA", "SELECT"].includes(tag) || e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1) return;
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
  setState(`${files.length} ta rasm o'qilmoqda…`, true);
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f, f.name || "rasm.png"));
  try {
    const { results } = await api("/api/image", { method: "POST", body: fd });
    results.forEach(handleResult);
    const failed = results.find((r) => !r.ok && r.guess && r.guess.terminal);
    if (failed) openManual(failed.guess);
    load();
  } catch (e) { toast(e.message, "bad"); } finally { setState("Tayyor", false); }
}

/* ---------- kamera ---------- */
let camStream = null, camLast = "", camLastAt = 0;
$("#btnCam").onclick = async () => {
  if (!navigator.mediaDevices?.getUserMedia || !window.isSecureContext) {
    // Telefonda http orqali jonli kamera ishlamaydi — telefonning o'z kamerasi bilan suratga olish
    const fi = document.createElement("input");
    fi.type = "file"; fi.accept = "image/*"; fi.capture = "environment"; fi.multiple = true;
    fi.onchange = () => uploadImages([...fi.files]);
    fi.click();
    return;
  }
  $("#camModal").hidden = false;
  try {
    camStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1280 } } });
    const v = $("#video");
    v.srcObject = camStream;
    await v.play();
    camLoop();
  } catch (e) { $("#camMsg").textContent = "Kamera ochilmadi: " + e.message; }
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
      $("#camMsg").textContent = "O'qildi, soliqdan olinmoqda…";
      submitScan(code.data).then(() => ($("#camMsg").textContent = "Keyingi chekni ko'rsating."));
    }
  }
  setTimeout(camLoop, 250);
}
function camStop() { if (camStream) camStream.getTracks().forEach((t) => t.stop()); camStream = null; $("#camModal").hidden = true; }
$("#camClose").onclick = camStop;

/* ---------- qo'lda ---------- */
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
  if (!/^[A-Za-z]{2}\d{6,}$/.test(body.terminal.trim())) { $("#manErr").textContent = "Fiskal modul raqami LG000000000001 ko'rinishida bo'lsin"; return; }
  if (!/^\d{2}[.\-/]\d{2}[.\-/]\d{4}$/.test(body.date.trim())) { $("#manErr").textContent = "Sana 12.12.2026 ko'rinishida bo'lsin"; return; }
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
  $("#repSellers").innerHTML = d.sellers.map((x) => `<tr><td class="b">${esc(x.seller)}</td><td>${esc(x.stir)}</td><td class="r">${x.count}</td><td class="r">${money(x.net)}</td><td class="r">${money(x.vat)}</td><td class="r b">${money(x.total)}</td></tr>`).join("")
    + (d.sellers.length ? `<tr><td class="b">Jami</td><td><br></td><td class="r b">${tot(d.sellers, "count")}</td><td class="r b">${money(tot(d.sellers, "net"))}</td><td class="r b">${money(tot(d.sellers, "vat"))}</td><td class="r b">${money(tot(d.sellers, "total"))}</td></tr>` : `<tr><td>Bu oyda chek yo'q</td><td><br></td><td><br></td><td><br></td><td><br></td><td><br></td></tr>`);
  $("#repGoods").innerHTML = d.goods.map((x) => `<tr><td class="small">${esc(x.mxik)}</td><td>${esc(x.name)}</td><td class="r">${qtyf(x.qty)} <span class="sub">${esc(x.unit)}</span></td><td class="r">${money(x.net)}</td><td class="r">${money(x.vat)}</td><td class="r b">${money(x.total)}</td></tr>`).join("");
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
  f.tg_token.placeholder = st.tg_token_set ? "Token saqlangan (o'zgartirish uchun yangisini yozing)" : "123456:ABC-…";
  $("#botStatus").textContent = st.tg_token_set ? `${st.bot_name || "Bot"} — ${st.bot_status}` : "Token kiritilmagan";
  $("#lanUrls").innerHTML = st.lan_urls.length ? st.lan_urls.map((u) => `<code>${esc(u)}</code>`).join(" ") : "Tarmoq manzili topilmadi";
  $("#tgUsers").innerHTML = (st.tg_allowed || []).map((u) => `<li>${esc(u)} <button type="button" class="linkbtn" data-rm="${esc(u)}">olib tashlash</button></li>`).join("") || `<li class="muted">Hali hech kim yo'q. Token kiritgach, botga birinchi yozgan odam ega bo'ladi.</li>`;
  $("#tgReq").innerHTML = (st.tg_requests || []).filter((r) => !(st.tg_allowed || []).includes(r.id)).map((r) => `<li>${esc(r.name)} ${r.username ? "@" + esc(r.username) : ""} (${esc(r.id)}) <button type="button" class="linkbtn" data-ok="${esc(r.id)}">ruxsat berish</button></li>`).join("") || `<li class="muted">So'rov yo'q</li>`;
  $("#companyName").textContent = st.company.name || "QR cheklar";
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
  if (body.lan_enabled && body.lan_pin.length < 4) { toast("Telefondan ulanish uchun kamida 4 xonali PIN kiriting", "bad"); return; }
  if (f.tg_token.value.trim()) body.tg_token = f.tg_token.value.trim();
  await api("/api/settings", { method: "PUT", body });
  toast("Saqlandi", "ok");
  setTimeout(loadSettings, 1500);
};

/* ---------- boshlash ---------- */
(async () => {
  S.month = new Date().toISOString().slice(0, 7);
  await load(false).catch((e) => toast(e.message, "bad"));
  api("/api/settings").then((st) => ($("#companyName").textContent = st.company.name || "QR cheklar")).catch(() => {});
  show((location.hash || "#cheklar").slice(1));
  setInterval(() => { if (!$("#view-cheklar").hidden && !document.hidden) load(); }, 15000); // botdan kelgan cheklar
})();
