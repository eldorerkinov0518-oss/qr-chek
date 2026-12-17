"use strict";
/* Hisob-fakturalar: Didox .xls/PDF yuklash, kirim belgisi, 1C fayli, qogʻozdagi faktura QR ni tekshirish. */

Object.assign(I18N.uz, {
  navFaktura: "Hisob-fakturalar", fTitle: "Hisob-fakturalar", fUpload: "Fayl yuklash (.xls / PDF)",
  fScanPh: "Qogʻozdagi faktura QR kodini skanerlang — kirim qilingan-qilinmaganini koʻrsataman",
  fkCount: "Fakturalar", fkExcise: "Aksiz soligʻi", fListTitle: "Kiritilgan fakturalar", fThNo: "№ / sana",
  fEmptyH: "Birinchi fakturani yuklang",
  fEmptyP: "Didox’dan yuklab olingan «Счет-фактура … .xls» faylini shu sahifaga tashlang yoki «Fayl yuklash» tugmasini bosing. PDF ham yuklansa, faktura QR kodi bilan bogʻlanadi.",
  fPickH: "Fakturani tanlang", fPickP: "Mahsulotlar, seriyalar, aksiz va QQS shu yerda koʻrinadi.",
  fSubtitle: "{m} · {n} ta faktura", fNotKirimN: "{n} tasi kirim qilinmagan",
  fKindoddiy: "Oddiy", fKindfarm: "Farm", fKindaksiz: "Aksizli",
  fStKirim: "Kirim qilingan", fStNew: "Kirim qilinmagan",
  fNo: "№ {n} · {d}", fContract: "Shartnoma № {n} · {d}", fSeller: "Sotuvchi", fBuyer: "Xaridor",
  fThProduct: "Mahsulot", fThSeries: "Seriya", fThExcise: "Aksiz", fThCost: "Yetkazish qiymati",
  fBase: "Bazaviy narx {p} · ustama {m}%", fRx: "Retsept",
  fMarkKirim: "Kirim qilindi deb belgilash", fUnmarkKirim: "Kirim belgisini olib tashlash",
  fKirimDone: "Kirim qilindi: {d} · {w}", f1c: "1C fayli (Didox)", fIdsNo: "QR kodi bilan bogʻlanmagan — fakturaning PDF faylini ham yuklang",
  fIdsYes: "Rouming ID: {r}", fDelConfirm: "Faktura oʻchirilsinmi?",
  fDropHint: "Fayllarni shu yerga tashlang", fUploading: "{n} ta fayl oʻqilmoqda…",
  fCheckH: "Faktura QR tekshiruvi", fCandidates: "Shu sotuvchining PDF siz fakturalari:", fOpen: "Ochish",
  fWarnH: "Tekshiring", selectedF: "{n} ta tanlandi", thPrice: "Narx",
});
Object.assign(I18N.ru, {
  navFaktura: "Счета-фактуры", fTitle: "Счета-фактуры", fUpload: "Загрузить файл (.xls / PDF)",
  fScanPh: "Отсканируйте QR бумажной счёт-фактуры — покажу, оприходована ли она",
  fkCount: "Счета-фактуры", fkExcise: "Акцизный налог", fListTitle: "Загруженные счета-фактуры", fThNo: "№ / дата",
  fEmptyH: "Загрузите первую счёт-фактуру",
  fEmptyP: "Перетащите сюда файл «Счет-фактура … .xls», скачанный из Didox, или нажмите «Загрузить файл». Если загрузить и PDF, счёт-фактура свяжется с её QR-кодом.",
  fPickH: "Выберите счёт-фактуру", fPickP: "Здесь будут товары, серии, акциз и НДС.",
  fSubtitle: "{m} · {n} счетов-фактур", fNotKirimN: "{n} не оприходовано",
  fKindoddiy: "Обычная", fKindfarm: "Фарм", fKindaksiz: "С акцизом",
  fStKirim: "Оприходована", fStNew: "Не оприходована",
  fNo: "№ {n} от {d}", fContract: "Договор № {n} от {d}", fSeller: "Поставщик", fBuyer: "Покупатель",
  fThProduct: "Товар", fThSeries: "Серия", fThExcise: "Акциз", fThCost: "Стоимость поставки",
  fBase: "Базовая цена {p} · наценка {m}%", fRx: "Отпуск",
  fMarkKirim: "Отметить как оприходованную", fUnmarkKirim: "Снять отметку прихода",
  fKirimDone: "Оприходована: {d} · {w}", f1c: "Файл для 1С (Didox)", fIdsNo: "Не связана с QR-кодом — загрузите и PDF этой счёт-фактуры",
  fIdsYes: "ID Rouming: {r}", fDelConfirm: "Удалить счёт-фактуру?",
  fDropHint: "Перетащите файлы сюда", fUploading: "Читаю файлов: {n}…",
  fCheckH: "Проверка QR счёт-фактуры", fCandidates: "Счета-фактуры этого поставщика без PDF:", fOpen: "Открыть",
  fWarnH: "Проверьте", selectedF: "Выбрано: {n}", thPrice: "Цена",
});
SERVER_RU.push(
  [/^№ (\S+) qo'shildi$/, "№ $1 добавлена"],
  [/^№ (\S+) avval kiritilgan$/, "№ $1 уже загружена"],
  [/^PDF № (\S+) fakturaga bog'landi$/, "PDF № $1 связан со счёт-фактурой"],
  [/^PDF № (\S+) saqlandi.*$/, "PDF № $1 сохранён — свяжется, когда будет загружен .xls"],
  [/^(.*): Bu Didox hisob-fakturasi fayli emas.*$/, "$1: это не файл счёт-фактуры Didox"],
  [/^(.*): faylni o'qib bo'lmadi$/, "$1: не удалось прочитать файл"],
  [/^(.*): fayl juda katta$/, "$1: файл слишком большой"],
  [/^(.*): PDF da Didox\/Rouming ID topilmadi$/, "$1: в PDF не найден ID Didox/Rouming"],
  [/^№ (\S+) — kirim qilingan$/, "№ $1 — оприходована"],
  [/^№ (\S+) — bazada bor, lekin kirim qilinmagan$/, "№ $1 — есть в базе, но не оприходована"],
  [/^Faktura bazada bor \(boshqa xodim kiritgan\)$/, "Счёт-фактура есть в базе (загрузил другой сотрудник)"],
  [/^Bu faktura bazada yo'q — kirim qilinmagan\. Shu sotuvchidan ID siz (\d+) ta.*$/, "Этой счёт-фактуры нет в базе — не оприходована. От этого поставщика есть $1 без ID (PDF не загружен) — возможно, одна из них"],
  [/^Bu faktura bazada yo'q — kirim qilinmagan$/, "Этой счёт-фактуры нет в базе — не оприходована"],
  [/^Bu hisob-faktura QR kodi emas$/, "Это не QR-код счёт-фактуры"],
  [/^Faktura topilmadi$/, "Счёт-фактура не найдена"],
  [/^Kirim qilingan fakturani faqat administrator o'chiradi$/, "Оприходованную счёт-фактуру удаляет только администратор"],
  [/^Xaridor STIR (\d+) — bizning korxona emas \((\d+)\)$/, "ИНН покупателя $1 — не наша организация ($2)"],
);

const F = { month: "", rows: [], sel: null, checked: new Set() };

async function loadFakturas(keepSel = true) {
  const d = await api("/api/fakturas" + (F.month ? `?month=${F.month}` : ""));
  F.rows = d.fakturas;
  const sel = $("#fMonth"), cur = sel.value;
  sel.innerHTML = `<option value="">${t("allMonths")}</option>` + d.months.map((m) => `<option value="${m}">${monthName(m)}</option>`).join("");
  sel.value = F.month || cur || "";
  const s = d.summary, notK = s.count - s.kirim;
  $("#fkCount").textContent = s.count;
  $("#fkCountSub").textContent = notK ? t("fNotKirimN", { n: notK }) : " ";
  $("#fkCountSub").className = "k-s" + (notK ? " bad" : "");
  $("#fkTotal").textContent = money(s.total, 0);
  $("#fkExcise").textContent = money(s.excise, 0);
  $("#fkVat").textContent = money(s.vat, 0);
  $("#fSubtitle").textContent = t("fSubtitle", { m: monthName(F.month), n: s.count });
  renderFRows();
  if (keepSel && F.sel && F.rows.some((r) => r.id === F.sel)) openFDetail(F.sel);
  else fEmptyDetail();
}
function fEmptyDetail() { $("#fDetail").innerHTML = `<div class="empty"><div class="empty-h">${t("fPickH")}</div><div class="muted">${t("fPickP")}</div></div>`; }

const kindChip = (r) => (r.kind === "oddiy" ? "" : `<span class="chip ${r.kind === "aksiz" ? "warn" : "role"}">${t("fKind" + r.kind)}</span> `);
const fChip = (r) => (r.kirim ? `<span class="chip ok" title="${esc(fmtDate(r.kirim))}">✓ ${t("fStKirim")}</span>` : r.warnings.length ? `<span class="chip bad">${t("fWarnH")}</span>` : `<span class="chip ready">${t("fStNew")}</span>`);

function renderFRows() {
  $("#fEmpty").hidden = F.rows.length > 0;
  $("#fRows").innerHTML = F.rows.map((r) => `
    <tr data-id="${r.id}" class="${r.id === F.sel ? "sel" : ""}">
      <td><label class="sr" for="fc${r.id}">${t("pick")}</label><input type="checkbox" id="fc${r.id}" class="pick" data-id="${r.id}" ${F.checked.has(r.id) ? "checked" : ""}>
        <span class="b">№ ${esc(r.number)}</span><div class="muted">${fmtDate(r.fdate)}</div><div style="margin-top:4px">${fChip(r)}</div></td>
      <td><div class="b">${esc(r.seller)}</div><div class="sub">${kindChip(r)}${t("products", { n: r.items })} · ${t("thStir")} ${esc(r.seller_inn)}</div>${isServer() && r.created_by_name ? `<div class="sub">${esc(t("byWhom", { n: r.created_by_name }))}</div>` : ""}</td>
      <td class="r b num">${money(r.total, 0)}</td>
    </tr>`).join("");
  updateFBatch();
}

$("#fRows").addEventListener("click", (e) => {
  if (e.target.classList.contains("pick")) {
    const id = +e.target.dataset.id;
    e.target.checked ? F.checked.add(id) : F.checked.delete(id);
    updateFBatch();
    return;
  }
  if (e.target.tagName === "LABEL") return;
  const tr = e.target.closest("tr");
  if (tr) openFDetail(+tr.dataset.id);
});

function updateFBatch() {
  let bar = $("#fBatch");
  if (!F.checked.size) { if (bar) bar.remove(); return; }
  if (!bar) { bar = document.createElement("div"); bar.id = "fBatch"; bar.className = "batch"; $("#fList").prepend(bar); }
  bar.innerHTML = `<span>${t("selectedF", { n: `<b>${F.checked.size}</b>` })}</span>
    <button class="btn sm" data-a="1c">${t("f1c")}</button>
    <button class="btn sm primary" data-a="kirim">${t("fMarkKirim")}</button>
    <button class="btn sm ghost icon-x" data-a="clear" title="${esc(t("bCancel"))}" aria-label="${esc(t("bCancel"))}">✕</button>`;
  bar.onclick = async (e) => {
    const a = e.target.dataset.a;
    if (a === "1c") location.href = `/export/fakturas?ids=${[...F.checked].join(",")}`;
    if (a === "kirim") {
      busy(e.target, true);
      for (const id of F.checked) await api(`/api/fakturas/${id}/kirim`, { method: "POST", body: { done: true } }).catch((er) => toast(er.message, "bad"));
      F.checked.clear(); loadFakturas();
    }
    if (a === "clear") { F.checked.clear(); renderFRows(); }
  };
}

async function openFDetail(id) {
  F.sel = id;
  $$("#fRows tr").forEach((tr) => tr.classList.toggle("sel", +tr.dataset.id === id));
  const r = await api(`/api/fakturas/${id}`);
  const d = r.data, farm = r.kind === "farm", aks = r.kind === "aksiz";
  const items = d.items.map((it) => `<tr>
      <td><div class="b">${esc(it.name)}</div><div class="sub clamp" title="${esc(it.mxik_name)}">${t("thMxik")} ${esc(it.mxik)}${it.mxik_name ? " · " + esc(it.mxik_name) : ""}</div>
        ${farm ? `<div class="sub">${t("fThSeries")}: <b>${esc(it.series || "—")}</b>${it.dispensing ? " · " + esc(it.dispensing) : ""}</div><div class="sub">${t("fBase", { p: money(it.base_price), m: qtyf(it.markup) })}</div>` : ""}
        ${aks ? `<div class="sub">${t("fThExcise")}: ${esc(it.excise_rate)} → <b>${money(it.excise)}</b></div>` : ""}</td>
      <td class="r num">${qtyf(it.qty)} <span class="sub">${esc(it.unit)}</span><div class="sub">× ${money(it.price)}</div></td>
      <td class="r num">${money(it.cost)}</td>
      <td class="r num">${money(it.vat)}<div class="sub">${qtyf(it.vat_rate)}%</div></td>
      <td class="r b num">${money(it.total)}</td></tr>`).join("");
  const warns = r.warnings.length ? `<div class="note-box bad"><div class="t2">${t("fWarnH")}</div>${r.warnings.map((w) => esc(tm(w))).join("<br>")}</div>` : "";
  const kirimBox = r.kirim
    ? `<div class="note-box ok"><div class="t2">✓ ${t("fStKirim")}</div>${t("fKirimDone", { d: esc(fmtDate(r.kirim)), w: esc(r.kirim_by) })}<div class="row"><button class="btn sm" id="fdUnk">${t("fUnmarkKirim")}</button></div></div>`
    : `<div class="note-box info"><div class="t2">${t("fStNew")}</div><div class="row"><button class="btn sm primary" id="fdKirim">${t("fMarkKirim")}</button></div></div>`;
  const idsBox = r.roaming_id ? `<div class="sub">${t("fIdsYes", { r: esc(r.roaming_id) })}</div>` : `<div class="sub unit-warn">${t("fIdsNo")}</div>`;
  $("#fDetail").innerHTML = `
    <div class="d-h"><div><div class="sub">${kindChip(r)}${t("fNo", { n: esc(r.number), d: fmtDate(r.fdate) })}${d.contract_no ? " · " + t("fContract", { n: esc(d.contract_no), d: fmtDate(d.contract_date) }) : ""}</div>
      <h2>${esc(r.seller)}</h2><div class="sub addr">${t("thStir")} ${esc(r.seller_inn)}${d.seller_vat_code ? " · QQS " + esc(d.seller_vat_code) : ""}</div>${idsBox}</div>
      <div class="r"><div class="sub">${t("fBuyer")}</div><div class="b">${esc(d.buyer)}</div><div class="sub">${t("thStir")} ${esc(r.buyer_inn)}</div></div></div>
    <div class="scroll-x"><table class="t"><thead><tr><th scope="col" style="width:36%">${t("fThProduct")}</th><th scope="col" class="r" style="width:18%">${t("thQty")}</th><th scope="col" class="r" style="width:17%">${t("fThCost")}</th><th scope="col" class="r" style="width:13%">${t("thVat")}</th><th scope="col" class="r" style="width:16%">${t("total")}</th></tr></thead>
    <tbody>${items}</tbody><tfoot><tr><td>${t("total")}${aks ? `<div class="sub">${t("fThExcise")}: ${money(r.excise)}</div>` : ""}</td><td><br></td><td class="r num">${money(r.cost)}</td><td class="r num">${money(r.vat)}</td><td class="r num">${money(r.total)}</td></tr></tfoot></table></div>
    ${warns}${kirimBox}
    <div class="d-f"><a class="btn" href="/export/faktura/${id}">${t("f1c")}</a>
    <button class="btn" id="fdNote">${r.note ? t("note") + ": " + esc(r.note.slice(0, 24)) : t("addNote")}</button><button class="btn danger" id="fdDel">${t("del")}</button></div>`;
  const mark = async (done) => { await api(`/api/fakturas/${id}/kirim`, { method: "POST", body: { done } }); loadFakturas(); };
  if ($("#fdKirim")) $("#fdKirim").onclick = () => mark(true);
  if ($("#fdUnk")) $("#fdUnk").onclick = () => mark(false);
  $("#fdNote").onclick = async () => { const n = prompt(t("notePrompt"), r.note || ""); if (n === null) return; await api(`/api/fakturas/${id}/note`, { method: "POST", body: { note: n } }); openFDetail(id); };
  $("#fdDel").onclick = async () => {
    if (!confirm(t("fDelConfirm"))) return;
    try { await api(`/api/fakturas/${id}`, { method: "DELETE" }); F.sel = null; F.checked.delete(id); loadFakturas(false); } catch (e) { toast(e.message, "bad"); }
  };
}

/* ---------- fayl yuklash ---------- */
async function uploadFakturas(files) {
  files = files.filter((f) => /\.(xls|pdf)$/i.test(f.name));
  if (!files.length) return;
  $("#fScanState").textContent = t("fUploading", { n: files.length });
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f, f.name));
  try {
    const { results } = await api("/api/fakturas", { method: "POST", body: fd });
    results.forEach((x) => toast((x.ok ? "✓ " : "") + tm(x.message), x.ok ? "ok" : x.duplicate ? "warn" : "bad"));
    const last = [...results].reverse().find((x) => x.row);
    if (last) F.sel = last.row.id;
    loadFakturas();
  } catch (e) { toast(e.message, "bad"); } finally { $("#fScanState").textContent = t("scanReady"); }
}
$("#fBtnUp").onclick = () => $("#fFile").click();
$("#fFile").onchange = (e) => { uploadFakturas([...e.target.files]); e.target.value = ""; };
$("#fMonth").onchange = (e) => { F.month = e.target.value; loadFakturas(false); };
const fdz = $("#view-fakturalar");
["dragenter", "dragover"].forEach((ev) => fdz.addEventListener(ev, (e) => { e.preventDefault(); $("#fDrop").classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) => fdz.addEventListener(ev, (e) => { e.preventDefault(); $("#fDrop").classList.remove("drag"); }));
fdz.addEventListener("drop", (e) => uploadFakturas([...e.dataTransfer.files]));

/* ---------- qogʻozdagi faktura QR ---------- */
function showFakturaCheck(r) {
  const cls = r.kirim ? "ok" : r.found ? "" : "bad";
  const cands = (r.candidates || []).map((c) => `<li><button class="linkbtn" data-open="${c.id}">№ ${esc(c.number)} · ${fmtDate(c.fdate)} · ${money(c.total, 0)}</button> ${fChip(c)}</li>`).join("");
  const open = r.row ? `<div class="row"><button class="btn sm" data-open="${r.row.id}">${t("fOpen")}</button></div>` : "";
  $("#fCheck").innerHTML = `<div class="note-box ${cls} big-check"><div class="t2">${r.kirim ? "✓ " : r.found ? "⚠ " : "✕ "}${t("fCheckH")}</div>${esc(tm(r.message))}
    ${cands ? `<div class="small" style="margin-top:6px">${t("fCandidates")}</div><ul class="plain">${cands}</ul>` : ""}${open}</div>`;
  $$("[data-open]", $("#fCheck")).forEach((b) => (b.onclick = () => { F.month = ""; F.sel = +b.dataset.open; loadFakturas(); }));
  toast(tm(r.message), r.kirim ? "ok" : r.found ? "warn" : "bad");
}
const _handleResult = handleResult;
// eslint-disable-next-line no-global-assign
handleResult = function (x) {
  if (x && x.faktura_check) {
    if ($("#view-fakturalar").hidden) show("fakturalar");
    showFakturaCheck(x.faktura_check);
    return;
  }
  _handleResult(x);
};
async function fCheckSubmit(text) {
  text = text.trim();
  if (!text) return;
  $("#fScan").value = "";
  try { showFakturaCheck(await api("/api/fakturas/check", { method: "POST", body: { text } })); }
  catch (e) { toast(e.message, "bad"); } finally { $("#fScan").focus(); }
}
let fScanTimer = null;
$("#fScan").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); clearTimeout(fScanTimer); fCheckSubmit($("#fScan").value); } });
$("#fScan").addEventListener("input", () => {
  clearTimeout(fScanTimer);
  fScanTimer = setTimeout(() => { if (/(tinOrPinfl|ешт[Щщ]кЗштад)=\d{9,14}/i.test($("#fScan").value)) fCheckSubmit($("#fScan").value); }, 400);
});
document.addEventListener("keydown", (e) => {
  const tag = document.activeElement.tagName;
  if ($("#view-fakturalar").hidden || ["INPUT", "TEXTAREA", "SELECT"].includes(tag) || e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1 || $(".modal:not([hidden])")) return;
  $("#fScan").focus();
});
$("#fBtnCam").onclick = () => $("#btnCam").click();
