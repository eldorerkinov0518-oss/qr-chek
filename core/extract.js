// Soliq chek sahifasidan (ofd.soliq.uz/check) ma'lumotni o'qiydi.
// Sahifa to'liq yuklangandan keyin brauzer ichida ishga tushiriladi.
// Natija: { ok, header: [...qatorlar], items: [...], totals: {...} } yoki { ok:false, reason }
(() => {
  const main = document.querySelector('main section') || document.querySelector('main');
  if (!main) return { ok: false, reason: 'no-main' };
  const table = main.querySelector('table');
  if (!table) {
    const txt = (main.innerText || '').trim();
    return { ok: false, reason: /48 soat/.test(txt) ? 'not-ready' : (/Yuklanmoqda/.test(txt) ? 'loading' : 'no-table'), text: txt.slice(0, 500) };
  }
  const clean = (s) => (s || '').replace(/ /g, ' ').replace(/\s+/g, ' ').trim();
  // Sarlavha qatorlari: jadvaldan oldingi <p> lar
  const header = [];
  for (const p of table.parentElement.querySelectorAll(':scope > p')) header.push(clean(p.textContent));
  const items = [];
  const totals = {};
  let cur = null;
  for (const tr of table.querySelectorAll('tbody > tr')) {
    const tds = Array.from(tr.querySelectorAll('td'));
    const spans = tds.map((td) => parseInt(td.getAttribute('colspan') || '1', 10));
    const vals = tds.map((td) => clean(td.textContent));
    if (tds.length === 3 && spans.every((s) => s === 1)) {
      cur = { name: vals[0], qty: vals[1], amount: vals[2], attrs: {} };
      items.push(cur);
    } else if (tds.length === 2 && spans[0] === 1 && spans[1] === 2 && cur && !totals.__started) {
      cur.attrs[vals[0]] = vals[1];
      if (/Komitent/i.test(vals[0])) cur = null;
    } else if (tds.length === 2) {
      totals.__started = true;
      totals[vals[0]] = vals[1];
    }
  }
  delete totals.__started;
  return { ok: true, header, items, totals, url: location.href };
})()
