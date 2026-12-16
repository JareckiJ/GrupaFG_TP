/* Tabele porównawcze – interfejs (vanilla JS) */
'use strict';
{
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (v, d = 2) => (v === null || v === undefined || v === '' || isNaN(v)) ? '' : Number(v).toLocaleString('pl-PL', {minimumFractionDigits: d, maximumFractionDigits: d});
const num = v => { if (v === null || v === undefined) return null; const s = String(v).replace(/\s/g, '').replace(',', '.'); if (s === '') return null; const n = Number(s); return isNaN(n) ? null : n; };
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; };

let SETTINGS = {};
let PEOPLE = [];
const stages = () => SETTINGS.approval_stages || ['Sporządził', 'Akceptuje', 'Opiniuje / akceptuje', 'Zatwierdza'];
async function loadPeople() {
  try { PEOPLE = await api('/api/people'); } catch (e) { PEOPLE = []; }
  const dl = document.getElementById('peoplelist');
  if (dl) dl.innerHTML = PEOPLE.filter(p => p.active).map(p => `<option value="${esc(p.name)}">${esc(p.position || '')}</option>`).join('');
}
const personByName = n => PEOPLE.find(p => p.name.trim().toLowerCase() === String(n || '').trim().toLowerCase());

async function api(path, opt = {}) {
  const o = {headers: {}, ...opt};
  if (o.body && !(o.body instanceof FormData)) { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(o.body); }
  const r = await fetch(path, o);
  let data = null;
  try { data = await r.json(); } catch (e) { /* brak treści */ }
  if (!r.ok) throw new Error((data && data.error) || `Błąd ${r.status}`);
  return data;
}

function toast(msg, isErr) {
  const t = $('#toast'); t.textContent = msg; t.className = 'toast' + (isErr ? ' err' : ''); t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => t.hidden = true, isErr ? 6000 : 2500);
}
function setSave(s) { $('#savestate').textContent = s; }

function modal(html) { $('#modal-body').innerHTML = html; $('#modal').hidden = false; const f = $('#modal-body input, #modal-body select, #modal-body textarea'); if (f) f.focus(); }
function closeModal() { $('#modal').hidden = true; $('#modal-body').innerHTML = ''; }
$('#modal').addEventListener('mousedown', e => { if (e.target.id === 'modal') closeModal(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#modal').hidden) closeModal(); });

const opts = (list, val) => list.map(x => { const [v, l] = Array.isArray(x) ? x : [x, x]; return `<option value="${esc(v)}"${String(v) === String(val ?? '') ? ' selected' : ''}>${esc(l)}</option>`; }).join('');
const field = (label, name, val, type = 'text', extra = '') => `<label class="f">${esc(label)}<input name="${name}" type="${type}" value="${esc(val)}" ${extra}></label>`;
const area = (label, name, val, extra = '') => `<label class="f">${esc(label)}<textarea name="${name}" ${extra}>${esc(val)}</textarea></label>`;
const formData = root => { const o = {}; $$('[name]', root).forEach(el => { o[el.name] = el.type === 'checkbox' ? (el.checked ? 1 : 0) : el.value; }); return o; };

/* ---------------- routing ---------------- */
async function route() {
  const h = location.hash.replace('#', '') || 'tabele';
  $$('.top nav a').forEach(a => a.classList.toggle('on', h.startsWith(a.dataset.nav) || (a.dataset.nav === 'tabele' && h.startsWith('tp-')) || (a.dataset.nav === 'kontrahenci' && h.startsWith('kontrahent-'))));
  setSave('');
  try {
    if (h.startsWith('tp-')) await viewTable(+h.slice(3));
    else if (h.startsWith('kontrahent-')) await viewContractor(+h.slice(11));
    else if (h === 'kontrahenci') await viewContractors();
    else if (h === 'ustawienia') await viewSettings();
    else if (h === 'osoby') await viewPeople();
    else await viewTables();
  } catch (e) { $('#view').innerHTML = `<div class="card">Błąd: ${esc(e.message)}</div>`; }
}
window.addEventListener('hashchange', () => { if (TP.dirty) saveTable(); route(); });

/* ---------------- lista tabel ---------------- */
async function viewTables() {
  const list = await api('/api/tables');
  $('#view').innerHTML = `
  <div class="row"><h1>Tabele porównawcze</h1><span class="spacer"></span>
    <input id="tq" placeholder="Szukaj…" style="max-width:260px">
    <button class="p" id="newtp">+ Nowa tabela</button></div>
  <p class="muted">Porównanie ofert na roboty, materiały i usługi. Eksport do PDF, Word i Excel, protokoły z negocjacji.</p>
  <div class="card scroll" style="padding:0"><table class="list stack" id="tl"><thead><tr><th>Nr</th><th>Tytuł</th><th>Rodzaj</th><th>Budowa / kontrakt</th><th>Data</th><th>Oferty</th><th>Wybrany</th><th class="num">Wartość rek.</th><th class="num">Budżet</th><th>Status</th></tr></thead>
  <tbody>${list.map(t => `<tr class="click" data-id="${t.id}" data-s="${esc((t.number+' '+t.title+' '+t.contract_name+' '+(t.selected||'')).toLowerCase())}"><td>${esc(t.number)}</td><td><b>${esc(t.title || '(bez tytułu)')}</b></td><td>${esc(t.kind)}</td><td>${esc(t.contract_name)}</td><td>${esc(t.table_date)}</td><td>${t.offers}</td><td>${esc(t.selected || '')}</td><td class="num">${fmt(t.recommended_value)}</td><td class="num">${fmt(t.budget)}</td><td>${statusTag(t.status)}</td></tr>`).join('') || '<tr><td colspan="10" class="muted">Brak tabel – utwórz nową lub zaimportuj z Excela.</td></tr>'}</tbody></table></div>
  <div class="card"><h2 style="margin-top:0">Import z Excela</h2>
    <div class="dz" id="dz">Upuść plik TP (.xls, .xlsx, .xlsm) lub <label class="btn">wybierz plik<input type="file" id="impf" accept=".xls,.xlsx,.xlsm" hidden multiple></label><br><span class="small">Rozpoznawane układy: eksport TP z SAP (arkusz „T.P.”) oraz formularz „TABELA PORÓWNAWCZA”. Oferenci trafiają do bazy kontrahentów.</span></div>
  </div>`;
  $('#tl').addEventListener('click', e => { const tr = e.target.closest('tr[data-id]'); if (tr) location.hash = 'tp-' + tr.dataset.id; });
  $('#tq').addEventListener('input', e => { const q = e.target.value.toLowerCase(); $$('#tl tbody tr[data-s]').forEach(tr => tr.hidden = !tr.dataset.s.includes(q)); });
  $('#newtp').onclick = newTableDialog;
  const doImport = async files => {
    let last = null;
    for (const f of files) {
      const fd = new FormData(); fd.append('file', f);
      try { const r = await api('/api/import', {method: 'POST', body: fd}); last = r.id; toast('Zaimportowano: ' + f.name); }
      catch (e) { toast(f.name + ': ' + e.message, true); }
    }
    if (last) location.hash = 'tp-' + last;
  };
  $('#impf').onchange = e => doImport([...e.target.files]);
  const dz = $('#dz');
  dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('on'); });
  dz.addEventListener('dragleave', () => dz.classList.remove('on'));
  dz.addEventListener('drop', e => { e.preventDefault(); dz.classList.remove('on'); doImport([...e.dataTransfer.files]); });
}

function statusTag(s) {
  const cls = s === 'Zatwierdzona' ? 'ok' : (s === 'Odrzucona' || s === 'Anulowana') ? 'bad' : (s === 'Do akceptacji' || s === 'W negocjacjach') ? 'acc' : '';
  return `<span class="tag ${cls}">${esc(s || '')}</span>`;
}

function newTableDialog() {
  modal(`<h2 style="margin-top:0">Nowa tabela porównawcza</h2>
  <form id="nf"><div class="grid">
    ${field('Tytuł / zakres', 'title', '', 'text', 'required')}
    <label class="f">Rodzaj<select name="kind">${opts(['Roboty', 'Materiały', 'Usługi', 'Sprzęt'], 'Roboty')}</select></label>
    ${field('Budowa / kontrakt', 'contract_name', SETTINGS.last_contract || '')}
    ${field('Nr zadania', 'task_number', SETTINGS.last_task || '')}
    ${field('Produkt / grupa', 'product', '')}
    ${field('Osoba odpowiedzialna / sporządzający', 'responsible', SETTINGS.last_responsible || '', 'text', 'list="peoplelist"')}
  </div><div class="row" style="margin-top:14px"><span class="spacer"></span><button type="button" id="nfc">Anuluj</button><button class="p">Utwórz</button></div></form>`);
  $('#nfc').onclick = closeModal;
  $('#nf').onsubmit = async e => {
    e.preventDefault();
    const d = formData(e.target);
    const t = await api('/api/tables', {method: 'POST', body: d});
    SETTINGS.last_contract = d.contract_name; SETTINGS.last_task = d.task_number; SETTINGS.last_responsible = d.responsible;
    api('/api/settings', {method: 'PUT', body: {last_contract: d.contract_name, last_task: d.task_number, last_responsible: d.responsible}});
    closeModal(); location.hash = 'tp-' + t.id;
  };
}

/* ---------------- edytor tabeli ---------------- */
const TP = {t: null, dirty: false, timer: null, saving: false, showInit: false};
const HEAD_FIELDS = ['number','title','kind','product','contract_name','contract_code','task_number','region','purchase_type','responsible','table_date','offers_deadline','currency','budget_manual','status','justification','inquiries_sent_to','comments'];
const OFFER_TEXT = [
  ['payment_form', 'Forma płatności'], ['payment_term', 'Termin płatności'], ['performance_bond', 'Zatrzymanie / zabezpieczenie'],
  ['execution_term', 'Termin realizacji'], ['warranty', 'Gwarancja'], ['validity', 'Ważność oferty'], ['financial_costs', 'Koszty finansowe'],
  ['offer_number', 'Nr / data oferty'], ['comments', 'Uwagi'],
];

async function viewTable(id) {
  TP.t = await api('/api/tables/' + id);
  TP.dirty = false;
  renderTable();
}

function payload() {
  const t = TP.t;
  const p = {};
  HEAD_FIELDS.forEach(k => p[k] = t[k]);
  p.budget_manual = num(t.budget_manual);
  p.selected_offer_id = t.selected_offer_id || null;
  p.approvers = t.approvers || [];
  p.items = t.items.map(it => ({id: it.id, description: it.description, unit: it.unit, qty: num(it.qty), budget_price: num(it.budget_price), award_offer_id: it.award_offer_id || null}));
  p.offers = t.offers.map(o => {
    const x = {id: o.id, contractor_id: o.contractor_id, contact_id: o.contact_id || null, currency: o.currency, exchange_rate: num(o.exchange_rate),
      initial_value_manual: num(o.initial_value_manual), extra_neg_discount: num(o.extra_neg_discount), other_discounts: num(o.other_discounts), prices: {}};
    OFFER_TEXT.forEach(([k]) => x[k] = o[k]);
    Object.entries(o.prices || {}).forEach(([iid, pr]) => x.prices[iid] = {price_initial: num(pr.price_initial), price_final: num(pr.price_final)});
    return x;
  });
  return p;
}

const CALC_O = ['value_initial','negotiation_discount','value_after_negotiation','value_final','rank','selected_value','item_values','discount_pct','has_prices','protocols'];
const CALC_T = ['budget_total','recommended_value','budget_diff','budget_pct','optimal_value','cheapest_offer_id','selected_offer'];
const CALC_I = ['best_offer_id','best_price','budget_value','awarded_offer_id'];

async function saveTable(structural) {
  clearTimeout(TP.timer);
  if (TP.saving) { TP.dirty = true; TP.timer = setTimeout(() => saveTable(structural), 400); return; }
  TP.saving = true; TP.dirty = false; setSave('Zapisywanie…');
  try {
    const r = await api('/api/tables/' + TP.t.id, {method: 'PUT', body: payload()});
    if (structural) { TP.t = r; renderTable(); }
    else {
      CALC_T.forEach(k => TP.t[k] = r[k]);
      r.items.forEach((it, i) => { if (TP.t.items[i]) { TP.t.items[i].id = it.id; CALC_I.forEach(k => TP.t.items[i][k] = it[k]); } });
      r.offers.forEach((o, i) => { if (TP.t.offers[i]) { TP.t.offers[i].id = o.id; CALC_O.forEach(k => TP.t.offers[i][k] = o[k]); } });
      updateCalc();
    }
    setSave('Zapisano ' + new Date().toLocaleTimeString('pl-PL', {hour: '2-digit', minute: '2-digit'}));
  } catch (e) { setSave('Błąd zapisu'); toast(e.message, true); TP.dirty = true; }
  finally { TP.saving = false; }
  if (TP.dirty) TP.timer = setTimeout(() => saveTable(), 600);
}
function touch() { TP.dirty = true; setSave('Niezapisane zmiany…'); clearTimeout(TP.timer); TP.timer = setTimeout(() => saveTable(), 900); }

function offerName(o) { return (o.contractor && o.contractor.name) || '(brak kontrahenta)'; }

function renderTable() {
  const t = TP.t;
  const cur = t.currency || 'PLN';
  const n = t.offers.length;
  const sel = t.selected_offer_id;
  const statuses = SETTINGS.statuses || ['Robocza','W negocjacjach','Do akceptacji','Zatwierdzona','Odrzucona'];
  const ph = (o, it) => (o.prices && o.prices[it.id]) || {};

  const offerHead = (o, oi) => {
    const c = o.contractor || {};
    const contacts = c.contacts || [];
    return `<th class="oh ${o.id === sel ? 'sel' : ''}" colspan="${TP.showInit ? 3 : 2}" data-oi="${oi}">
      <div class="nm">${o.id === sel ? '★ ' : ''}${esc(offerName(o))}</div>
      <div class="meta">${c.nip ? 'NIP ' + esc(c.nip) : ''} ${c.vat_status ? '· VAT: ' + esc(c.vat_status) : ''}</div>
      <select data-oc="${oi}" title="Osoba kontaktowa"><option value="">— osoba kontaktowa —</option>${opts(contacts.map(x => [x.id, [x.name, x.phone, x.email].filter(Boolean).join(' · ')]), o.contact_id || (o.contact && o.contact.id) || '')}</select>
      <div class="acts"><button class="s" data-act="sel" data-oi="${oi}">${o.id === sel ? 'Wybrana' : 'Wybierz'}</button><button class="s" data-act="neg" data-oi="${oi}">Negocjacje</button><button class="s" data-act="left" data-oi="${oi}" title="Przesuń w lewo">◀</button><button class="s" data-act="right" data-oi="${oi}" title="Przesuń w prawo">▶</button><button class="s" data-act="card" data-oi="${oi}">Karta</button><button class="s" data-act="del" data-oi="${oi}" title="Usuń ofertę">✕</button></div>
    </th>`;
  };
  const sub = t.offers.map(() => (TP.showInit ? '<th>Cena pierwotna</th>' : '') + '<th>Cena jedn.</th><th>Wartość</th>').join('');
  const span = TP.showInit ? 3 : 2;

  const itemRows = t.items.map((it, ii) => `<tr data-ii="${ii}">
    <td class="stick">${ii + 1}<br><button class="s d" data-del-item="${ii}" title="Usuń pozycję">✕</button></td>
    <td class="desc"><textarea data-i="${ii}" data-f="description" rows="2">${esc(it.description)}</textarea></td>
    <td><input class="t" style="width:60px" data-i="${ii}" data-f="unit" value="${esc(it.unit)}"></td>
    <td><input style="width:80px" data-i="${ii}" data-f="qty" value="${esc(fmtIn(it.qty))}"></td>
    <td><input style="width:100px" data-i="${ii}" data-f="budget_price" value="${esc(fmtIn(it.budget_price))}"></td>
    ${t.offers.map((o, oi) => {
      const p = ph(o, it);
      return (TP.showInit ? `<td><input style="width:105px" data-o="${oi}" data-pi="${ii}" data-pf="price_initial" value="${esc(fmtIn(p.price_initial))}"></td>` : '') +
        `<td data-cell="${oi}:${ii}"><input style="width:105px" data-o="${oi}" data-pi="${ii}" data-pf="price_final" value="${esc(fmtIn(p.price_final))}"></td><td class="v" data-cv="${oi}:${ii}"></td>`;
    }).join('')}
    <td><select data-i="${ii}" data-f="award_offer_id" style="min-width:150px"><option value="">(oferta wybrana)</option>${opts(t.offers.map(o => [o.id, offerName(o)]), it.award_offer_id || '')}</select></td>
  </tr>`).join('');

  const sumRow = (label, key, cls = '') => `<tr class="sum ${cls}"><td class="stick lbl" colspan="5">${esc(label)}</td>${t.offers.map((o, oi) => `<td class="v" colspan="${span}" data-ov="${oi}:${key}"></td>`).join('')}<td></td></tr>`;
  const inRow = (label, key, numeric, hint = '') => `<tr class="sum"><td class="stick lbl" colspan="5">${esc(label)}${hint ? `<div class="muted small" style="font-weight:400">${esc(hint)}</div>` : ''}</td>${t.offers.map((o, oi) => `<td colspan="${span}">${numeric ? `<input data-o="${oi}" data-of="${key}" value="${esc(fmtIn(o[key]))}">` : `<textarea class="t" rows="1" data-o="${oi}" data-of="${key}">${esc(o[key])}</textarea>`}</td>`).join('')}<td></td></tr>`;

  $('#view').innerHTML = `
  <div class="row"><a href="#tabele">← Tabele</a><span class="spacer"></span>
    <a class="btn" href="/api/tables/${t.id}/export.pdf" target="_blank">PDF</a>
    <a class="btn" href="/api/tables/${t.id}/export.docx">Word</a>
    <a class="btn" href="/api/tables/${t.id}/export.xlsx">Excel</a>
    <button id="copytp">Duplikuj</button><button class="d" id="deltp">Usuń</button></div>
  <div class="row" style="margin:10px 0 4px"><h1>TP nr ${esc(t.number)} – ${esc(t.title || '(bez tytułu)')}</h1>${statusTag(t.status)}</div>

  <div class="card" id="hdr"><div class="grid">
    ${field('Numer TP', 'number', t.number)}
    <label class="f wide" style="grid-column:span 2">Tytuł / zakres<input name="title" value="${esc(t.title)}"></label>
    <label class="f">Rodzaj<select name="kind">${opts(['Roboty','Materiały','Usługi','Sprzęt'], t.kind)}</select></label>
    <label class="f">Status<select name="status">${opts(statuses, t.status)}</select></label>
    ${field('Budowa / kontrakt', 'contract_name', t.contract_name)}
    ${field('Kod budowy', 'contract_code', t.contract_code)}
    ${field('Nr zadania', 'task_number', t.task_number)}
    ${field('Produkt / grupa', 'product', t.product)}
    ${field('Rejon', 'region', t.region)}
    ${field('Typ zakupu', 'purchase_type', t.purchase_type)}
    ${field('Osoba odpowiedzialna', 'responsible', t.responsible, 'text', 'list="peoplelist"')}
    ${field('Data tabeli', 'table_date', t.table_date, 'date')}
    ${field('Termin składania ofert', 'offers_deadline', t.offers_deadline, 'date')}
    ${field('Waluta', 'currency', t.currency)}
    ${field('Budżet (kwota, gdy brak cen budżetowych w pozycjach)', 'budget_manual', fmtIn(t.budget_manual))}
  </div></div>

  <div class="kpis" id="kpis"></div>

  <h2>Zestawienie ofert</h2>
  <div class="row" style="margin-bottom:8px">
    <button class="p" id="addoff">+ Oferta</button><button id="additem">+ Pozycja</button>
    <button id="pasteitems">Wklej pozycje z Excela</button>
    <label class="row small"><input type="checkbox" id="showinit" style="width:auto" ${TP.showInit ? 'checked' : ''}> pokaż ceny pierwotne (przed negocjacjami)</label>
    <span class="spacer"></span><span class="small muted">Zielone tło – najniższa cena w pozycji. Ramka – pozycja przyznana oferentowi.</span>
  </div>
  <div class="scroll card" style="padding:0">
  <table class="cmp" id="cmp">
    <thead>
      <tr><th class="stick" rowspan="2">Lp.</th><th rowspan="2">Opis pozycji</th><th rowspan="2">J.m.</th><th rowspan="2">Ilość</th><th rowspan="2">Budżet<br>cena jedn.</th>${t.offers.map(offerHead).join('')}<th rowspan="2">Przyznano</th></tr>
      <tr>${sub}</tr>
    </thead>
    <tbody>
      ${itemRows || ''}
      ${sumRow('Wartość oferty wg cen jednostkowych', 'items_sum')}
      ${inRow('Wartość początkowa oferty (jeśli inna niż z cen)', 'initial_value_manual', true, 'puste = suma cen pierwotnych')}
      ${inRow('Upust negocjacyjny kwotowy', 'extra_neg_discount', true)}
      ${sumRow('Upusty negocjacyjne razem', 'negotiation_discount')}
      ${sumRow('Wartość po upustach negocjacyjnych', 'value_after_negotiation')}
      ${inRow('Upusty pozostałe', 'other_discounts', true)}
      ${sumRow('Wartość ostateczna oferty netto', 'value_final', 'key')}
      ${sumRow('Łączny upust %', 'discount_pct')}
      ${sumRow('Protokoły z negocjacji', 'protocols')}
      ${OFFER_TEXT.map(([k, l]) => inRow(l, k, false)).join('')}
      <tr class="sum"><td class="stick lbl" colspan="5">Waluta / kurs</td>${t.offers.map((o, oi) => `<td colspan="${span}"><div class="row" style="flex-wrap:nowrap"><input class="t" data-o="${oi}" data-of="currency" value="${esc(o.currency || '')}" placeholder="${esc(cur)}" style="width:70px"><input data-o="${oi}" data-of="exchange_rate" value="${esc(fmtIn(o.exchange_rate))}" placeholder="kurs"></div></td>`).join('')}<td></td></tr>
      ${sumRow('Wartość wybranych (przyznanych) pozycji', 'selected_value')}
      ${sumRow('Miejsce w rankingu cenowym', 'rank')}
    </tbody>
  </table></div>

  <h2>Porównanie wartości</h2>
  <div class="card"><div class="bars" id="bars"></div></div>

  <h2>Wybór i uzasadnienie</h2>
  <div class="card" id="ftr"><div class="grid">
    <label class="f wide">Uzasadnienie wyboru<textarea name="justification">${esc(t.justification)}</textarea></label>
    <label class="f wide">Zapytania wysłano do<textarea name="inquiries_sent_to" placeholder="puste = lista oferentów">${esc(t.inquiries_sent_to)}</textarea></label>
    <label class="f wide">Uwagi<textarea name="comments">${esc(t.comments)}</textarea></label>
  </div>
  <h3>Ścieżka akceptacji (podpisy na wydruku)</h3>
  <div class="scroll"><table class="list" id="appr"><thead><tr><th>Etap</th><th>Stanowisko</th><th>Imię i nazwisko</th><th>Decyzja</th><th>Data</th><th></th></tr></thead><tbody>
  ${(t.approvers || []).map((a, i) => `<tr><td><select data-ap="${i}" data-af="stage" style="min-width:150px">${opts(['', ...stages()], a.stage || '')}</select></td><td><input data-ap="${i}" data-af="role" value="${esc(a.role)}"></td><td><input data-ap="${i}" data-af="name" list="peoplelist" value="${esc(a.name)}" placeholder="wybierz lub wpisz"></td><td><select data-ap="${i}" data-af="decision">${opts(['', 'Akceptacja', 'Pozytywna opinia', 'Negatywna opinia', 'Odrzucenie', 'Do poprawy', 'Zatwierdzenie'], a.decision)}</select></td><td><input type="date" data-ap="${i}" data-af="date" value="${esc((a.date || '').slice(0, 10))}"></td><td style="white-space:nowrap"><button class="s" data-mvap="${i}:-1" title="W górę">▲</button><button class="s" data-mvap="${i}:1" title="W dół">▼</button><button class="s d" data-delap="${i}">✕</button></td></tr>`).join('')}
  </tbody></table></div><div class="row" style="margin-top:6px"><button class="s" id="addap">+ Osoba</button><button class="s" id="defap">Wczytaj ścieżkę domyślną</button><a class="small" href="#osoby">Słownik osób</a></div>
  </div>

  <h2>Protokoły z negocjacji</h2>
  <div class="card" id="negs"></div>`;

  bindTable();
  updateCalc();
  renderNegs();
}
function fmtIn(v) { if (v === null || v === undefined || v === '') return ''; const n = Number(v); return isNaN(n) ? String(v) : String(Math.round(n * 10000) / 10000).replace('.', ','); }

function updateCalc() {
  const t = TP.t;
  const cur = t.currency || 'PLN';
  t.offers.forEach((o, oi) => {
    let itemsSum = 0;
    t.items.forEach((it, ii) => {
      const iv = (o.item_values || {})[it.id] || {};
      const cv = $(`[data-cv="${oi}:${ii}"]`); if (cv) cv.textContent = fmt(iv.value_final);
      const cell = $(`[data-cell="${oi}:${ii}"]`);
      const best = it.best_offer_id === o.id;
      const aw = it.awarded_offer_id === o.id;
      [cell, cv].forEach(el => { if (el) { el.classList.toggle('best', best); el.classList.toggle('aw', aw); } });
      if (iv.value_final) itemsSum += iv.value_final;
    });
    const set = (k, v) => { const el = $(`[data-ov="${oi}:${k}"]`); if (el) el.textContent = v; };
    set('items_sum', fmt(itemsSum));
    set('negotiation_discount', o.negotiation_discount ? fmt(o.negotiation_discount) : '');
    set('value_after_negotiation', fmt(o.value_after_negotiation));
    set('value_final', fmt(o.value_final));
    set('discount_pct', o.discount_pct ? fmt(o.discount_pct) + ' %' : '');
    set('protocols', o.protocols || '');
    set('selected_value', o.selected_value ? fmt(o.selected_value) : '');
    set('rank', o.rank ? (o.rank === 1 ? '1 (najtańsza)' : o.rank) : '');
  });
  const sel = t.offers.find(o => o.id === t.selected_offer_id);
  const k = $('#kpis');
  if (k) {
    const diff = t.budget_diff;
    k.innerHTML = [
      ['Oferty', t.offers.length],
      ['Najtańsza oferta', (() => { const c = t.offers.find(o => o.id === t.cheapest_offer_id); return c ? `${fmt(c.value_final)} ${cur}<span style="display:block">${esc(offerName(c))}</span>` : '—'; })()],
      ['Oferta optymalna (min. ceny pozycji)', t.optimal_value ? fmt(t.optimal_value) + ' ' + cur : '—'],
      ['Wybrana / rekomendowana', sel || t.recommended_value ? `${fmt(t.recommended_value)} ${cur}<span style="display:block">${esc(sel ? offerName(sel) : 'przyznane pozycje')}</span>` : '<span>nie wybrano</span>'],
      ['Budżet', t.budget_total ? fmt(t.budget_total) + ' ' + cur : '—'],
      ['Wynik względem budżetu', diff === null || diff === undefined ? '—' : `<span style="color:${diff >= 0 ? 'var(--ok)' : 'var(--bad)'}">${diff >= 0 ? '+' : ''}${fmt(diff)} ${cur}</span><span style="display:block">${fmt(t.budget_pct)} % budżetu</span>`],
    ].map(([l, v]) => `<div class="kpi"><span>${l}</span><b>${v}</b></div>`).join('');
  }
  const b = $('#bars');
  if (b) {
    const vals = t.offers.map(o => o.value_final || 0);
    const max = Math.max(...vals, t.budget_total || 0, 1);
    b.innerHTML = t.offers.map(o => `<div class="bar ${o.id === t.selected_offer_id ? 'sel' : ''}"><div>${o.rank ? o.rank + '. ' : ''}${esc(offerName(o))}</div><div class="tr"><div class="fill" style="width:${(o.value_final || 0) / max * 100}%"></div>${t.budget_total ? `<div class="bl" style="left:${t.budget_total / max * 100}%" title="Budżet"></div>` : ''}</div><div class="num">${fmt(o.value_final)} ${esc(cur)}</div></div>`).join('') +
      (t.budget_total ? `<div class="small muted">Czerwona linia – budżet ${fmt(t.budget_total)} ${esc(cur)}</div>` : '') || '<span class="muted">Dodaj oferty, aby zobaczyć porównanie.</span>';
  }
}

function bindTable() {
  const t = TP.t;
  $('#hdr').addEventListener('input', e => { const el = e.target; if (!el.name) return; t[el.name] = el.value; touch(); });
  $('#hdr').addEventListener('change', e => { if (e.target.name === 'status' || e.target.name === 'currency') { t[e.target.name] = e.target.value; saveTable(true); } });
  $('#ftr').addEventListener('input', e => {
    const el = e.target;
    if (el.name) { t[el.name] = el.value; touch(); return; }
    if (el.dataset.ap !== undefined) { t.approvers[+el.dataset.ap][el.dataset.af] = el.value; touch(); }
  });
  $('#ftr').addEventListener('change', e => {
    const el = e.target; if (el.dataset.ap === undefined) return;
    const a = t.approvers[+el.dataset.ap]; a[el.dataset.af] = el.value;
    if (el.dataset.af === 'name') {
      const p = personByName(el.value);
      a.person_id = p ? p.id : null;
      if (p && !a.role && p.position) { a.role = p.position; $(`[data-ap="${el.dataset.ap}"][data-af="role"]`).value = p.position; }
      if (p && !a.stage && p.default_stage) { a.stage = p.default_stage; $(`[data-ap="${el.dataset.ap}"][data-af="stage"]`).value = p.default_stage; }
    }
    touch();
  });
  $('#addap').onclick = () => { t.approvers = t.approvers || []; t.approvers.push({stage: '', role: '', name: ''}); saveTable(true); };
  $('#defap').onclick = async () => {
    if ((t.approvers || []).some(a => a.name || a.decision) && !confirmBox('Zastąpić obecną ścieżkę akceptacji ścieżką domyślną z ustawień?')) return;
    t.approvers = await api('/api/default-path?responsible=' + encodeURIComponent(t.responsible || '')); saveTable(true);
  };
  $$('[data-delap]').forEach(b => b.onclick = () => { t.approvers.splice(+b.dataset.delap, 1); saveTable(true); });
  $$('[data-mvap]').forEach(b => b.onclick = () => {
    const [i, d] = b.dataset.mvap.split(':').map(Number), j = i + d;
    if (j < 0 || j >= t.approvers.length) return;
    [t.approvers[i], t.approvers[j]] = [t.approvers[j], t.approvers[i]]; saveTable(true);
  });

  const cmp = $('#cmp');
  cmp.addEventListener('input', e => {
    const el = e.target, d = el.dataset;
    if (d.i !== undefined && d.f) { t.items[+d.i][d.f] = el.value; touch(); }
    else if (d.pi !== undefined) {
      const o = t.offers[+d.o], it = t.items[+d.pi];
      o.prices = o.prices || {}; o.prices[it.id] = o.prices[it.id] || {};
      o.prices[it.id][d.pf] = el.value; touch();
    } else if (d.of) { t.offers[+d.o][d.of] = el.value; touch(); }
  });
  cmp.addEventListener('change', e => {
    const el = e.target, d = el.dataset;
    if (d.f === 'award_offer_id') { t.items[+d.i].award_offer_id = el.value ? +el.value : null; saveTable(); }
    if (d.oc !== undefined) { t.offers[+d.oc].contact_id = el.value ? +el.value : null; saveTable(true); }
  });
  // nawigacja Enter w dół
  cmp.addEventListener('keydown', e => {
    if (e.key !== 'Enter' || e.target.tagName !== 'INPUT') return;
    e.preventDefault();
    const td = e.target.closest('td'), tr = td.closest('tr');
    const idx = [...tr.children].indexOf(td);
    let nx = tr.nextElementSibling;
    while (nx) { const c = nx.children[idx]; const inp = c && c.querySelector('input'); if (inp) { inp.focus(); inp.select(); return; } nx = nx.nextElementSibling; }
  });
  cmp.addEventListener('click', async e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.delItem !== undefined) {
      const ii = +b.dataset.delItem; if (!confirmBox('Usunąć pozycję ' + (ii + 1) + '?')) return;
      t.items.splice(ii, 1); saveTable(true); return;
    }
    const oi = +b.dataset.oi, o = t.offers[oi];
    if (b.dataset.act === 'sel') { t.selected_offer_id = t.selected_offer_id === o.id ? null : o.id; saveTable(true); }
    if (b.dataset.act === 'del') { if (!confirmBox('Usunąć ofertę ' + offerName(o) + '?')) return; t.offers.splice(oi, 1); if (t.selected_offer_id === o.id) t.selected_offer_id = null; saveTable(true); }
    if (b.dataset.act === 'left' && oi > 0) { [t.offers[oi - 1], t.offers[oi]] = [t.offers[oi], t.offers[oi - 1]]; saveTable(true); }
    if (b.dataset.act === 'right' && oi < t.offers.length - 1) { [t.offers[oi + 1], t.offers[oi]] = [t.offers[oi], t.offers[oi + 1]]; saveTable(true); }
    if (b.dataset.act === 'card') { if (TP.dirty) await saveTable(); location.hash = 'kontrahent-' + o.contractor_id; }
    if (b.dataset.act === 'neg') editNeg(null, o.id);
  });
  $('#showinit').onchange = e => { TP.showInit = e.target.checked; renderTable(); };
  $('#additem').onclick = () => { t.items.push({description: '', unit: 'kpl', qty: 1}); saveTable(true); };
  $('#pasteitems').onclick = pasteItemsDialog;
  $('#addoff').onclick = () => pickContractor(async c => {
    if (t.offers.some(o => o.contractor_id === c.id)) { toast('Ten oferent jest już w tabeli', true); return; }
    t.offers.push({contractor_id: c.id, contractor: c, currency: t.currency, payment_form: SETTINGS.default_payment_form || '', payment_term: SETTINGS.default_payment_term || '', prices: {}});
    await saveTable(true);
  });
  $('#deltp').onclick = async () => { if (!confirmBox('Usunąć całą tabelę porównawczą wraz z ofertami i protokołami?')) return; await api('/api/tables/' + t.id, {method: 'DELETE'}); location.hash = 'tabele'; };
  $('#copytp').onclick = async () => { if (TP.dirty) await saveTable(); const r = await api(`/api/tables/${t.id}/copy`, {method: 'POST'}); toast('Utworzono kopię'); location.hash = 'tp-' + r.id; };
}

/* potwierdzenie bez window.confirm – prosty dialog synchroniczny nie istnieje, więc używamy confirm w zwykłej przeglądarce */
function confirmBox(msg) { try { return window.confirm(msg); } catch (e) { return true; } }

function pasteItemsDialog() {
  modal(`<h2 style="margin-top:0">Wklej pozycje z Excela</h2>
  <p class="muted small">Skopiuj w Excelu kolumny: <b>Opis</b>, <b>J.m.</b>, <b>Ilość</b> (opcjonalnie <b>Cena budżetowa</b>) i wklej poniżej. Każdy wiersz to jedna pozycja.</p>
  <textarea id="pst" style="min-height:220px" placeholder="Roboty ziemne	m3	3400	15,00"></textarea>
  <label class="row small" style="margin-top:8px"><input type="checkbox" id="pstrep" style="width:auto"> zastąp istniejące puste pozycje</label>
  <div class="row" style="margin-top:12px"><span class="spacer"></span><button id="pc">Anuluj</button><button class="p" id="pok">Dodaj pozycje</button></div>`);
  $('#pc').onclick = closeModal;
  $('#pok').onclick = () => {
    const rows = $('#pst').value.split(/\r?\n/).map(l => l.split('\t')).filter(r => r.join('').trim());
    if ($('#pstrep').checked) TP.t.items = TP.t.items.filter(it => (it.description || '').trim());
    rows.forEach(r => TP.t.items.push({description: (r[0] || '').trim(), unit: (r[1] || '').trim(), qty: num(r[2]) ?? 1, budget_price: num(r[3])}));
    closeModal(); saveTable(true);
  };
}

/* ---------------- negocjacje ---------------- */
function renderNegs() {
  const t = TP.t, box = $('#negs');
  const negs = t.negotiations || [];
  box.innerHTML = `${negs.length ? `<table class="list"><thead><tr><th>Nr</th><th>Data</th><th>Oferent</th><th>Forma</th><th>Uczestnicy</th><th></th></tr></thead><tbody>${negs.map(n => {
    const o = t.offers.find(x => x.id === n.offer_id);
    return `<tr><td>${esc(n.number)}</td><td>${esc(n.neg_date)}</td><td>${esc(o ? offerName(o) : '—')}</td><td>${esc(n.mode)}</td><td class="small">${esc(n.participants_our)}<br>${esc(n.participants_their)}</td>
      <td class="row" style="justify-content:flex-end"><a class="btn" href="/api/negotiations/${n.id}/export.pdf" target="_blank">PDF</a><a class="btn" href="/api/negotiations/${n.id}/export.docx">Word</a><button data-ne="${n.id}">Edytuj</button><button class="d" data-nd="${n.id}">✕</button></td></tr>`;
  }).join('')}</tbody></table>` : '<p class="muted">Brak protokołów. Dodaj protokół dla oferenta – ceny przed i po negocjacjach pobierane są z tabeli (ceny pierwotne i końcowe).</p>'}
  <button class="p" id="addneg" style="margin-top:8px">+ Protokół z negocjacji</button>`;
  $('#addneg').onclick = () => editNeg(null, t.selected_offer_id || (t.offers[0] && t.offers[0].id));
  $$('[data-ne]', box).forEach(b => b.onclick = () => editNeg(negs.find(n => n.id === +b.dataset.ne)));
  $$('[data-nd]', box).forEach(b => b.onclick = async () => { if (!confirmBox('Usunąć protokół?')) return; await api('/api/negotiations/' + b.dataset.nd, {method: 'DELETE'}); TP.t = await api('/api/tables/' + t.id); renderTable(); });
}

function editNeg(n, offerId) {
  const t = TP.t;
  n = n || {offer_id: offerId, neg_date: today(), mode: 'spotkanie', round: 1, participants_our: t.responsible || '',
    subject: `Negocjacje warunków oferty w postępowaniu: ${t.title || ''}`};
  const o = t.offers.find(x => x.id === (n.offer_id || offerId));
  if (!n.id && o && o.contact && o.contact.name) n.participants_their = o.contact.name;
  modal(`<h2 style="margin-top:0">${n.id ? 'Protokół ' + esc(n.number) : 'Nowy protokół z negocjacji'}</h2>
  <form id="negf"><div class="grid">
    <label class="f">Oferent<select name="offer_id">${opts(t.offers.map(x => [x.id, offerName(x)]), n.offer_id)}</select></label>
    ${field('Numer protokołu (puste = automatyczny)', 'number', n.number)}
    ${field('Data', 'neg_date', n.neg_date, 'date')}
    ${field('Runda', 'round', n.round, 'number')}
    ${field('Miejsce', 'place', n.place)}
    <label class="f">Forma<select name="mode">${opts(['spotkanie', 'wideokonferencja', 'telefonicznie', 'e-mail', 'platforma zakupowa'], n.mode)}</select></label>
    <label class="f wide">Uczestnicy – Zamawiający<textarea name="participants_our">${esc(n.participants_our)}</textarea></label>
    <label class="f wide">Uczestnicy – Oferent<textarea name="participants_their">${esc(n.participants_their)}</textarea></label>
    <label class="f wide">Przedmiot negocjacji<textarea name="subject">${esc(n.subject)}</textarea></label>
    <label class="f wide">Przebieg i ustalenia<textarea name="findings" style="min-height:100px">${esc(n.findings)}</textarea></label>
    <label class="f wide">Dodatkowe uzgodnione warunki<textarea name="agreed_terms">${esc(n.agreed_terms)}</textarea></label>
    <label class="f wide">Wnioski<textarea name="conclusions">${esc(n.conclusions)}</textarea></label>
  </div>
  <p class="small muted">Do protokołu trafiają automatycznie: ceny pierwotne i końcowe z tabeli, uzyskany upust oraz warunki handlowe oferty (płatność, gwarancja, zabezpieczenie, termin).</p>
  <div class="row" style="margin-top:12px"><span class="spacer"></span><button type="button" id="negc">Anuluj</button><button class="p">Zapisz</button></div></form>`);
  $('#negc').onclick = closeModal;
  $('#negf').onsubmit = async e => {
    e.preventDefault();
    const d = formData(e.target); d.offer_id = +d.offer_id; d.round = +d.round || 1;
    if (TP.dirty) await saveTable();
    if (n.id) await api('/api/negotiations/' + n.id, {method: 'PUT', body: d});
    else await api(`/api/tables/${t.id}/negotiations`, {method: 'POST', body: d});
    if (!n.id && t.status === 'Robocza') { t.status = 'W negocjacjach'; await saveTable(); }
    closeModal(); TP.t = await api('/api/tables/' + t.id); renderTable(); toast('Zapisano protokół');
  };
}

/* ---------------- wybór / dodanie kontrahenta ---------------- */
function pickContractor(cb) {
  modal(`<h2 style="margin-top:0">Dodaj ofertę – wybierz oferenta</h2>
  <div class="row"><input id="pq" placeholder="Szukaj po nazwie, NIP, mieście, branży, osobie…"><button class="p" id="pnew">+ Nowy kontrahent (po NIP)</button></div>
  <div class="pick" id="pl" style="margin-top:10px"></div>
  <div class="row" style="margin-top:12px"><span class="spacer"></span><button id="pcl">Zamknij</button></div>`);
  const load = async () => {
    const list = await api('/api/contractors?q=' + encodeURIComponent($('#pq').value));
    $('#pl').innerHTML = list.map(c => `<div data-id="${c.id}"><b>${esc(c.name)}</b> <span class="muted small">${esc(c.nip || '')} · ${esc(c.city || '')} · ${esc(c.categories || '')}</span>${c.blocked ? ' <span class="tag bad">zablokowany</span>' : ''}<br><span class="small muted">${esc(c.contact_name || '')} ${c.vat_status ? '· VAT: ' + esc(c.vat_status) : ''}</span></div>`).join('') || '<div class="muted">Brak wyników – dodaj nowego kontrahenta.</div>';
  };
  let tm; $('#pq').oninput = () => { clearTimeout(tm); tm = setTimeout(load, 200); };
  $('#pl').onclick = async e => { const d = e.target.closest('[data-id]'); if (!d) return; const c = await api('/api/contractors/' + d.dataset.id); if (c.blocked && !confirmBox('Kontrahent jest zablokowany. Dodać mimo to?')) return; closeModal(); cb(c); };
  $('#pcl').onclick = closeModal;
  $('#pnew').onclick = () => contractorForm(null, c => cb(c));
  load();
}

function contractorFields(c) {
  const q = SETTINGS.qualification_statuses || ['brak kwalifikacji'];
  return `<div class="grid">
    <label class="f">NIP<div class="row" style="flex-wrap:nowrap"><input name="nip" value="${esc(c.nip)}" placeholder="0000000000"><button type="button" class="p" id="mf">Pobierz z MF</button></div></label>
    <label class="f wide" style="grid-column:span 2">Nazwa<input name="name" value="${esc(c.name)}" required></label>
    ${field('Kod / skrót', 'code', c.code)}
    ${field('REGON', 'regon', c.regon)}
    <label class="f">KRS<div class="row" style="flex-wrap:nowrap"><input name="krs" value="${esc(c.krs)}"><button type="button" id="krsb">KRS</button></div></label>
    <label class="f">VAT UE (VIES)<div class="row" style="flex-wrap:nowrap"><input name="vat_eu" value="${esc(c.vat_eu)}" placeholder="DE123456789"><button type="button" id="vies">VIES</button></div></label>
    ${field('Kraj', 'country', c.country || 'Polska')}
    ${field('Województwo / region', 'region', c.region)}
    ${field('Adres', 'address', c.address)}
    ${field('Kod pocztowy', 'postal_code', c.postal_code)}
    ${field('Miasto', 'city', c.city)}
    ${field('Telefon', 'phone', c.phone)}
    ${field('E-mail', 'email', c.email, 'email')}
    ${field('WWW', 'website', c.website)}
    <label class="f">Typ<select name="kind">${opts(['Podwykonawca', 'Dostawca', 'Usługodawca', 'Wynajem sprzętu', 'Inny'], c.kind)}</select></label>
    <label class="f">Status kwalifikacji<select name="qualification">${opts(q, c.qualification)}</select></label>
    <label class="f">Ocena (1–5)<select name="rating">${opts([['', '—'], 1, 2, 3, 4, 5], c.rating)}</select></label>
    <label class="f wide">Branże / kategorie (po przecinku)<input name="categories" value="${esc(c.categories)}" placeholder="roboty ziemne, prefabrykaty, geodezja"></label>
    <label class="f wide">Notatki<textarea name="notes">${esc(c.notes)}</textarea></label>
    <label class="row small"><input type="checkbox" name="blocked" style="width:auto" ${c.blocked ? 'checked' : ''}> zablokowany (nie zapraszać)</label>
    <input type="hidden" name="vat_status" value="${esc(c.vat_status)}"><input type="hidden" name="vat_checked_at" value="${esc(c.vat_checked_at)}"><input type="hidden" name="vat_request_id" value="${esc(c.vat_request_id)}"><input type="hidden" name="registration_date" value="${esc(c.registration_date)}">
  </div>
  <div id="govinfo" class="small" style="margin-top:10px"></div>`;
}

function bindGov(root, state) {
  const set = (k, v) => { const el = $(`[name="${k}"]`, root); if (el && v !== undefined && v !== null && v !== '') el.value = v; };
  const info = $('#govinfo', root);
  $('#mf', root).onclick = async () => {
    const nip = $('[name="nip"]', root).value;
    info.innerHTML = 'Pobieranie z białej listy VAT…';
    try {
      const d = await api('/api/gov/nip/' + encodeURIComponent(nip));
      ['name', 'nip', 'regon', 'krs', 'address', 'postal_code', 'city', 'country', 'vat_status', 'vat_checked_at', 'vat_request_id', 'registration_date'].forEach(k => set(k, d[k]));
      state.bank_accounts = d.bank_accounts; state.representatives = d.representatives;
      info.innerHTML = `<div class="card" style="margin:0;background:#f6faf7"><b>Biała lista VAT:</b> <span class="tag ${/czynny/i.test(d.vat_status) && !/nie/i.test(d.vat_status) ? 'ok' : 'bad'}">${esc(d.vat_status)}</span> · identyfikator zapytania: <code>${esc(d.vat_request_id)}</code> · ${esc(d.vat_checked_at)}
        ${d.existing ? `<div class="tag bad" style="margin-top:6px">Kontrahent z tym NIP jest już w bazie: ${esc(d.existing.name)}</div>` : ''}
        ${d.representatives.length ? `<div>Reprezentacja: ${esc(d.representatives.join(', '))}</div>` : ''}
        <div>Rachunki (${d.bank_accounts.length}): ${esc(d.bank_accounts.slice(0, 5).join(', '))}${d.bank_accounts.length > 5 ? '…' : ''}</div></div>`;
    } catch (e) { info.innerHTML = `<span class="tag bad">${esc(e.message)}</span>`; }
  };
  $('#vies', root).onclick = async () => {
    info.innerHTML = 'Sprawdzanie w VIES…';
    try {
      const d = await api('/api/gov/vies/' + encodeURIComponent($('[name="vat_eu"]', root).value));
      if (d.name) set('name', d.name);
      if (d.address) set('address', d.address);
      set('vat_status', d.valid ? 'VIES: aktywny' : 'VIES: nieaktywny'); set('vat_checked_at', today());
      info.innerHTML = `<b>VIES:</b> <span class="tag ${d.valid ? 'ok' : 'bad'}">${d.valid ? 'numer aktywny' : 'numer nieaktywny'}</span> ${esc(d.name)} ${esc(d.address)}`;
    } catch (e) { info.innerHTML = `<span class="tag bad">${esc(e.message)}</span>`; }
  };
  $('#krsb', root).onclick = async () => {
    info.innerHTML = 'Pobieranie odpisu z KRS…';
    try {
      const d = await api('/api/gov/krs/' + encodeURIComponent($('[name="krs"]', root).value));
      state.representatives = d.representatives;
      info.innerHTML = `<b>KRS ${esc(d.krs)}:</b> ${esc(d.name)}<br><b>Reprezentacja:</b> ${esc(d.representatives.join('; '))}<br><b>Sposób reprezentacji:</b> ${esc(typeof d.representation_method === 'string' ? d.representation_method : JSON.stringify(d.representation_method))}${d.pkd.length ? '<br><b>PKD:</b> ' + esc(d.pkd.slice(0, 4).join('; ')) : ''}`;
    } catch (e) { info.innerHTML = `<span class="tag bad">${esc(e.message)}</span>`; }
  };
}

function contractorForm(c, after) {
  const isNew = !c; c = c || {};
  const state = {};
  modal(`<h2 style="margin-top:0">${isNew ? 'Nowy kontrahent' : esc(c.name)}</h2>
  <form id="cf">${contractorFields(c)}
  ${isNew ? `<h3>Osoba kontaktowa</h3><div class="grid">${field('Imię i nazwisko', 'ct_name', '')}${field('Stanowisko', 'ct_position', '')}${field('Telefon', 'ct_phone', '')}${field('E-mail', 'ct_email', '', 'email')}</div>` : ''}
  <div class="row" style="margin-top:14px"><span class="spacer"></span><button type="button" id="cfc">Anuluj</button><button class="p">Zapisz</button></div></form>`);
  bindGov($('#cf'), state);
  $('#cfc').onclick = closeModal;
  $('#cf').onsubmit = async e => {
    e.preventDefault();
    const d = formData(e.target);
    const ct = {name: d.ct_name, position: d.ct_position, phone: d.ct_phone, email: d.ct_email, is_primary: 1};
    ['ct_name', 'ct_position', 'ct_phone', 'ct_email'].forEach(k => delete d[k]);
    d.rating = d.rating ? +d.rating : null;
    if (state.bank_accounts) d.bank_accounts = state.bank_accounts;
    if (state.representatives) d.representatives = state.representatives;
    if (isNew && ct.name) d.contacts = [ct];
    try {
      const r = isNew ? await api('/api/contractors', {method: 'POST', body: d}) : await api('/api/contractors/' + c.id, {method: 'PUT', body: d});
      closeModal(); toast('Zapisano kontrahenta'); if (after) after(r);
    } catch (err) { toast(err.message, true); }
  };
}

/* ---------------- baza kontrahentów ---------------- */
async function viewContractors() {
  $('#view').innerHTML = `
  <div class="row"><h1>Podwykonawcy i dostawcy</h1><span class="spacer"></span>
    <input id="cq" placeholder="Szukaj: nazwa, NIP, miasto, branża, osoba…" style="max-width:340px"><button class="p" id="cnew">+ Dodaj (po NIP)</button></div>
  <p class="muted">Dane rejestrowe pobierane z białej listy VAT Ministerstwa Finansów, VIES i KRS.</p>
  <div class="card scroll" style="padding:0"><table class="list stack" id="ctl"><thead><tr><th>Nazwa</th><th>NIP</th><th>Miasto</th><th>Typ</th><th>Branże</th><th>Kwalifikacja</th><th>Status VAT</th><th>Kontakt</th><th class="num">Oferty</th></tr></thead><tbody></tbody></table></div>`;
  const load = async () => {
    const list = await api('/api/contractors?q=' + encodeURIComponent($('#cq').value));
    $('#ctl tbody').innerHTML = list.map(c => `<tr class="click" data-id="${c.id}"><td><b>${esc(c.name)}</b>${c.blocked ? ' <span class="tag bad">zablokowany</span>' : ''}${c.rating ? ` <span class="small muted">${'★'.repeat(c.rating)}</span>` : ''}</td><td>${esc(c.nip)}</td><td>${esc(c.city)}</td><td>${esc(c.kind)}</td><td class="small">${esc(c.categories)}</td><td class="small">${esc(c.qualification)}</td><td>${vatTag(c)}</td><td class="small">${esc(c.contact_name || '')}</td><td class="num">${c.offers_count}</td></tr>`).join('') || '<tr><td colspan="9" class="muted">Brak kontrahentów.</td></tr>';
  };
  let tm; $('#cq').oninput = () => { clearTimeout(tm); tm = setTimeout(load, 200); };
  $('#ctl').onclick = e => { const tr = e.target.closest('tr[data-id]'); if (tr) location.hash = 'kontrahent-' + tr.dataset.id; };
  $('#cnew').onclick = () => contractorForm(null, c => location.hash = 'kontrahent-' + c.id);
  load();
}
function vatTag(c) {
  if (!c.vat_status) return '<span class="tag">nie sprawdzono</span>';
  const ok = /czynny|aktywny/i.test(c.vat_status) && !/nie|wykre/i.test(c.vat_status);
  return `<span class="tag ${ok ? 'ok' : 'bad'}" title="Sprawdzono: ${esc(c.vat_checked_at)}">${esc(c.vat_status)}</span>`;
}

async function viewContractor(id) {
  const c = await api('/api/contractors/' + id);
  $('#view').innerHTML = `
  <div class="row"><a href="#kontrahenci">← Podwykonawcy i dostawcy</a><span class="spacer"></span>
    <button id="refvat">Odśwież dane z białej listy VAT</button><button id="cedit" class="p">Edytuj</button><button class="d" id="cdel">Usuń</button></div>
  <div class="row" style="margin:10px 0"><h1>${esc(c.name)}</h1>${vatTag(c)}${c.blocked ? '<span class="tag bad">zablokowany</span>' : ''}</div>
  <div class="card"><div class="grid">
    ${[['NIP', c.nip], ['REGON', c.regon], ['KRS', c.krs], ['VAT UE', c.vat_eu], ['Kod', c.code], ['Adres', [c.address, [c.postal_code, c.city].filter(Boolean).join(' '), c.country].filter(Boolean).join(', ')], ['Region', c.region], ['Telefon', c.phone], ['E-mail', c.email], ['WWW', c.website], ['Typ', c.kind], ['Kwalifikacja', c.qualification], ['Ocena', c.rating ? '★'.repeat(c.rating) : ''], ['Branże', c.categories], ['Data rejestracji VAT', c.registration_date], ['Sprawdzono VAT', c.vat_checked_at ? c.vat_checked_at + (c.vat_request_id ? ' · id zapytania ' + c.vat_request_id : '') : '']]
      .filter(x => x[1]).map(([l, v]) => `<div><div class="small muted">${l}</div><div>${esc(v)}</div></div>`).join('')}
    ${c.notes ? `<div class="wide"><div class="small muted">Notatki</div><div>${esc(c.notes).replace(/\n/g, '<br>')}</div></div>` : ''}
  </div></div>

  <h2>Osoby kontaktowe</h2>
  <div class="card scroll" style="padding:0"><table class="list" id="cts"><thead><tr><th>Imię i nazwisko</th><th>Stanowisko</th><th>Telefon</th><th>E-mail</th><th>Główna</th><th></th></tr></thead><tbody>
  ${c.contacts.map(x => `<tr data-id="${x.id}"><td><input data-k="name" value="${esc(x.name)}"></td><td><input data-k="position" value="${esc(x.position)}"></td><td><input data-k="phone" value="${esc(x.phone)}"></td><td><input data-k="email" value="${esc(x.email)}"></td><td><input type="radio" name="prim" data-k="is_primary" ${x.is_primary ? 'checked' : ''} style="width:auto"></td><td><button class="s d" data-del="${x.id}">✕</button></td></tr>`).join('')}
  </tbody></table></div>
  <button id="addct">+ Osoba kontaktowa</button>

  ${c.representatives.length ? `<h2>Reprezentacja (z rejestru)</h2><div class="card"><ul class="plain">${c.representatives.map(r => `<li>${esc(r)}</li>`).join('')}</ul></div>` : ''}
  <h2>Rachunki bankowe na białej liście</h2>
  <div class="card">${c.bank_accounts.length ? `<ul class="plain">${c.bank_accounts.map(a => `<li><code>${esc(a.replace(/(\d{2})(\d{4})(\d{4})(\d{4})(\d{4})(\d{4})(\d{4})/, '$1 $2 $3 $4 $5 $6 $7'))}</code></li>`).join('')}</ul>` : '<p class="muted">Brak danych – kliknij „Odśwież dane z białej listy VAT”.</p>'}
    <div class="row" style="margin-top:8px"><input id="acc" placeholder="Sprawdź rachunek z faktury (26 cyfr)" style="max-width:360px"><button id="accb">Sprawdź na białej liście</button><span id="accr"></span></div></div>

  <h2>Historia ofert</h2>
  <div class="card scroll" style="padding:0"><table class="list"><thead><tr><th>TP</th><th>Tytuł</th><th>Data</th><th class="num">Wartość oferty</th><th>Miejsce</th><th>Wynik</th></tr></thead><tbody>
  ${c.history.map(h => `<tr class="click" onclick="location.hash='tp-${h.id}'"><td>${esc(h.number)}</td><td>${esc(h.title)}</td><td>${esc(h.table_date)}</td><td class="num">${fmt(h.value_final)}</td><td>${h.rank || ''}</td><td>${h.won ? '<span class="tag ok">wybrany</span>' : esc(h.status)}</td></tr>`).join('') || '<tr><td colspan="6" class="muted">Brak ofert.</td></tr>'}
  </tbody></table></div>`;

  $('#cedit').onclick = () => contractorForm(c, () => viewContractor(id));
  $('#cdel').onclick = async () => { if (!confirmBox('Usunąć kontrahenta?')) return; try { await api('/api/contractors/' + id, {method: 'DELETE'}); location.hash = 'kontrahenci'; } catch (e) { toast(e.message, true); } };
  $('#refvat').onclick = async () => {
    if (!c.nip) { toast('Brak NIP', true); return; }
    try { await api(`/api/contractors/${id}/refresh-vat`, {method: 'POST'}); toast('Zaktualizowano dane z białej listy'); viewContractor(id); } catch (e) { toast(e.message, true); }
  };
  $('#accb').onclick = async () => {
    try { const r = await api(`/api/gov/account?nip=${encodeURIComponent(c.nip || '')}&account=${encodeURIComponent($('#acc').value)}`); $('#accr').innerHTML = r.assigned ? `<span class="tag ok">rachunek jest na białej liście</span> <span class="small muted">id ${esc(r.request_id)}</span>` : `<span class="tag bad">rachunku NIE ma na białej liście</span> <span class="small muted">id ${esc(r.request_id)}</span>`; }
    catch (e) { $('#accr').innerHTML = `<span class="tag bad">${esc(e.message)}</span>`; }
  };
  const cts = $('#cts');
  cts.addEventListener('change', async e => {
    const tr = e.target.closest('tr[data-id]'); if (!tr) return;
    const k = e.target.dataset.k; const v = e.target.type === 'radio' ? 1 : e.target.value;
    try { await api('/api/contacts/' + tr.dataset.id, {method: 'PUT', body: {[k]: v}}); toast('Zapisano'); } catch (err) { toast(err.message, true); }
  });
  cts.addEventListener('click', async e => { const b = e.target.closest('[data-del]'); if (!b) return; if (!confirmBox('Usunąć osobę kontaktową?')) return; await api('/api/contacts/' + b.dataset.del, {method: 'DELETE'}); viewContractor(id); });
  $('#addct').onclick = async () => { await api(`/api/contractors/${id}/contacts`, {method: 'POST', body: {name: '', is_primary: c.contacts.length ? 0 : 1}}); viewContractor(id); };
}

/* ---------------- osoby ---------------- */
async function viewPeople() {
  await loadPeople();
  $('#view').innerHTML = `<div class="row"><h1>Osoby</h1><span class="spacer"></span><button class="p" id="padd">+ Osoba</button></div>
  <p class="muted">Słownik osób sporządzających, opiniujących, akceptujących i zatwierdzających tabele porównawcze. Zmiany zapisują się od razu.</p>
  <div class="card scroll" style="padding:0"><table class="list" id="pl"><thead><tr><th>Imię i nazwisko</th><th>Stanowisko</th><th>Dział</th><th>E-mail</th><th>Telefon</th><th>Etap domyślny</th><th>Aktywna</th><th></th></tr></thead><tbody>
  ${PEOPLE.map(p => `<tr data-id="${p.id}"><td><input data-k="name" value="${esc(p.name)}"></td><td><input data-k="position" value="${esc(p.position)}"></td><td><input data-k="department" value="${esc(p.department)}"></td><td><input data-k="email" value="${esc(p.email)}"></td><td><input data-k="phone" value="${esc(p.phone)}"></td><td><select data-k="default_stage">${opts(['', ...stages()], p.default_stage || '')}</select></td><td><input type="checkbox" data-k="active" style="width:auto" ${p.active ? 'checked' : ''}></td><td><button class="s d" data-del="${p.id}">✕</button></td></tr>`).join('') || '<tr><td colspan="8" class="muted">Brak osób – dodaj pierwszą.</td></tr>'}
  </tbody></table></div>`;
  $('#padd').onclick = () => {
    modal(`<h2 style="margin-top:0">Nowa osoba</h2><form id="pf"><div class="grid">
      ${field('Imię i nazwisko', 'name', '', 'text', 'required')}${field('Stanowisko', 'position', '')}${field('Dział', 'department', '')}${field('E-mail', 'email', '', 'email')}${field('Telefon', 'phone', '')}
      <label class="f">Etap domyślny<select name="default_stage">${opts(['', ...stages()], '')}</select></label></div>
      <div class="row" style="margin-top:14px"><span class="spacer"></span><button type="button" id="pfc">Anuluj</button><button class="p">Dodaj</button></div></form>`);
    $('#pfc').onclick = closeModal;
    $('#pf').onsubmit = async e => { e.preventDefault(); const d = formData(e.target); d.active = 1; try { await api('/api/people', {method: 'POST', body: d}); closeModal(); viewPeople(); } catch (err) { toast(err.message, true); } };
  };
  $('#pl').addEventListener('change', async e => {
    const tr = e.target.closest('tr[data-id]'); if (!tr) return;
    const k = e.target.dataset.k, v = e.target.type === 'checkbox' ? (e.target.checked ? 1 : 0) : e.target.value;
    try { await api('/api/people/' + tr.dataset.id, {method: 'PUT', body: {[k]: v}}); toast('Zapisano'); loadPeople(); } catch (err) { toast(err.message, true); }
  });
  $('#pl').addEventListener('click', async e => {
    const b = e.target.closest('[data-del]'); if (!b) return;
    if (!confirmBox('Usunąć osobę ze słownika? Tabele, w których występuje, zachowają jej nazwisko.')) return;
    await api('/api/people/' + b.dataset.del, {method: 'DELETE'}); viewPeople();
  });
}

/* ---------------- ustawienia ---------------- */
async function viewSettings() {
  const s = SETTINGS = await api('/api/settings');
  await loadPeople();
  $('#view').innerHTML = `<h1>Ustawienia</h1>
  <form id="sf"><div class="card"><h2 style="margin-top:0">Firma (Zamawiający)</h2><div class="grid">
    ${field('Nazwa firmy', 'company_name', s.company_name)}${field('Adres', 'company_address', s.company_address)}${field('NIP', 'company_nip', s.company_nip)}
  </div></div>
  <div class="card"><h2 style="margin-top:0">Wartości domyślne</h2><div class="grid">
    ${field('Waluta', 'default_currency', s.default_currency)}${field('Forma płatności', 'default_payment_form', s.default_payment_form)}${field('Termin płatności', 'default_payment_term', s.default_payment_term)}
    <label class="f wide">Domyślne uzasadnienie wyboru<textarea name="default_justification">${esc(s.default_justification)}</textarea></label>
    <label class="f wide">Etapy ścieżki akceptacji (po jednym w wierszu)<textarea name="approval_stages">${esc(stages().join('\n'))}</textarea></label>
    <label class="f wide">Statusy kwalifikacji kontrahentów (po jednym w wierszu)<textarea name="qualification_statuses">${esc((s.qualification_statuses || []).join('\n'))}</textarea></label>
  </div></div>
  <div class="card"><h2 style="margin-top:0">Domyślna ścieżka akceptacji</h2>
    <p class="muted small">Ta lista trafia do każdej nowej tabeli. Pusta osoba przy etapie „Sporządził” zostanie uzupełniona osobą odpowiedzialną z TP. Osoby dodasz w zakładce <a href="#osoby">Osoby</a>.</p>
    <table class="list" id="dpath"><thead><tr><th>Etap</th><th>Stanowisko</th><th>Osoba</th><th></th></tr></thead><tbody></tbody></table>
    <button type="button" class="s" id="dpadd" style="margin-top:6px">+ Pozycja</button></div>
  <div class="row"><button class="p">Zapisz ustawienia</button><span class="spacer"></span><a class="btn" href="/api/backup">Pobierz kopię zapasową bazy</a></div></form>`;
  let path = JSON.parse(JSON.stringify(s.default_path || []));
  const drawPath = () => {
    $('#dpath tbody').innerHTML = path.map((e, i) => `<tr><td><select name="dp_s${i}" data-dp="${i}" data-k="stage">${opts(['', ...stages()], e.stage)}</select></td><td><input name="dp_r${i}" data-dp="${i}" data-k="role" value="${esc(e.role)}"></td><td><select name="dp_p${i}" data-dp="${i}" data-k="person_id"><option value="">— do uzupełnienia w TP —</option>${opts(PEOPLE.filter(p => p.active).map(p => [p.id, p.name + (p.position ? ' – ' + p.position : '')]), e.person_id || '')}</select></td><td style="white-space:nowrap"><button type="button" class="s" data-dm="${i}:-1">▲</button><button type="button" class="s" data-dm="${i}:1">▼</button><button type="button" class="s d" data-dd="${i}">✕</button></td></tr>`).join('');
  };
  drawPath();
  $('#dpath').addEventListener('change', e => {
    const el = e.target; if (el.dataset.dp === undefined) return;
    const x = path[+el.dataset.dp];
    x[el.dataset.k] = el.dataset.k === 'person_id' ? (el.value ? +el.value : null) : el.value;
    if (el.dataset.k === 'person_id' && x.person_id && !x.role) { const p = PEOPLE.find(q => q.id === x.person_id); if (p) { x.role = p.position || ''; drawPath(); } }
  });
  $('#dpath').addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.dd !== undefined) path.splice(+b.dataset.dd, 1);
    if (b.dataset.dm) { const [i, d] = b.dataset.dm.split(':').map(Number), j = i + d; if (j >= 0 && j < path.length) [path[i], path[j]] = [path[j], path[i]]; }
    drawPath();
  });
  $('#dpadd').onclick = () => { path.push({stage: stages()[1] || '', role: '', person_id: null}); drawPath(); };
  $('#sf').onsubmit = async e => {
    e.preventDefault();
    const d = formData(e.target);
    d.approval_stages = d.approval_stages.split('\n').map(x => x.trim()).filter(Boolean);
    d.default_path = path;
    Object.keys(d).filter(k => k.startsWith('dp_')).forEach(k => delete d[k]);
    d.qualification_statuses = d.qualification_statuses.split('\n').map(x => x.trim()).filter(Boolean);
    SETTINGS = await api('/api/settings', {method: 'PUT', body: d}); toast('Zapisano ustawienia');
  };
}

document.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); if (TP.t && location.hash.startsWith('#tp-')) saveTable(); } });
window.addEventListener('beforeunload', e => { if (TP.dirty && TP.t) { saveTable(); e.preventDefault(); e.returnValue = ''; } });

(async () => { try { SETTINGS = await api('/api/settings'); } catch (e) { /* */ } await loadPeople(); route(); })();
}
