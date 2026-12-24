'use strict';
{
const tg = window.Telegram?.WebApp;
const $ = id => document.getElementById(id);
const view = $('view'), nav = $('nav'), cmd = $('cmd'), quantBox = $('quant'), deskBox = $('desk');
let me = {role: ''}, symbols = [], stack = [], timer, sheetEl = null, chatFrom = '';
const master = () => me.role === 'master';
const memory = {
  get(k, d) { try { return localStorage.getItem(k) || d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* bộ nhớ bị chặn: bỏ qua */ } }};

/* h('div.a.b', {thuộc tính}, ...con): con là chữ luôn vào textContent, không thành HTML */
function h(tag, props, ...kids) {
  const [name, ...cls] = tag.split('.'), el = document.createElement(name);
  if (cls.length) el.className = cls.join(' ');
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'style') el.style.cssText = v;
    else if (v === true) el.setAttribute(k, '');
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  el.append(...kids.flat(3).filter(k => k != null && k !== false));
  return el;
}
const svg = (tag, props) => { const el = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [k, v] of Object.entries(props)) el.setAttribute(k, v); return el; };
/* hình tĩnh từ art.js, không bao giờ nhận dữ liệu từ máy chủ */
const pic = (markup, cls = 'pic') => { const el = h('span.' + cls, {'aria-hidden': 'true'}); el.innerHTML = markup; return el; };
const EYE = {on: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>', off: '<path d="M3 3l18 18M10 5.2A11 11 0 0 1 12 5c6 0 10 7 10 7a18 18 0 0 1-3 3.7M6.3 6.6A17 17 0 0 0 2 12s4 7 10 7c1.700 0 3.200-.5 4.500-1.200"/>'};
const icon = n => pic(EYE[n] ? `<svg class="ico" viewBox="0 0 24 24">${EYE[n]}</svg>` : ART.icon(n));
const charts = CHARTS(h, svg);
/* dùng lại bộ vẽ của báo cáo QuantTrading: nhận khối ngôn ngữ chart hoặc stats */
const draw = (kind, data) => { const box = h('div', null, h('pre', null, h('code.language-' + kind, null, JSON.stringify(data)))); charts.report(box, Math.min(innerWidth, 760) - 36); return box; };
const markdown = html => {
  const art = h('article');
  art.innerHTML = html; // máy chủ render Markdown với HTML thô bị tắt
  charts.report(art, Math.min(innerWidth, 760) - 36);
  for (const a of art.querySelectorAll('a')) a.addEventListener('click', e => { e.preventDefault(); openOut(a.href); });
  return art;
};

/* ---------- số ---------- */
const nf = (v, d = 2) => v == null ? 'chưa có' : v.toLocaleString('vi-VN', {minimumFractionDigits: d, maximumFractionDigits: d}).replace('-', '−').replace(/^−(0([.,]0+)?)$/, '$1');
const sign = (v, d = 2) => v == null ? 'chưa có' : (v > 0 && +v.toFixed(d) ? '+' : '') + nf(v, d);
const pc = (v, d = 2) => v == null ? 'chưa có' : sign(v, d) + '%';
const tone = v => v > 0 ? 'up' : v < 0 ? 'down' : 'flat';
const hidden = () => memory.get('ft.hide', '') === '1';
/* tiền tính bằng tỷ đồng */
const cash = (v, signed) => {
  if (v == null) return 'chưa có';
  if (hidden()) return '••••••';
  const f = signed ? sign : nf;
  return Math.abs(v) >= 1 ? f(v, 2) + ' tỷ' : f(v * 1000, Math.abs(v) >= .1 ? 0 : 1) + ' triệu';
};
const ago = t => { const m = Math.round((Date.now() - new Date(t)) / 60000); return m < 1 ? 'vừa xong' : m < 60 ? m + ' phút trước' : m < 1440 ? Math.floor(m / 60) + ' giờ trước' : new Date(t).toLocaleDateString('vi-VN', {day: '2-digit', month: '2-digit'}); };
const dmy = d => d ? d.slice(0, 10).split('-').reverse().join('/') : '';
const clock = t => new Date(t).toLocaleString('vi-VN', {hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit'});
const plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase();

/* Mã hoá đầu cuối tới máy của chủ app, xem seal.py. Cloudflare ở giữa chỉ thấy gói đã mã hoá. */
const utf = new TextEncoder();
const join = (...parts) => { const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0; for (const p of parts) { out.set(p, at); at += p.length; } return out; };
const locked = (async () => {
  const k = new URLSearchParams(location.search).get('k');
  if (!k || !crypto.subtle) throw new Error('Hãy mở app bằng nút trong bot Telegram để có khoá mã hoá.');
  const server = Uint8Array.from(atob(k.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0)), curve = {name: 'ECDH', namedCurve: 'P-256'};
  const pair = await crypto.subtle.generateKey(curve, false, ['deriveBits']), mine = new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey));
  const shared = await crypto.subtle.deriveBits({name: 'ECDH', public: await crypto.subtle.importKey('raw', server, curve, false, [])}, pair.privateKey, 256);
  const bits = await crypto.subtle.deriveBits({name: 'HKDF', hash: 'SHA-256', salt: new Uint8Array(32), info: join(utf.encode('fincept-v1'), mine, server)}, await crypto.subtle.importKey('raw', shared, 'HKDF', false, ['deriveBits']), 512);
  const aes = (raw, use) => crypto.subtle.importKey('raw', raw, 'AES-GCM', false, [use]);
  return {mine, go: await aes(bits.slice(0, 32), 'encrypt'), back: await aes(bits.slice(32), 'decrypt')};
})();
locked.catch(() => {}); // lỗi được báo ở lần gọi đầu tiên
window.sealed = async (path, method, body) => {
  const {mine, go, back} = await locked, iv = crypto.getRandomValues(new Uint8Array(12));
  const head = utf.encode(JSON.stringify({method, path, auth: 'tma ' + (tg?.initData || '')})), size = new Uint8Array(4);
  new DataView(size.buffer).setUint32(0, head.length);
  const bytes = body == null ? new Uint8Array() : typeof body === 'string' ? utf.encode(body) : new Uint8Array(await body.arrayBuffer());
  const pack = new Uint8Array(await crypto.subtle.encrypt({name: 'AES-GCM', iv}, go, join(size, head, bytes)));
  let res;
  try { res = await fetch('/box', {method: 'POST', body: join(mine, iv, pack)}); }
  catch { throw new Error('Không nối được máy chủ FinceptTerminal. Kiểm tra mạng, hoặc máy tính chạy app đã tắt.'); }
  if (res.status === 502 || res.status === 530) throw new Error('App vừa khởi động lại nên địa chỉ đã đổi. Đóng cửa sổ này rồi mở lại từ bot.');
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || 'Máy chủ báo lỗi ' + res.status);
  const got = new Uint8Array(await res.arrayBuffer());
  const text = new Uint8Array(await crypto.subtle.decrypt({name: 'AES-GCM', iv: got.slice(0, 12), additionalData: iv}, back, got.slice(12)));
  const n = new DataView(text.buffer).getUint32(0);
  return {...JSON.parse(new TextDecoder().decode(text.slice(4, 4 + n))), body: text.slice(4 + n)};
};
async function api(path, body) {
  const res = await sealed('/api/' + path, body ? 'POST' : 'GET', body && JSON.stringify(body));
  let json = {};
  try { json = JSON.parse(new TextDecoder().decode(res.body)); } catch { /* lỗi không phải JSON: báo theo mã */ }
  if (res.status !== 200) throw new Error(typeof json.detail === 'string' ? json.detail : 'Máy chủ báo lỗi ' + res.status);
  return json;
}
window.openOut = url => { if (!/^https?:/.test(url)) return; tg?.openLink ? tg.openLink(url) : window.open(url, '_blank', 'noopener'); };
const sure = text => new Promise(ok => tg?.initData && tg.showConfirm ? tg.showConfirm(text, ok) : ok(confirm(text)));

/* ---------- điều hướng ---------- */
const TABS = {
  dash: ['chart', 'Dashboard'], news: ['news', 'News'], book: ['pie', 'Portfolio'], signals: ['bolt', 'Signals'], quant: ['team', 'Quant'], chat: ['spark', 'AI Chat'],
  mine: ['pie', 'Danh mục']};
const roots = () => master() ? ['dash', 'news', 'book', 'signals', 'quant', 'chat'] : ['mine', 'dash', 'news', 'signals'];
const alive = page => stack.at(-1) === page;
const paint = (...kids) => view.replaceChildren(...kids.flat(3).filter(Boolean));
function backButton() {
  const page = stack.at(-1);
  const on = sheetEl || stack.length > 1 || page?.name === 'quant' && quantFrame.isDeep;
  on ? tg?.BackButton?.show() : tg?.BackButton?.hide();
}
function show(page) {
  clearTimeout(timer);
  const root = stack[0].name;
  for (const b of nav.children) b.dataset.tab === root ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current');
  quantBox.hidden = page.name !== 'quant'; deskBox.hidden = page.name !== 'desk'; view.hidden = !quantBox.hidden || !deskBox.hidden;
  closeFound();
  view.classList.remove('enter'); void view.offsetWidth; view.classList.add('enter'); // hiệu ứng chỉ chạy khi đổi trang
  PAGES[page.name](page);
  backButton();
}
function open(page) { if (stack.length) stack.at(-1).y = scrollY; stack.push(page); show(page); scrollTo(0, 0); }
function tab(name) { tg?.HapticFeedback?.selectionChanged?.(); stack = []; open({name}); }
function back() {
  if (sheetEl) { sheetEl.close(); return; }
  if (stack.at(-1)?.name === 'quant' && quantFrame.isDeep) { quantFrame.back(); return; }
  if (stack.length < 2) return;
  stack.pop();
  const page = stack.at(-1);
  show(page); scrollTo(0, page.y || 0);
  page.restore = page.y; // trang tải lại dữ liệu xong thì cuộn về chỗ cũ
}
const settle = page => { if (page.restore != null) { scrollTo(0, page.restore); page.restore = null; } };
const backLink = () => !tg?.initData && h('button.link.pad', {onclick: back}, 'Quay lại');
const wait = text => h('p.empty', null, text || 'Đang tải…');
function fail(page, e, box) {
  if (!alive(page)) return;
  const el = h('div.empty', null, h('p', null, e.message), h('button.link', {onclick: () => show(page)}, 'Thử lại'));
  box ? box.replaceChildren(el) : paint(backLink(), el);
}
async function load(page, path, render) {
  if (!page.data) paint(backLink(), wait());
  else render(page.data); // quay lại thì có ngay, rồi cập nhật
  try {
    const data = await api(path);
    if (!alive(page)) return;
    page.data = data; render(data); settle(page);
  } catch (e) { if (!page.data) fail(page, e); }
}
function sheet(title, ...body) {
  const el = h('dialog.sheet', {'aria-label': title, tabindex: -1, onclick: e => { if (e.target === el) el.close(); }},
    h('header', null, h('h2', null, title), h('button.close', {'aria-label': 'Đóng', onclick: () => el.close()}, icon('cross'))), body);
  el.addEventListener('close', () => { el.remove(); sheetEl = null; backButton(); });
  document.body.append(el); sheetEl = el; el.showModal(); el.focus({preventScroll: true}); backButton();
  return el;
}
const choose = (title, options, now, done) => {
  const el = sheet(title, h('div.options', {role: 'radiogroup', 'aria-label': title}, options.map(([id, name, hint, ico, cls]) =>
    h('button.choice', {role: 'radio', 'aria-checked': String(id === now), onclick: () => { el.close(); done(id); }},
      ico && pic(ART.icon(ico), 'tile.mini' + (cls || '')), h('span', null, h('b', null, name), h('small', null, hint)), id === now && pic(ART.icon('check'), 'tick.on')))));
};
const chips = (items, now, pick, cls = 'chips') => {
  const box = h('div.' + cls, null, items.map(([id, name]) => h('button', {'aria-pressed': String(id === now), onclick: e => {
    for (const b of box.children) b.setAttribute('aria-pressed', String(b === e.currentTarget)); pick(id);
  }}, name)));
  return box;
};

/* ---------- giao diện ---------- */
const LOOKS = [['fincept', 'Fincept Terminal', 'Nền đen, chữ ngà, điểm nhấn cam, phông máy.', 'terminal'], ['auto', 'Xanh vàng', 'Xanh lá đậm và vàng đậm, sáng tối theo Telegram.', 'phone'],
  ['light', 'Xanh vàng sáng', 'Luôn nền trắng.', 'sun'], ['dark', 'Xanh vàng tối', 'Luôn nền tối.', 'moon']];
const look = () => memory.get('ft.look', 'fincept');
function theme() {
  const auto = tg?.initData ? tg.colorScheme : matchMedia('(prefers-color-scheme:dark)').matches ? 'dark' : 'light';
  const now = look() === 'auto' ? auto : look();
  document.documentElement.dataset.theme = now;
  memory.set('qt.look', now); quantFrame.theme?.(); deskFrame.theme?.();
  try { const s = getComputedStyle(document.documentElement); tg?.setHeaderColor(s.getPropertyValue('--main').trim()); tg?.setBackgroundColor(s.getPropertyValue('--bg').trim()); } catch { /* Telegram bản cũ */ }
}
const themes = () => choose('Giao diện', LOOKS.map(l => [...l, '.look-' + l[0]]), look(), id => { memory.set('ft.look', id); theme(); });

/* ---------- dòng lệnh ---------- */
let found = null;
const closeFound = () => { found?.remove(); found = null; };
function search(text) {
  const q = plain(text.trim());
  if (!q) return [];
  const code = text.trim().toUpperCase();
  const rank = ([s, n]) => s === code ? 0 : s.startsWith(code) ? 1 : q.length > 1 && plain(n).includes(q) ? 2 : 9;
  return symbols.map(x => [rank(x), x]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1][0].length - b[1][0].length).slice(0, 6).map(x => x[1]);
}
function command() {
  const input = h('input', {type: 'text', 'aria-label': 'Tìm mã hoặc hỏi Claude', placeholder: master() ? 'Mã, hoặc hỏi Claude' : 'Tìm mã cổ phiếu', autocomplete: 'off', autocapitalize: 'off', enterkeyhint: 'go',
    oninput: () => list(), onfocus: () => list()});
  const done = () => { input.value = ''; input.blur(); closeFound(); };
  const ask = () => { const q = input.value.trim(); done(); if (q) askClaude(q, true); };
  const list = () => {
    closeFound();
    const q = input.value.trim();
    if (!q) return;
    const hits = search(q);
    found = h('div.found', null, hits.map(([s, n]) => h('button', {type: 'button', onclick: () => { done(); open({name: 'symbol', s}); }}, h('b', null, s.replace(/^G-/, '')), h('span', null, n))),
      master() ? h('button.ask', {type: 'button', onclick: ask}, icon('spark'), h('span', null, 'Hỏi Claude: ' + q)) : !hits.length && h('p.empty', null, 'Không có mã nào khớp.'));
    cmd.append(found);
  };
  cmd.replaceChildren(h('button.slash', {'aria-label': 'Về trang đầu', onclick: () => tab(roots()[0])}, '/'),
    h('form', {onsubmit: e => {
      e.preventDefault();
      const code = input.value.trim().toUpperCase(), hits = search(code);
      if (hits[0]?.[0] === code || hits.length && !master()) { done(); open({name: 'symbol', s: hits[0][0]}); } else if (master()) ask();
    }}, input),
    h('button.tool', {'aria-label': 'Đổi giao diện', 'aria-haspopup': 'dialog', onclick: themes}, icon('palette')));
}
document.addEventListener('click', e => { if (!cmd.contains(e.target)) closeFound(); });
const context = () => { const p = stack.at(-1); return !p ? '' : p.name === 'symbol' ? 'mã ' + p.s : p.name === 'client' || p.name === 'desk' ? 'danh mục id ' + p.id : p.name === 'chat' ? chatFrom : TABS[p.name]?.[1] || ''; };
function askClaude(q, send) { chatFrom = context(); stack = []; open({name: 'chat', draft: q, send, id: null}); }

/* ---------- thành phần chung ---------- */
const line = (q, extra) => h('button.line', {onclick: () => open({name: 'symbol', s: q.s})},
  h('span', null, h('b', null, q.label || q.s), h('small', null, extra ?? q.n)), h('span.p', null, nf(q.c)), h('span.p.' + tone(q.pct), null, pc(q.pct)));
function chartBox(symbol, name = symbol.replace(/^G-/, '')) {
  const box = h('div.plotbox'), first = '3M';
  const go = async span => {
    if (!box.firstChild) box.append(wait());
    try {
      const c = await api(`chart/${encodeURIComponent(symbol)}?span=${span}`);
      if (!c.labels.length) { box.replaceChildren(h('p.empty', null, 'Chưa có dữ liệu cho khung này.')); return; }
      const source = `DataPro, ${dmy(c.day)}`, days = {'1M': '1 tháng', '3M': '3 tháng', '6M': '6 tháng', '1Y': '1 năm'}[span];
      const move = (c.close.at(-1) / c.close[0] - 1) * 100;
      const ma = [{name: 'MA20', values: c.ma20}, {name: 'MA50', values: c.ma50}];
      box.replaceChildren(draw('chart', span === '1D' ? {type: 'line', title: `${name} trong phiên ${dmy(c.day)}`, source, labels: c.labels, series: [{name, values: c.close}]}
        : c.labels.length <= 70 ? {type: 'candle', title: `${name} ${pc(move)} trong ${days}`, source, labels: c.labels, ohlc: c.ohlc, series: ma}
        : {type: 'line', title: `${name} ${pc(move)} trong ${days}`, source, labels: c.labels, series: [{name, values: c.close}, ...ma]}));
    } catch (e) { box.replaceChildren(h('p.empty', null, e.message)); }
  };
  go(first);
  return h('div', null, chips(['1D', '1M', '3M', '6M', '1Y'].map(s => [s, s]), first, go, 'spans'), box);
}

/* ---------- Dashboard ---------- */
function squarify(items, W, H) { // Bruls, Huizing, van Wijk: chia ô sao cho gần vuông nhất
  const total = items.reduce((n, x) => n + x.size, 0), out = [];
  let rest = items.map(x => ({...x, a: x.size / total * W * H})), x = 0, y = 0, w = W, t = H;
  const worst = (row, side) => { const s = row.reduce((n, r) => n + r.a, 0); return Math.max(...row.map(r => Math.max(side * side * r.a / (s * s), s * s / (side * side * r.a)))); };
  while (rest.length) {
    const side = Math.min(w, t), row = [rest[0]];
    while (row.length < rest.length && worst([...row, rest[row.length]], side) <= worst(row, side)) row.push(rest[row.length]);
    const thick = row.reduce((n, r) => n + r.a, 0) / side;
    let at = 0;
    for (const r of row) {
      const len = r.a / thick;
      out.push(w <= t ? {...r, x: x + at, y, w: len, h: thick} : {...r, x, y: y + at, w: thick, h: len});
      at += len;
    }
    if (w <= t) { y += thick; t -= thick; } else { x += thick; w -= thick; }
    rest = rest.slice(row.length);
  }
  return out;
}
function heatmap(page, heat) {
  const box = h('div');
  const drawMap = name => {
    page.sector = name;
    const group = heat.find(g => g.name === name);
    const W = Math.min(innerWidth, 760) - 36, H = 330;
    const cells = squarify(group ? group.items.map(x => ({...x, label: x.s, size: x.cap})) : heat.slice(0, 13).map(g => ({...g, label: g.name, size: g.cap})), W, H);
    const cap = group ? 5 : 2.5; // mức đổi màu bão hoà, %
    box.replaceChildren(
      h('div.head', null, h('h2', null, group ? group.name : 'Bản đồ ngành'), group && h('button.link', {onclick: () => drawMap(null)}, 'Tất cả ngành')),
      h('p.note', null, group ? `Ngành ${pc(group.pct)}, ${group.up} mã tăng, ${group.down} mã giảm, giao dịch ${nf(group.val, 0)} tỷ. Chạm một mã để mở.` : 'Diện tích theo vốn hoá HOSE và HNX. Chạm một ngành để xem từng mã.'),
      h('div.map', null, cells.map((c, i) => h('button', {'aria-label': `${c.label} ${pc(c.pct)}`, onclick: () => group ? open({name: 'symbol', s: c.s}) : drawMap(c.name),
        style: `left:${c.x / W * 100}%;top:${c.y / H * 100}%;width:${c.w / W * 100}%;height:${c.h / H * 100}%;animation-delay:${i * 16}ms;background:color-mix(in oklab,var(${c.pct > 0 ? '--pos' : c.pct < 0 ? '--neg' : '--tc'}) ${Math.round(14 + Math.min(1, Math.abs(c.pct) / cap) * 44)}%,var(--bg))`},
        tile(c)))));
  };
  drawMap(page.sector || null);
  return box;
}
const tile = c => { // chữ nào không đủ chỗ thì bỏ hẳn, không cắt ngang
  const pct = c.w > 56 && c.h > 46, lines = Math.floor((c.h - 12 - (pct ? 17 : 0)) / 17);
  return c.w > 38 && lines > 0 && [h('b', {style: `-webkit-line-clamp:${lines}`}, c.label), pct && h('span', null, pc(c.pct))];
};
const MOVERS = [['value', 'Giao dịch'], ['up', 'Tăng'], ['down', 'Giảm'], ['foreign', 'Khối ngoại']];
function movers(page, o) {
  const list = h('div.lots');
  const fill = k => {
    page.mover = k;
    const f = o.foreign;
    if (k !== 'foreign') { list.replaceChildren(...o.movers[k].slice(0, 10).map(q => line(q, `${nf(q.val, 1)} tỷ`))); return; }
    const row = x => h('button.line', {onclick: () => open({name: 'symbol', s: x.sym})}, h('span', null, h('b', null, x.sym), h('small', null, x.sector || '')), h('span.p.' + tone(x.net), null, sign(x.net, 1) + ' tỷ'), h('span.p.' + tone(x.pct), null, pc(x.pct)));
    list.replaceChildren(h('p.note', null, `Phiên ${dmy(f.date)}. Ròng ${sign(f.net, 1)} tỷ, tính trên ${f.coverage} mã bản tin theo dõi, không phải toàn sàn.`), h('p.groupname', null, 'Mua ròng'), ...f.buy.map(row), h('p.groupname', null, 'Bán ròng'), ...f.sell.map(row));
  };
  const k = page.mover || 'value';
  fill(k);
  return [h('h2', null, 'Mã nổi bật'), chips(MOVERS, k, fill), list];
}
function dash(page) {
  page.idx ??= 'VNINDEX';
  const live = h('div');
  const render = o => {
    const parts = [...o.tape, ...o.world.flatMap(g => g.items.slice(0, 5))];
    const tape = () => parts.map(q => h('span', null, q.n, h('b', null, nf(q.c)), h('em.' + tone(q.pct), {style: 'font-style:normal'}, pc(q.pct))));
    const label = id => o.tape.find(q => q.s === id)?.n;
    const big = h('div'), hall = () => {
      const q = o.tape.find(x => x.s === page.idx) || o.tape[0];
      big.replaceChildren(h('div.idx', null, h('b', null, nf(q.c)), h('em.' + tone(q.chg), null, `${sign(q.chg)} (${pc(q.pct)})`)),
        h('div.facts', null, h('span', null, 'Cao ', h('b', null, nf(q.h))), h('span', null, 'Thấp ', h('b', null, nf(q.l))), q.val > 0 && h('span', null, 'GTGD ', h('b', null, nf(q.val, 0) + ' tỷ'))),
        h('p.note', {style: 'color:inherit;opacity:.8;margin-top:8px'}, o.live && h('i.live'), o.live ? `Đang giao dịch, cập nhật ${clock(o.at)}` : `Ngoài giờ giao dịch, số lúc ${clock(o.at)}`));
    };
    hall();
    if (!page.chart?.isConnected || page.chartOf !== page.idx) { page.chart ??= h('section'); if (page.chartOf !== page.idx) page.chart.replaceChildren(chartBox(page.idx, label(page.idx))); page.chartOf = page.idx; }
    const bars = (rows, title) => rows.length > 0 && draw('chart', {type: 'bar', title, unit: 'điểm', source: 'Ước tính từ vốn hoá HOSE, giá DataPro', labels: rows.map(x => x.s), series: [{name: 'Đóng góp', values: rows.map(x => x.pts)}]});
    const breadth = h('section', null, h('h2', null, 'Độ rộng thị trường'), Object.entries(o.breadth).map(([ex, b]) => {
      const n = b.up + b.flat + b.down || 1;
      return h('div.wide', null, h('b', null, ex), h('div.pile', {role: 'img', 'aria-label': `${b.up} tăng, ${b.flat} đứng, ${b.down} giảm`}, [['u', b.up], ['f', b.flat], ['d', b.down]].map(([c, v]) => h('i.' + c, {style: `width:${v / n * 100}%`}))),
        h('b', null, nf(b.val, 0) + ' tỷ'), h('small', null, h('span.up', null, b.up + ' tăng'), `, ${b.flat} đứng, `, h('span.down', null, b.down + ' giảm')));
    }));
    const pts = [...o.pull.slice(0, 5), ...o.drag.slice(0, 5).reverse()].filter(x => x.pts);
    page.look ??= h('section');
    if (!page.brief) { page.brief = h('div'); lastBrief(page.brief); }
    live.replaceChildren(h('div.tape', {'aria-hidden': 'true'}, h('div', null, tape(), tape())),
      h('div.hall', null, chips(o.tape.map(q => [q.s, q.n]), page.idx, id => { page.idx = id; hall(); page.chartOf = id; page.chart.replaceChildren(chartBox(id, label(id))); }, 'switch'), big), page.brief,
      page.chart, breadth, h('section', null, heatmap(page, o.heat)),
      h('section', null, h('h2', null, 'Mã tác động VN-Index'), bars(pts, 'Kéo lên và đè xuống mạnh nhất')),
      h('section', null, movers(page, o)), page.look,
      h('section', null, h('h2', null, 'Thế giới và hàng hoá'), o.world.map(g => [h('p.groupname', null, g.name), g.items.map(q => line({...q, label: q.n}, q.s.replace(/^G-/, '')))])));
    if (!live.isConnected) paint(live);
    clearTimeout(timer);
    if (o.live) timer = setTimeout(async function again() {
      if (!alive(page)) return;
      if (!document.hidden && !sheetEl) try { const next = await api('overview'); if (!alive(page)) return; const y = scrollY; view.classList.remove('enter'); page.data = next; render(next); scrollTo(0, y); return; } catch { /* lượt sau thử lại */ }
      timer = setTimeout(again, 30000);
    }, 30000);
  };
  load(page, 'overview', render);
  if (!page.look?.firstChild) api('outlook').then(b => { page.look ??= h('section'); page.look.replaceChildren(...outlook(b)); }).catch(() => {});
}
const outlook = b => !b.outlook ? [] : [h('h2', null, `Nhận định bản tin ${dmy(b.date)}`), h('p', null, b.outlook.text),
  h('div.levels', null, (b.outlook.levels || []).map(l => h('div', null, h('span', null, l[0].charAt(0) + l[0].slice(1).toLowerCase()), h('b', null, l[1])))),
  b.outlook.stock && h('p', {style: 'margin-top:12px'}, h('b', null, 'Cổ phiếu: '), b.outlook.stock), b.outlook.cash && h('p', {style: 'margin-top:8px'}, h('b', null, 'Tiền mặt: '), b.outlook.cash)].filter(Boolean);

/* ---------- một mã ---------- */
function symbolPage(page) {
  const s = page.s, name = s.replace(/^G-/, '');
  page.chart ??= h('section', null, chartBox(s));
  page.news ??= h('section');
  load(page, 'symbol/' + encodeURIComponent(s), d => {
    const q = d.quote, t = d.tech, stock = q.t === 'STOCK', st = [];
    const add = (label, value, note, tn) => value != null && st.push({label, value, ...(note && {note}), ...(tn && {tone: tn})});
    if (stock) { add('Vốn hoá', q.cap >= 1000 ? nf(q.cap / 1000, 1) + ' nghìn tỷ' : nf(q.cap, 0) + ' tỷ'); add('P/E', d.pe == null ? 'chưa có' : nf(d.pe, 1), d.ratioDate ? 'VNDIRECT' : ''); add('P/B', d.pb == null ? 'chưa có' : nf(d.pb), q.roe ? `ROE ${nf(q.roe, 1)}%` : ''); }
    if (t) {
      add('RSI 14', nf(t.rsi, 1), t.rsi < 30 ? 'quá bán' : t.rsi > 70 ? 'quá mua' : 'trung tính');
      add('Cao nhất ' + (t.sessions >= 250 ? '1 năm' : t.sessions + ' phiên'), nf(t.hi), `cách ${pc((q.c / t.hi - 1) * 100, 1)}`);
      add('Thấp nhất ' + (t.sessions >= 250 ? '1 năm' : t.sessions + ' phiên'), nf(t.lo), `cách ${pc((q.c / t.lo - 1) * 100, 1)}`);
    }
    const net = d.foreign?.values.filter(v => v != null).reduce((a, b) => a + b, 0);
    paint(backLink(), h('div.hall', null, h('div.head', null, h('h1', null, name), h('p', null, [q.ex !== 'GLOBE' && q.ex, d.sector].filter(Boolean).join(', '))), h('p', null, q.n),
        h('div.idx', null, h('b', null, nf(q.c)), h('em.' + tone(q.chg), null, `${sign(q.chg)} (${pc(q.pct)})`)),
        h('div.facts', null, h('span', null, 'Mở ', h('b', null, nf(q.o))), h('span', null, 'Cao ', h('b', null, nf(q.h))), h('span', null, 'Thấp ', h('b', null, nf(q.l))), q.val > 0 && h('span', null, 'GTGD ', h('b', null, nf(q.val, 1) + ' tỷ')))),
      page.chart,
      master() && h('div.pad.acts2', null, h('button.act', {onclick: () => askClaude(`Phân tích nhanh ${name}: xu hướng, vùng giá quan trọng, điểm sai và tin đáng chú ý.`, true)}, icon('spark'), 'Hỏi Claude về ' + name)),
      st.length > 0 && h('section', null, h('h2', null, 'Số chính'), draw('stats', st)),
      t && h('section', null, h('h2', null, 'Xu hướng'), h('div.levels', null, [['MA20', t.ma20], ['MA50', t.ma50], ['MA200', t.ma200]].filter(x => x[1]).map(([n, v]) => h('div', null, h('span', null, n), h('b', null, nf(v) + ' ', h('span.' + tone(q.c - v), null, `giá ${q.c >= v ? 'trên' : 'dưới'} ${nf(Math.abs(q.c / v - 1) * 100, 1)}%`)))),
        [['1 tuần', t.w], ['1 tháng', t.m], ['3 tháng', t.q]].map(([n, v]) => h('div', null, h('span', null, n), h('b.' + tone(v), null, pc(v, 1)))))),
      d.foreign && h('section', null, h('h2', null, 'Khối ngoại'), draw('chart', {type: 'column', title: `${net >= 0 ? 'Mua' : 'Bán'} ròng ${nf(Math.abs(net), 1)} tỷ trong 20 phiên`, unit: 'tỷ đồng', source: 'DataPro', labels: d.foreign.labels, series: [{name: 'Ròng', values: d.foreign.values}]})),
      d.held?.clients > 0 && h('section', null, h('h2', null, 'Khách đang giữ'), h('p', null, `${d.held.clients} khách, ${nf(d.held.qty, 0)} cổ phiếu, trị giá ${cash(d.held.value)}.`), h('button.link', {onclick: () => open({name: 'book', find: s})}, 'Xem danh sách khách')),
      d.signals?.length > 0 && h('section', null, h('h2', null, 'Khuyến nghị đã phát hành'), h('div.levels', null, d.signals.map(x => h('div', null, h('span', null, `${x.side === 'BUY' ? 'Mua' : 'Bán'}, ${dmy(x.publishedAt)}`), h('b', null, `${nf(x.entry)}, dừng ${nf(x.stop)}, chốt ${nf(x.target)}`))))),
      d.error && h('p.warn', null, d.error), page.news);
  });
  if (!page.news.firstChild) api('news').then(n => {
    const hit = n.items.filter(x => x.tickers.includes(s)).slice(0, 6);
    if (hit.length) page.news.replaceChildren(h('h2', null, 'Tin 48 giờ qua'), h('div', {style: 'margin:0 -18px'}, hit.map(newsItem)));
  }).catch(() => {});
}

/* ---------- News ---------- */
const newsItem = n => h('div.item', null, h('button.t', {onclick: () => openOut(n.url)}, n.title), n.summary && h('p', null, n.summary),
  h('div.meta', null, h('span', null, `${n.site || n.source}, ${ago(n.at || n.time)}`), (n.tickers || []).slice(0, 4).map(s => h('button.tick1', {onclick: () => open({name: 'symbol', s})}, s))));
function news(page) {
  page.sub ??= 'wire';
  const body = h('div');
  const go = k => { page.sub = k; body.replaceChildren(wait()); ({wire, brief: briefList, daily, calendar})[k](page, body).then(() => settle(page)).catch(e => fail(page, e, body)); };
  paint(h('div.subs', null, chips([['wire', 'Tin mới'], ['brief', 'Bản tin'], ['daily', 'Tổng hợp báo'], ['calendar', 'Lịch kinh tế']], page.sub, go)), body);
  go(page.sub);
}
const NEWS_EVERY = 60000;
async function wire(page, body) {
  clearTimeout(timer);
  let d = await api('news'), known = new Set(d.items.map(n => n.url)), waiting = null, fresh = new Set();
  page.kind ??= 'Tất cả'; page.q ??= ''; page.more ??= 40;
  const list = h('div'), note = h('p.note', {'aria-live': 'polite'}), pill = h('button.fresh', {hidden: true, onclick: () => { take(waiting); scrollTo({top: 0, behavior: 'smooth'}); }});
  const kinds = h('select', {'aria-label': 'Loại tin', onchange: e => { page.kind = e.target.value; fill(); }});
  const here = () => alive(page) && page.sub === 'wire' && list.isConnected;
  const fill = () => {
    const q = plain(page.q.trim()), code = page.q.trim().toUpperCase();
    const rows = d.items.filter(n => (page.kind === 'Tất cả' || n.kind === page.kind) && (!q || n.tickers.includes(code) || plain(n.title + ' ' + n.summary).includes(q)));
    list.replaceChildren(...(rows.length ? rows.slice(0, page.more).map(n => { const el = newsItem(n); el.classList.toggle('new', fresh.has(n.url)); return el; }) : [h('p.empty', null, 'Không có tin nào khớp trong 48 giờ qua.')]),
      ...(rows.length > page.more ? [h('button.link.pad', {onclick: () => { page.more += 40; fill(); }}, `Xem thêm, còn ${rows.length - page.more} tin`)] : []));
  };
  const status = trouble => note.replaceChildren(h('span.beat', {'aria-hidden': 'true'}), trouble || `Tự cập nhật mỗi phút, lần cuối ${clock(d.at)}. ${d.items.length} tin trong 48 giờ.${d.failed.length ? ' Chưa đọc được: ' + d.failed.join(', ') + '.' : ''}`);
  const take = got => { // nhận tin mới vào danh sách
    fresh = new Set(got.items.filter(n => !known.has(n.url)).map(n => n.url));
    d = got; waiting = null; pill.hidden = true; known = new Set(d.items.map(n => n.url));
    kinds.replaceChildren(...['Tất cả', ...new Set(d.items.map(n => n.kind))].map(k => h('option', null, k))); kinds.value = page.kind;
    status(); fill();
  };
  const again = () => { clearTimeout(timer); timer = setTimeout(tick, NEWS_EVERY); };
  async function tick() {
    if (!here()) return;
    if (!document.hidden) try {
      const got = await api('news');
      if (!here()) return;
      const more = got.items.filter(n => !known.has(n.url)).length;
      if (!more) { d.at = got.at; d.failed = got.failed; status(); }
      else if (scrollY < 160) take(got); // đang đọc giữa chừng thì không đẩy chữ đi, chỉ báo có tin
      else { waiting = got; pill.textContent = `${more} tin mới`; pill.hidden = false; }
    } catch (e) { if (here()) status('Chưa cập nhật được, sẽ thử lại sau một phút. ' + e.message); }
    if (here()) again();
  }
  page.wake = () => { if (here()) tick(); };
  body.replaceChildren(pill, h('div.pad', null, h('div.sorter', null, h('input', {type: 'search', placeholder: 'Tìm tin hoặc mã', 'aria-label': 'Tìm trong tin', value: page.q, oninput: e => { page.q = e.target.value; fill(); }}), kinds), note), list);
  take(d); again();
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) stack.at(-1)?.wake?.(); }); // mở lại Telegram thì lấy tin ngay
async function daily(page, body) {
  clearTimeout(timer);
  const b = await api('bulletin' + (page.day ? '?day=' + page.day : ''));
  const pick = h('select', {'aria-label': 'Ngày bản tin', onchange: e => { page.day = e.target.value; body.replaceChildren(wait()); daily(page, body).catch(x => fail(page, x, body)); }}, b.days.map(d => h('option', {value: d}, dmy(d))));
  pick.value = b.date;
  const NAMES = {market: 'Thị trường', vietnam: 'Việt Nam', corporate: 'Doanh nghiệp', sector: 'Ngành', world: 'Thế giới'};
  body.replaceChildren(h('div.pad', null, h('div.sorter', null, pick, h('button.act.alt', {onclick: () => open({name: 'paper', day: b.date})}, icon('doc'), 'Bản đầy đủ'))),
    h('section', null, outlook(b)),
    b.table?.length > 0 && h('section', null, h('h2', null, 'Thị trường quốc tế'), h('div.levels', null, b.table.map(x => h('div', null, h('span', null, x.code), h('b', null, x.price + ' ', h('span', null, x.d)))))),
    b.view && h('section', null, h('h2', null, 'Góc nhìn báo chí'), h('button.link', {onclick: () => openOut(b.view.url)}, b.view.title), h('p.soft', null, b.view.sapo), h('p.note', null, b.view.source)),
    ...Object.entries(NAMES).filter(([k]) => b.news?.[k]?.length).map(([k, n]) => h('section', null, h('h2', null, n), h('div', {style: 'margin:0 -18px'}, b.news[k].slice(0, 6).map(newsItem)))));
}
async function calendar(page, body) {
  const b = await api('bulletin'), ev = b.calendar?.events || [];
  body.replaceChildren(h('div.pad', null, h('p.note', {style: 'margin-top:12px'}, `Theo bản tin ${dmy(b.date)}. Nguồn: ${b.calendar?.source || 'chưa có'}.`)),
    ev.length ? h('div', null, ev.map(e => h('div.item', null, h('b', null, `${e.countryVi || e.country}: ${e.eventVi || e.event}`), h('p', null, e.explain),
      h('div.meta', null, h('span', null, clock(e.when)), h('span', null, 'Dự báo ' + (e.forecast || 'chưa có')), h('span', null, 'Kỳ trước ' + (e.previous || 'chưa có')), e.actual && h('b', null, 'Thực tế ' + e.actual))))) : h('p.empty', null, 'Bản tin không ghi sự kiện nào.'));
}
async function paper(page) {
  paint(backLink(), wait());
  try {
    const {html} = await api(`bulletin/${page.day}/html`);
    if (alive(page)) paint(backLink(), h('iframe.paper', {sandbox: '', title: 'Bản tin ' + dmy(page.day), srcdoc: html}));
  } catch (e) { fail(page, e); }
}

/* ---------- bản tin sáng, trưa, chiều ---------- */
const BRIEF_ICON = {morning: 'sun', noon: 'clock', close: 'moon'};
const briefRow = b => h('button.brief', {onclick: () => open({name: 'brief', id: b.id})}, pic(ART.icon(BRIEF_ICON[b.kind]), 'tile.mini'),
  h('span', null, h('b', null, `${b.title} ${dmy(b.day)}`), h('small', null, b.lead)));
async function briefList(page, body) {
  clearTimeout(timer);
  const list = await api('briefs');
  const remake = async kind => { await api(`briefs/${kind}/make`, {}); sheet('Đang làm bản tin', h('div.in', null, h('p', null, 'Mất khoảng một phút. Xong thì bản mới tự hiện ở đây.'))); };
  body.replaceChildren(h('div.pad', null, h('p.note', {style: 'margin-top:12px'}, master() ? 'Tự động các ngày giao dịch: sáng 08:20, trưa 11:35, chiều 15:10. Bản sáng và phần về khách chỉ mình anh thấy.' : 'Có sau mỗi buổi giao dịch: trưa khoảng 11:40, chiều khoảng 15:15.')),
    list.length ? h('div', null, list.map(briefRow)) : h('p.empty', null, 'Chưa có bản tin nào.'),
    master() && h('div.pad.acts2', null, [['morning', 'Làm lại bản sáng'], ['noon', 'Làm lại bản trưa'], ['close', 'Làm lại bản chiều']].map(([k, n]) => h('button.act.alt', {onclick: () => remake(k).catch(e => sheet('Chưa làm được', h('div.in', null, h('p', null, e.message))))}, n))));
}
const linksOf = n => h('div.meta', null, n.links.map(l => h('button.tick1', {onclick: () => openOut(l.url)}, l.site)), n.tickers.map(s => h('button.tick1', {onclick: () => open({name: 'symbol', s})}, s)));
const BLOCKS = {
  text: b => [h('h2', null, b.title), h('ul.says', null, b.items.map(t => h('li', null, t)))],
  stats: b => draw('stats', b.items),
  chart: b => draw('chart', b.data),
  news: b => [h('h2', null, b.title), ...[...new Set(b.items.map(n => n.topic))].map(topic => [h('p.groupname', null, topic), h('div.wide0', null, b.items.filter(n => n.topic === topic).map(n =>
    h('div.item', null, h('b', null, n.title), n.text && h('p.full', null, n.text), n.why && h('p.full.why', null, n.why), linksOf(n))))])],
  events: b => [h('h2', null, b.title), h('div.levels', null, b.items.map(e => h('div', null, h('span', null, `${e.at.slice(11, 16)} ${e.title}`), h('b', null, e.note))))],
  calls: b => [h('h2', null, b.title), b.items.length ? h('div.wide0', null, b.items.map((c, i) => h('div.item', null,
    h('button.who', {onclick: () => open({name: 'client', id: c.id})}, h('b', null, `${i + 1}. ${c.name}`), h('small', null, `${c.owner ? '…' + c.owner + ', ' : ''}${cash(c.value)}${c.pnl == null ? '' : `, lãi lỗ ${pc(c.pnl, 1)}`}`)),
    h('ul.why1', null, c.why.map(w => h('li', null, w))), c.say && h('div.script', null, h('p', null, c.say), c.ask && h('p', null, h('b', null, 'Hỏi: '), c.ask))))) : h('p.note', null, 'Hôm nay không có khách nào cần gọi gấp.')],
  held: b => b.items.length > 0 && [h('h2', null, b.title), h('div.wide0', null, b.items.map(x => h('div.item', null, h('button.who', {onclick: () => open({name: 'symbol', s: x.s})}, h('b', null, x.s, ' ', h('span.' + tone(x.pct), null, x.pct == null ? '' : pc(x.pct))), h('small', null, x.clients + ' khách đang giữ')),
    x.news.map(n => h('button.src', {onclick: () => openOut(n.url)}, n.title, h('small', null, ` ${n.site}, ${ago(n.at)}`))))))],
  moves: b => b.items.length > 0 && [h('h2', null, b.title), h('div.lots', null, b.items.map(x => h('button.line', {onclick: () => open({name: 'book', find: x.s})}, h('span', null, h('b', null, x.s)), h('span', null, x.clients + ' khách'), h('span.p.' + tone(x.pct), null, pc(x.pct)))))],
  near: b => [h('h2', null, b.title), b.items.length ? h('div.levels', null, b.items.map(x => h('div', null, h('span', null, `${x.side === 'BUY' ? 'Mua' : 'Bán'} ${x.s}, giá ${nf(x.price)}`), h('b', null, `còn ${nf(Math.abs(x.gap), 1)}% tới ${x.mark} ${nf(x.level)}`)))) : h('p.note', null, 'Không có khuyến nghị nào cách dừng lỗ, mục tiêu hay giá vào dưới 3%.')]};
function brief(page) {
  load(page, 'briefs/' + encodeURIComponent(page.id), b => {
    const show1 = x => { const got = BLOCKS[x.t]?.(x); return got && h('section', null, got); };
    paint(backLink(), h('div.hall', null, h('h1', null, `${b.title} ${dmy(b.day)}`), h('p.note', {style: 'color:inherit;opacity:.85;margin:4px 0 10px'}, `Số liệu lúc ${clock(b.at)}`), h('p.lead', null, b.lead)),
      b.trouble?.length > 0 && h('p.warn', null, b.trouble.join('. ') + '.'),
      b.kind === 'morning' ? [b.private?.map(show1), b.blocks.map(show1)] : [b.blocks.map(show1), b.private?.length > 0 && h('p.note.pad.only', null, 'Từ đây trở xuống chỉ mình anh thấy'), b.private?.map(show1)],
      h('p.note.pad', {style: 'margin-top:18px'}, 'Số lấy từ DataPro, tin từ các báo có ghi nguồn. Thông tin để tham khảo, không phải khuyến nghị mua bán.'));
  });
}
async function lastBrief(box) { try { const [b] = await api('briefs'); if (b) box.replaceChildren(briefRow(b)); } catch { /* không có thì thôi */ } }

/* ---------- IPS: bảng hỏi và hồ sơ rủi ro ---------- */
const LEVELS = ['Thận trọng', 'Ổn định', 'Cân bằng', 'Tăng trưởng', 'Mạo hiểm'];
/* Mỗi màn hình một câu; chạm đáp án là sang câu sau. Đóng giữa chừng thì lần sau mở app hiện lại. */
async function ipsForm(pid, name, done) {
  const form = await api('ips-form'), said = {}, total = form.questions.length;
  const bar = h('i'), step = h('p.note', {'aria-live': 'polite'}), body = h('div.in.ask1');
  const el = sheet('Hồ sơ khẩu vị đầu tư (IPS)', h('div.in', {style: 'padding-bottom:0;overflow:visible'}, h('div.progress', null, bar), step), body);
  const go = i => {
    bar.style.width = Math.max(0, i) / total * 100 + '%'; body.scrollTop = 0;
    step.textContent = i < 0 ? name : i < total ? `Câu ${i + 1} trên ${total}` : 'Bước cuối';
    if (i < 0) {
      body.replaceChildren(h('p', null, `${total} câu hỏi ngắn, khoảng 2 phút, giúp chuyên viên hiểu mục tiêu và mức rủi ro phù hợp với anh/chị. App sẽ dựa vào đó để báo sớm khi danh mục vượt mức anh/chị chấp nhận.`),
        h('div.acts2', null, h('button.act', {onclick: () => go(0)}, 'Bắt đầu'), h('button.act.alt', {onclick: () => el.close()}, 'Để sau')));
    } else if (i < total) {
      const q = form.questions[i];
      body.replaceChildren(h('h3', {tabindex: -1}, q.text), h('div.answers', {role: 'radiogroup', 'aria-label': q.text}, q.options.map(([code, label]) => h('button', {role: 'radio', 'aria-checked': String(said[q.id] === code), onclick: e => {
        said[q.id] = code; for (const b of e.currentTarget.parentNode.children) b.setAttribute('aria-checked', String(b === e.currentTarget)); setTimeout(() => go(i + 1), 160); }}, label))),
        h('button.link', {onclick: () => go(i - 1)}, 'Câu trước'));
    } else {
      const error = h('p.error', {role: 'alert', hidden: true}), agree = h('input', {type: 'checkbox', checked: said.confirm === true, onchange: e => { said.confirm = e.target.checked; }});
      const send = h('button.act', {onclick: async () => {
        error.hidden = true; send.disabled = true;
        try { await api('ips/' + encodeURIComponent(pid), {answers: said}); me.noIps = me.noIps?.filter(x => x !== pid); el.close(); done(); }
        catch (e) { error.textContent = e.message; error.hidden = false; send.disabled = false; }
      }}, 'Gửi');
      body.replaceChildren(...form.texts.map(t => h('label.field', null, h('span', null, t.text), h(t.id === 'constraints' ? 'textarea' : 'input', {maxlength: t.max, rows: 2, oninput: e => { said[t.id] = e.target.value; }}, t.id === 'constraints' ? said[t.id] || '' : null))),
        h('label.tick0', null, agree, h('span', null, 'Tôi xác nhận các câu trả lời đúng với tình hình tài chính và mong muốn của tôi.')), error, h('div.acts2', null, send, h('button.act.alt', {onclick: () => go(total - 1)}, 'Câu trước')));
      for (const [k, t] of form.texts.entries()) if (said[t.id]) body.querySelectorAll('.field')[k].lastChild.value = said[t.id];
    }
  };
  go(-1);
}
const alertRow = a => h('div.item.alert', {class: 'item alert ' + a.level}, h('b', null, a.title), h('p.full', null, a.detail), h('div.meta', null, h('span', null, {HIGH: 'Mức cao', MEDIUM: 'Mức vừa', LOW: 'Nhắc nhở'}[a.level]), a.symbol && h('button.tick1', {onclick: () => open({name: 'symbol', s: a.symbol})}, a.symbol)));
/* Hồ sơ một khách: khẩu vị, danh mục so với hạn mức, cảnh báo, tài sản và tin liên quan */
function ips(page) {
  const more = h('div');
  load(page, 'ips/' + encodeURIComponent(page.id), d => {
    if (!d.filled) {
      paint(backLink(), h('div.hall', null, h('h1', null, d.name), h('p.note', {style: 'color:inherit;opacity:.85;margin-top:6px'}, 'Chưa có hồ sơ khẩu vị đầu tư')),
        h('section', null, h('p', null, master() ? 'Khách này chưa trả lời IPS. Khi khách mở app, bảng hỏi tự hiện. Anh cũng có thể điền thay sau khi trao đổi với khách.' : 'Anh/chị trả lời 12 câu ngắn để có hồ sơ rủi ro và cảnh báo riêng cho danh mục.'),
          h('div.acts2', null, h('button.act', {onclick: () => ipsForm(page.id, d.name, () => show(page))}, icon('clip'), master() ? 'Điền thay khách' : 'Trả lời ngay'))));
      return;
    }
    const known = d.rules.filter(r => r.now != null), good = known.filter(r => !r.level).length, high = d.alerts.filter(a => a.level === 'HIGH').length;
    const meter = r => { const over = r.least ? r.now < r.limit : r.now > r.limit, top = Math.max(r.now, r.limit) * 1.15 || 1, digits = r.unit === '' ? 2 : r.unit === '%' ? 1 : 0;
      return h('div.rule' + (r.level ? '.' + r.level : ''), null, h('span', null, r.name, r.what && h('small', null, ' ' + r.what)), h('b', null, r.now == null ? 'chưa đủ dữ liệu' : `${nf(r.now, digits)}${r.unit}`),
        r.now != null && h('div.track', {role: 'img', 'aria-label': `${r.name}: ${nf(r.now, digits)}${r.unit}, hạn mức ${nf(r.limit, r.unit === '' ? 2 : 0)}${r.unit}`}, h('i', {style: `width:${r.now / top * 100}%`}), h('em', {style: `left:${r.limit / top * 100}%`})),
        h('small', null, `${r.least ? 'Cần từ' : 'Tối đa'} ${nf(r.limit, r.unit === '' ? 2 : 0)}${r.unit}${over ? ', đang vượt' : ''}`)); };
    const two = (name, v) => h('div.rule', null, h('span', null, name), h('b', null, nf(v, 1) + '/5'), h('div.track', null, h('i', {style: `width:${v / 5 * 100}%`})));
    paint(backLink(), h('div.hall', null, h('h1', null, d.name), h('p.note', {style: 'color:inherit;opacity:.85;margin-top:4px'}, `Hồ sơ rủi ro, trả lời ngày ${dmy(d.at)}`),
        h('div.grade', null, h('b', null, d.profile), h('span', null, `mức ${d.level} trên 5`)), h('div.scale5', {role: 'img', 'aria-label': `Mức rủi ro ${d.level} trên 5`}, LEVELS.map((n, i) => h('i', {class: i < d.level ? 'on' : null}))), h('div.ends', null, h('span', null, 'Thận trọng'), h('span', null, 'Mạo hiểm')),
        h('div.duo', null, h('div', null, 'Trong hạn mức', h('b', null, `${good}/${known.length} tiêu chí`)), h('div', null, 'Cảnh báo', h('b', {class: high ? 'down' : null}, d.alerts.length ? `${d.alerts.length}${high ? `, ${high} mức cao` : ''}` : 'Không có')))),
      h('section', null, h('h2', null, master() ? 'Cảnh báo của khách' : 'Cảnh báo của anh/chị'), d.alerts.length ? h('div.wide0', null, d.alerts.map(alertRow)) : h('p.note', null, 'Danh mục đang nằm trong mọi hạn mức.')),
      h('section', null, h('h2', null, 'Danh mục so với hạn mức'), d.rules.map(meter)),
      h('section', null, h('h2', null, 'Khẩu vị rủi ro'), two('Khả năng chịu rủi ro', d.ability), two('Thái độ với rủi ro', d.willingness), h('p.note', null, 'Mức hồ sơ nghiêng về con số thận trọng hơn trong hai số này.')),
      h('section', null, h('h2', null, 'Mục tiêu và ràng buộc'), h('div.levels', null, d.facts.map(([k, v]) => h('div', null, h('span', null, k), h('b', null, v))))),
      d.notes?.length > 0 && h('section', null, h('h2', null, 'Lưu ý khi tư vấn'), h('ul.says', null, d.notes.map(t => h('li', null, t))), h('p.note', null, 'Mục này khách không thấy.')),
      more, h('section', null, h('details', null, h('summary', null, 'Xem lại các câu trả lời'), h('div.levels', null, d.said.map(([k, v]) => h('div', null, h('span', null, k), h('b', null, v)))))),
      h('div.pad.acts2', null, master() ? [h('button.act', {onclick: () => askClaude(`Đọc hồ sơ IPS và danh mục id ${page.id}: danh mục lệch khẩu vị ở đâu, nên trao đổi gì với khách trước?`, true)}, icon('spark'), 'Hỏi Claude'), h('button.act.alt', {onclick: () => ipsForm(page.id, d.name, () => show(page))}, 'Cập nhật IPS')]
        : h('p.note', null, 'Muốn sửa câu trả lời, anh/chị nhắn chuyên viên tư vấn.')));
    if (!more.firstChild) Promise.all([api('portfolio/' + encodeURIComponent(page.id)), api('news').catch(() => ({items: []}))]).then(([p, n]) => {
      if (!alive(page)) return;
      const held = new Set(p.items.map(x => x.s)), hit = n.items.filter(x => x.tickers.some(s => held.has(s))).slice(0, 5);
      more.replaceChildren(...[h('section', null, h('div.head', null, h('h2', null, 'Tài sản'), h('button.link', {onclick: () => stack.at(-2)?.id === page.id ? back() : open({name: 'client', id: page.id})}, 'Xem danh mục')),
        draw('stats', [{label: 'Giá trị', value: cash(p.total.value)}, {label: 'Lãi lỗ tạm tính', value: p.total.pnlPct == null ? 'chưa có' : pc(p.total.pnlPct, 1), tone: tone(p.total.pnl)}, {label: 'Số mã', value: String(p.items.length)}, ...(p.history?.risk?.sharpe == null ? [] : [{label: 'Sharpe', value: nf(p.history.risk.sharpe)}])]),
        p.items.length > 0 && draw('chart', {type: 'bar', title: 'Mã chiếm tỷ trọng lớn nhất', unit: '% danh mục', source: 'Sổ Portfolio Fincept, giá DataPro', labels: p.items.slice(0, 6).map(x => x.s), series: [{name: 'Tỷ trọng', values: p.items.slice(0, 6).map(x => +x.weight.toFixed(1))}]})),
        hit.length > 0 && h('section', null, h('h2', null, 'Tin về mã đang giữ'), h('div.wide0', null, hit.map(newsItem)))].filter(Boolean));
    }).catch(() => {});
  });
}
/* hàng đợi cảnh báo của mọi khách: chỉ chủ app */
function ipsQueue(page) {
  load(page, 'ips-queue', d => {
    page.find ??= '';
    const n = d.people.reduce((a, p) => a + p.alerts.length, 0), list = h('div.lots');
    const fill = () => { const q = plain(page.find.trim()); list.replaceChildren(...d.missing.filter(p => !q || plain(p.name + ' ' + p.owner).includes(q)).slice(0, 30).map(p => h('button.line.two', {onclick: () => open({name: 'ips', id: p.id})}, h('span', null, h('b', null, p.name), h('small', null, p.owner.slice(-4))), h('span', null, 'Chưa điền')))); };
    paint(backLink(), h('div.hall', null, h('h1', null, 'Hồ sơ rủi ro IPS'), h('div.duo', null, h('div', null, 'Đã có hồ sơ', h('b', null, `${d.people.length}/${d.clients} khách`)), h('div', null, 'Cảnh báo đang chờ', h('b', null, String(n))))),
      h('section', null, h('h2', null, 'Hàng đợi cảnh báo'), n ? null : h('p.note', null, 'Chưa có cảnh báo nào.')),
      d.people.map(p => h('div', null, h('button.line.two', {onclick: () => open({name: 'ips', id: p.id})}, h('span', null, h('b', null, p.name), h('small', null, `${p.owner.slice(-4)}, ${p.profile}, trả lời ${dmy(p.at)}`)), h('span', {class: p.alerts.some(a => a.level === 'HIGH') ? 'down' : null}, p.alerts.length ? p.alerts.length + ' cảnh báo' : 'Trong hạn mức')), p.alerts.slice(0, 3).map(alertRow))),
      h('section', null, h('h2', null, `${d.missing.length} khách chưa có IPS`), h('div.sorter', null, h('input', {type: 'search', placeholder: 'Tên hoặc số tài khoản', 'aria-label': 'Tìm khách', value: page.find, oninput: e => { page.find = e.target.value; fill(); }})), list));
    fill();
  });
}

/* ---------- Portfolio ---------- */
const eye = page => h('button.tool', {'aria-label': hidden() ? 'Hiện số tiền' : 'Ẩn số tiền', onclick: () => { memory.set('ft.hide', hidden() ? '' : '1'); const y = scrollY; view.classList.remove('enter'); page.redraw(); scrollTo(0, y); }}, icon(hidden() ? 'off' : 'on'));
const totals = (page, t, title, sub) => h('div.hall', null, h('div.head', null, title, eye(page)), sub && h('p.note', {style: 'color:inherit;opacity:.85;margin-bottom:8px'}, sub), h('div.money', null, cash(t.value)),
  h('div.duo', null, h('div', null, 'Hôm nay', h('b.' + tone(t.day), null, cash(t.day, true)), h('span.' + tone(t.day), null, pc(t.dayPct))),
    h('div', null, 'Lãi lỗ tạm tính', h('b.' + tone(t.pnl), null, cash(t.pnl, true)), h('span.' + tone(t.pnl), null, t.pnlPct == null ? '' : pc(t.pnlPct, 1)))));
const SORTS = [['value', 'Giá trị'], ['day', 'Hôm nay'], ['pnlPct', 'Lỗ nhiều'], ['name', 'Tên']];
function book(page) {
  page.find ??= ''; page.sort ??= 'value';
  const render = d => {
    page.redraw = () => render(page.data);
    const list = h('div.lots'), count = h('p.note', {'aria-live': 'polite'});
    const fill = () => {
      const q = plain(page.find.trim()), code = page.find.trim().toUpperCase();
      const rows = d.people.filter(p => p.n && (!q || plain(p.name + ' ' + p.owner).includes(q) || p.symbols.includes(code)));
      if (page.sort !== 'value') rows.sort((a, b) => page.sort === 'name' ? a.name.localeCompare(b.name, 'vi') : page.sort === 'day' ? a.day - b.day : (a.pnlPct ?? 1e9) - (b.pnlPct ?? 1e9));
      count.textContent = `${rows.length} khách`;
      list.replaceChildren(...rows.map(p => h('button.line', {onclick: () => open({name: 'client', id: p.id})}, h('span', null, h('b', null, p.name), h('small', null, `${p.owner ? p.owner.slice(-4) + ', ' : ''}${p.symbols.slice(0, 3).join(' ')}${p.n > 3 ? ' +' + (p.n - 3) : ''}`)),
        h('span.p', null, cash(p.value)), h('span.p.' + tone(p.pnl), null, p.pnlPct == null ? '' : pc(p.pnlPct, 1)))));
    };
    const sort = h('select', {'aria-label': 'Xếp theo', onchange: e => { page.sort = e.target.value; fill(); }}, SORTS.map(([v, n]) => h('option', {value: v}, n)));
    sort.value = page.sort;
    const sec = d.sectors.slice(0, 8);
    paint(totals(page, d.total, h('h1', null, 'Portfolio'), `${d.total.clients} khách đang có cổ phiếu, sổ ngày ${dmy(d.bookDate)}, giá ${clock(d.at)}`),
      h('div.pad.acts2', null, h('button.act' + (me.pending ? '' : '.alt'), {onclick: () => open({name: 'access'})}, icon('user'), me.pending ? `Duyệt ${me.pending} khách đang chờ` : 'Quyền xem'),
        h('button.act.alt', {onclick: () => askClaude('Tổng quan sổ khách: rủi ro tập trung, mã nào nhiều khách lỗ nặng, và 5 khách cần chăm sóc trước.', true)}, icon('spark'), 'Hỏi Claude'),
        h('button.act.alt', {onclick: () => open({name: 'ipsQueue'})}, icon('shield'), 'IPS và cảnh báo')),
      quality(d),
      !page.find && [h('section', null, h('h2', null, 'Phân bổ theo ngành'), draw('chart', {type: 'bar', title: `${sec[0]?.name} chiếm ${nf(sec[0]?.value / d.total.value * 100, 0)}% giá trị`, unit: '% giá trị', source: 'Sổ Portfolio Fincept, giá DataPro', labels: sec.map(x => x.name), series: [{name: 'Tỷ trọng', values: sec.map(x => +(x.value / d.total.value * 100).toFixed(1))}]})),
        h('section', null, h('h2', null, 'Mã giữ nhiều nhất'), h('div.lots', null, d.symbols.slice(0, 6).map(x => h('button.line', {onclick: () => open({name: 'symbol', s: x.s})}, h('span', null, h('b', null, x.s), h('small', null, x.clients + ' khách')), h('span.p', null, cash(x.value)), h('span.p.' + tone(x.pct), null, x.pct == null ? '' : pc(x.pct))))))],
      h('section', null, h('h2', null, 'Khách hàng'), h('div.sorter', null, h('input', {type: 'search', placeholder: 'Tên, số tài khoản hoặc mã', 'aria-label': 'Tìm khách', value: page.find, oninput: e => { page.find = e.target.value; fill(); }}), sort), count, list));
    fill();
  };
  load(page, 'portfolios', render);
}
const quality = d => (d.fixed.length > 0 || d.unpriced.length > 0 || d.free.length > 0 || d.odd > 0) && h('div.warn', null, h('b', null, 'Cần đọc lãi lỗ thận trọng. '),
  [d.odd > 0 && `${d.odd} vị thế có giá vốn cao hơn 3 lần giá hiện tại, có thể do chia tách chưa điều chỉnh.`, d.fixed.length > 0 && `Đã quy đơn vị giá vốn của ${d.fixed.join(', ')}.`,
    d.unpriced.length > 0 && `Không còn giá nên tính bằng 0, như website: ${d.unpriced.join(', ')}.`,
    d.free.length > 0 && `Sổ chưa có giá vốn nên cả giá trị đang tính là lãi, như website: ${d.free.join(', ')}.`].filter(Boolean).join(' '));
function client(page) {
  const render = d => {
    page.redraw = () => render(page.data);
    const his = d.history, sec = d.sectors.slice(0, 5);
    if (d.sectors.length > 5) sec[4] = {name: 'Ngành khác', weight: d.sectors.slice(4).reduce((n, x) => n + x.weight, 0)};
    paint(master() && backLink(), page.picker, totals(page, d.total, h('h1', null, d.name), `${d.owner ? `Tài khoản ${d.owner}, sổ` : 'Sổ'} ngày ${dmy(d.bookDate)}, giá ${clock(d.at)}`),
      master() && h('div.pad.acts2', null, h('button.act', {onclick: () => askClaude(`Soát nhanh danh mục id ${d.id}: rủi ro lớn nhất, vị thế cần xử lý trước và lý do.`, true)}, icon('spark'), 'Hỏi Claude'), h('button.act.alt', {onclick: () => invite(d)}, icon('link'), 'Mời khách xem')),
      h('div.pad.acts2', null, h('button.act' + (master() ? '.alt' : ''), {onclick: () => me.noIps?.includes(d.id) ? ipsForm(d.id, d.name, () => open({name: 'ips', id: d.id})) : open({name: 'ips', id: d.id})}, icon('shield'), me.noIps?.includes(d.id) ? 'Trả lời IPS (2 phút)' : 'Hồ sơ rủi ro IPS')),
      d.items.length > 0 && tools(d.id), quality(d),
      d.items.length ? h('section', null, h('h2', null, `${d.items.length} mã đang giữ`), h('div.lots', null, d.items.map(x => h('button.line', {disabled: !x.price, onclick: () => open({name: 'symbol', s: x.s})},
        h('span', null, h('b', null, x.s), h('small', null, `${hidden() ? '••••' : nf(x.qty, 0)} cp, vốn ${x.cost ? nf(x.cost) : 'chưa có'}`), h('small', null, `tỷ trọng ${nf(x.weight, 1)}%`)),
        h('span', null, h('b', null, x.price ? cash(x.value) : 'chưa có giá'), h('small', null, x.price ? `giá ${nf(x.price)}` : '')), h('span.p.' + tone(x.pnl), null, x.cost > 0 && [pc((x.pnl / (x.value - x.pnl)) * 100, 1)]))))) : h('p.empty', null, 'Danh mục này chưa có cổ phiếu.'),
      sec.length > 1 && h('section', null, h('h2', null, 'Phân bổ ngành'), draw('chart', {type: 'split', title: `${sec[0].name} chiếm ${nf(sec[0].weight, 0)}%`, unit: '%', source: 'Sổ Portfolio Fincept, giá DataPro', labels: sec.map(x => x.name), series: [{name: 'Tỷ trọng', values: sec.map(x => +x.weight.toFixed(1))}]})),
      his && h('section', null, h('h2', null, 'So với VN-Index'), draw('chart', {type: 'line', title: `Danh mục ${pc(his.book.at(-1) - 100, 1)}, VN-Index ${pc(his.index.at(-1) - 100, 1)}`, unit: 'gốc 100', source: 'DataPro', labels: his.labels, series: [{name: 'Danh mục', values: his.book}, {name: 'VN-Index', values: his.index}]}),
        h('p.note', null, 'Giả định giữ nguyên số cổ phiếu hiện tại trong cả kỳ, không phải lợi suất thật của tài khoản.' + (his.short.length ? ` Bỏ qua vì thiếu lịch sử giá: ${his.short.join(', ')}.` : ''))));
  };
  load(page, 'portfolio/' + encodeURIComponent(page.id), render);
}
/* khách: chỉ thấy danh mục của mình */
function mine(page) {
  const ids = me.portfolios;
  if (!ids.length) { paint(h('p.empty', null, 'Chưa có danh mục nào được gắn với tài khoản này. Anh/chị liên hệ chuyên viên tư vấn giúp em.')); return; }
  page.id = ids.includes(page.id) ? page.id : ids[0];
  if (ids.length > 1) page.picker = h('div.hall', {style: 'padding-bottom:0'}, chips(ids.map((id, i) => [id, 'Tài khoản ' + (i + 1)]), page.id, id => { page.id = id; page.data = null; client(page); }, 'switch'));
  client(page);
}

/* ---------- quyền xem của khách ---------- */
async function invite(d) {
  if (!await sure(`Tạo link mời cho ${d.name}${d.owner ? ` (${d.owner})` : ''}? Link cũ chưa dùng của khách này sẽ hết hiệu lực.`)) return;
  try {
    const {link, expires} = await api('access/invite/' + encodeURIComponent(d.id), {});
    const copy = h('button.act', {onclick: async () => { try { await navigator.clipboard.writeText(link); copy.lastChild.textContent = 'Đã sao chép'; } catch { box.select(); } }}, icon('link'), h('span', null, 'Sao chép link'));
    const box = h('input.link1', {readonly: true, value: link, 'aria-label': 'Link mời', onclick: e => e.target.select()});
    sheet('Mời ' + d.name, h('div.in', null, h('p', null, `Gửi link này cho đúng khách. Link dùng được một lần, hết hạn ${expires}.`), box, h('div.acts2', {style: 'margin-top:0'}, copy),
      h('p.note', {style: 'margin-top:14px'}, 'Khách mở link xong vẫn chưa xem được gì. Anh kiểm tra tên Telegram rồi bấm duyệt trong mục Quyền xem của khách.')));
  } catch (e) { sheet('Chưa tạo được link', h('div.in', null, h('p', null, e.message))); }
}
function access(page) {
  const render = list => {
    me.pending = list.filter(g => g.status === 'pending').length; badge();
    const act = (g, what, ask) => async () => { if (!await sure(ask)) return; try { page.data = await api(`access/${g.id}/${what}`, {}); render(page.data); } catch (e) { fail(page, e); } };
    const row = g => h('div.item', null, h('b', null, g.name), h('p', null, `${g.account ? `Tài khoản ${g.account}. ` : ''}Telegram: ${g.who}, id ${g.tg}.`),
      h('div.meta', null, h('span', null, g.status === 'pending' ? 'Yêu cầu ' + ago(g.at) : g.seen ? 'Xem lần cuối ' + ago(g.seen) : 'Chưa mở app')),
      h('div.acts2', {style: 'margin-top:10px'}, g.status === 'pending' && h('button.act', {onclick: act(g, 'approve', `Cho ${g.who} xem danh mục của ${g.name}?`)}, icon('check'), 'Duyệt'),
        h('button.act.alt', {onclick: act(g, 'revoke', g.status === 'pending' ? `Từ chối ${g.who}?` : `Thu hồi quyền xem của ${g.who}?`)}, icon('cross'), g.status === 'pending' ? 'Từ chối' : 'Thu hồi')));
    const wait1 = list.filter(g => g.status === 'pending'), on = list.filter(g => g.status !== 'pending');
    paint(backLink(), h('div.hall', null, h('h1', null, 'Quyền xem của khách'), h('p.note', {style: 'color:inherit;opacity:.85;margin-top:6px'}, 'Mỗi khách chỉ thấy danh mục và IPS của mình, bảng giá, tin tức, bản tin trưa chiều và khuyến nghị anh bật cho khách. QuantTrading, AI Chat và khách khác luôn bị khoá.')),
      wait1.length > 0 && [h('section', null, h('h2', null, 'Đang chờ duyệt')), wait1.map(row)], on.length > 0 && [h('section', null, h('h2', null, `${on.length} quyền đang mở`)), on.map(row)],
      !list.length && h('p.empty', null, 'Chưa có khách nào. Mở danh mục của một khách rồi bấm Mời khách xem.'));
  };
  load(page, 'access', render);
}

/* ---------- Trading Signals ---------- */
const STATES = {wait: ['Chờ khớp', 'flat'], open: ['Đang mở', 'flat'], stop: ['Chạm dừng lỗ', 'down'], target: ['Đạt mục tiêu', 'up']};
function signals(page) {
  page.sub ??= 'ideas';
  const body = h('div');
  const go = k => { page.sub = k; body.replaceChildren(wait()); ({ideas, scan, alerts})[k](page, body).then(() => settle(page)).catch(e => fail(page, e, body)); };
  paint(master() && h('div.subs', null, chips([['ideas', 'Khuyến nghị'], ['scan', 'Quét kỹ thuật'], ['alerts', 'God Eyes']], page.sub, go)), body);
  go(page.sub);
}
function signalForm(done) {
  const s = {side: 'BUY', shared: false}, error = h('p.error', {role: 'alert', hidden: true}), ratio = h('p.note', {'aria-live': 'polite'});
  const num = v => { const t = v.trim().replace(',', '.'); return /^\d+(\.\d+)?$/.test(t) ? +t : 0; };
  const sum = () => { const {entry = 0, stop = 0, target = 0} = s; ratio.textContent = entry && stop && target && entry !== stop ? `Lời ${nf(Math.abs(target / entry - 1) * 100, 1)}%, lỗ ${nf(Math.abs(stop / entry - 1) * 100, 1)}%, tỷ lệ lời/lỗ ${nf(Math.abs(target - entry) / Math.abs(entry - stop), 1)}` : 'Giá tính bằng nghìn đồng, ví dụ 18,5.'; };
  const field = (name, key, props = {}, parse = v => v) => h('label.field', null, h('span', null, name), h(props.rows ? 'textarea' : 'input', {...props, oninput: e => { s[key] = parse(e.target.value); sum(); }}));
  const price = (name, key) => field(name, key, {inputmode: 'decimal', autocomplete: 'off'}, num);
  const live = h('p.note'), symbol = field('Mã', 'symbol', {autocapitalize: 'characters', autocomplete: 'off', maxlength: 10});
  symbol.lastChild.addEventListener('change', async () => { live.textContent = ''; const code = (s.symbol || '').trim().toUpperCase(); if (code) try { const q = (await api('symbol/' + encodeURIComponent(code))).quote; live.textContent = `${q.n}, giá hiện tại ${nf(q.c)}`; } catch (e) { live.textContent = e.message; } });
  const send = h('button.act', {onclick: async () => {
    error.hidden = true; send.disabled = true;
    try { const got = await api('signals', {symbol: s.symbol || '', side: s.side, entry: s.entry || 0, stop: s.stop || 0, target: s.target || 0, thesis: s.thesis || '', start: s.start || '', end: s.end || '', shared: s.shared}); el.close(); done(got); }
    catch (e) { error.textContent = e.message; error.hidden = false; send.disabled = false; }
  }}, icon('send'), 'Đăng');
  sum();
  const el = sheet('Đăng khuyến nghị', h('div.in', null, chips([['BUY', 'Mua'], ['SELL', 'Bán']], 'BUY', v => { s.side = v; }), symbol, live, h('div.three', null, price('Giá vào', 'entry'), price('Dừng lỗ', 'stop'), price('Mục tiêu', 'target')), ratio,
    field('Luận điểm (không bắt buộc)', 'thesis', {rows: 3, maxlength: 1000}), h('div.three.two2', null, field('Vào từ ngày', 'start', {type: 'date'}), field('Đến ngày', 'end', {type: 'date'})),
    h('label.tick0', null, h('input', {type: 'checkbox', onchange: e => { s.shared = e.target.checked; }}), h('span', null, 'Cho khách xem khuyến nghị này. Không chọn thì chỉ mình anh thấy.')), error, h('div.acts2', null, send)));
}
function ladder(s) {
  const {entry, stop, target} = s.track.levels, lo = Math.min(stop, target, s.price ?? entry), hi = Math.max(stop, target, s.price ?? entry), at = v => (v - lo) / (hi - lo) * 100;
  const seg = (cls, a, b) => h('i.' + cls, {style: `left:${Math.min(at(a), at(b))}%;width:${Math.abs(at(a) - at(b))}%`});
  const marks = [['Dừng', stop], ['Vào', entry], ['Chốt', target]].sort((a, b) => a[1] - b[1]);
  const x = s.price == null ? null : at(s.price);
  return h('div.ladder', {role: 'img', 'aria-label': `Giá ${nf(s.price)}, vào ${nf(entry)}, dừng ${nf(stop)}, chốt ${nf(target)}`}, seg('risk', stop, entry), seg('gain', entry, target),
    x != null && h('div.now', {style: `left:${Math.min(88, Math.max(12, x))}%`}, 'Giá ' + nf(s.price)), x != null && h('div.pin', {style: `left:${x}%`}),
    h('div.marks', null, marks.map(([n, v]) => h('span', null, `${n} ${nf(v)}`))));
}
async function ideas(page, body, d) {
  d ??= await api('signals');
  const t = d.stats, again = got => ideas(page, body, got);
  const change = (s, what, data, ask) => async () => { if (ask && !await sure(ask)) return; try { await again(await api(`signals/${s.signalId}/${what}`, data)); } catch (e) { sheet('Chưa đổi được', h('div.in', null, h('p', null, e.message))); } };
  const rank = {open: 0, wait: 1, target: 2, stop: 2};
  const rows = [...d.items].sort((a, b) => (rank[a.track?.state] ?? 3) - (rank[b.track?.state] ?? 3) || b.publishedAt.localeCompare(a.publishedAt));
  body.replaceChildren(master() && h('div.pad.acts2', null, h('button.act', {onclick: () => signalForm(again)}, icon('bolt'), 'Đăng khuyến nghị')) || '', !rows.length ? h('p.empty', null, master() ? 'Chưa có khuyến nghị mới. Đăng ở đây, hoặc đăng trên website thì app tự nhận.' : 'Chưa có khuyến nghị nào.') : h('section', null, draw('stats', [{label: 'Đang mở', value: String(t.open), note: `trong ${t.total} khuyến nghị`}, {label: 'Chờ khớp', value: String(t.wait), note: 'giá chưa tới vùng vào'}, {label: 'Đạt mục tiêu', value: `${t.win}/${t.closed}`, note: t.closed < 30 ? 'mẫu dưới 30, còn yếu' : 'đã đóng'}, ...(t.avg == null ? [] : [{label: 'Trung bình mỗi lệnh đóng', value: pc(t.avg), tone: t.avg < 0 ? 'down' : 'up', note: 'chưa trừ phí'}])]),
      h('p.note', null, 'Khớp và chạm mức tính trên nến ngày, từ phiên sau ngày phát hành. Phiên chạm cả hai mức thì tính là dừng lỗ.')),
    ...rows.map(s => { const st = STATES[s.track?.state] || ['Chưa có giá', 'flat'], tr = s.track; return h('div.sig', null,
      h('div.head', null, h('h2', null, h('button', {onclick: () => open({name: 'symbol', s: s.symbol})}, `${s.side === 'BUY' ? 'Mua' : 'Bán'} ${s.symbol}`)), h('span.tag1.' + st[1], null, st[0] + (tr?.ret != null ? ' ' + pc(tr.ret, 1) : ''))),
      h('p.note', null, [`Phát hành ${dmy(s.publishedAt)}`, tr?.entryDate && 'khớp ' + dmy(tr.entryDate), tr?.exitDate && 'đóng ' + dmy(tr.exitDate), s.riskReward && `lời/lỗ ${nf(s.riskReward, 1)}`].filter(Boolean).join(', ')),
      tr && ladder(s), tr && tr.factor !== 1 && h('p.note', null, `Mức giá đã quy theo điều chỉnh quyền, hệ số ${nf(tr.factor, 3)}.`),
      (s.thesis || s.windowNote) && h('p.small', {style: 'margin-top:8px'}, [s.thesis, s.windowNote].filter(Boolean).join('. ')),
      master() && h('div.acts2', null, h('button.act.alt', {onclick: change(s, 'share', {on: !s.shared}, s.shared ? null : `Cho mọi khách trong app xem khuyến nghị ${s.symbol}?`)}, icon('eye'), s.shared ? 'Khách đang thấy' : 'Chỉ mình anh thấy'), h('button.act.alt', {onclick: change(s, 'remove', {}, `Gỡ khuyến nghị ${s.symbol} khỏi app?`)}, icon('cross'), 'Gỡ'))); }),
    ...(d.errors.length ? [h('p.warn', null, d.errors.join('. '))] : []));
}
async function scan(page, body) {
  const d = await api('scan'), day = `${d.session.slice(6)}/${d.session.slice(4, 6)}/${d.session.slice(0, 4)}`;
  page.group ??= d.groups.find(g => g.count)?.id;
  const list = h('div.lots');
  const fill = id => {
    page.group = id;
    const g = d.groups.find(x => x.id === id);
    list.replaceChildren(h('p.note.pad', null, `${g.hint}. ${g.count} mã${g.count > g.items.length ? `, hiện ${g.items.length} mã giao dịch nhiều nhất` : ''}.`),
      ...(g.items.length ? g.items.map(x => line(x, `RSI ${nf(x.rsi, 0)}, KL ${nf(x.vol, 1)} lần, ${nf(x.val, 0)} tỷ`)) : [h('p.empty', null, 'Không có mã nào thoả điều kiện này.')]));
  };
  body.replaceChildren(h('div.pad', null, h('p.note', {style: 'margin-top:12px'}, `${d.universe} mã HOSE và HNX giao dịch từ 5 tỷ một phiên, phiên ${day}${d.live ? ', chưa chốt phiên' : ''}. Đây là bộ lọc, chưa phải khuyến nghị.`),
    chips(d.groups.map(g => [g.id, `${g.name} (${g.count})`]), page.group, fill)), list);
  if (page.group) fill(page.group);
}
async function alerts(page, body) {
  const d = await api('alerts');
  body.replaceChildren(h('div.pad', null, h('p.note', {style: 'margin-top:12px'}, `Cảnh báo tự động của website trong 10 ngày qua.${d.stale ? ` Đã bỏ ${d.stale} cảnh báo có dữ liệu cũ hơn.` : ''}`)),
    ...(d.items.length ? d.items.map(a => h('div.item', null, h('b', null, a.title), h('p', {style: 'display:block'}, a.summary), h('div.meta', null, h('span', {class: a.direction === 'opportunity' ? 'up' : a.direction === 'risk' ? 'down' : null}, {opportunity: 'Cơ hội', risk: 'Rủi ro'}[a.direction] || a.direction || ''), h('span', null, a.severity === 'HIGH' ? 'Mức cao' : 'Mức vừa'), h('span', null, dmy(a.at)), a.symbol && h('button.tick1', {onclick: () => open({name: 'symbol', s: a.symbol})}, a.symbol)))) : [h('p.empty', null, 'Không có cảnh báo nào còn mới.')]));
}

/* ---------- QuantTrading trong khung ---------- */
/* Bàn Portfolio của website, chạy trong khung; desk-shim.js là đầu bên kia */
window.deskFrame = {id: '', tab: '', theme: null,
  go(s) { open({name: 'symbol', s}); }};
function desk(page) {
  if (deskBox.firstChild && deskFrame.page === page) return; // quay lại từ trang mã: giữ nguyên chỗ đang xem
  Object.assign(deskFrame, {page, id: page.id, tab: page.tab, theme: null});
  deskBox.replaceChildren(h('iframe', {src: '/desk/', title: 'Portfolio'}));
}
const TOOLS = [['', 'TỔNG QUAN'], ['txn', 'GIAO DỊCH'], ['sectors', 'SECTORS'], ['perf-risk', 'PERF/RISK'], ['optimize', 'OPTIMIZE'], ['quantstats', 'QUANTSTATS'], ['reports', 'REPORTS'], ['indices', 'INDICES'],
  ['risk', 'RISK'], ['planning', 'PLANNING'], ['economics', 'ECONOMICS'], ['valuation', 'VALUATION'], ['etf', 'ETF']];
const tools = id => h('section', null, h('h2', null, 'Công cụ phân tích'), h('div.tools', null, TOOLS
  .map(([k, name]) => h('button', {onclick: () => open({name: 'desk', id, tab: k})}, name))));

window.quantFrame = {isDeep: false, back: null, theme: null, deep(on) { this.isDeep = on; backButton(); }};
function quant() { if (!quantBox.firstChild) quantBox.append(h('iframe', {src: '/quant/', title: 'QuantTrading'})); }

/* ---------- AI Chat ---------- */
const MODELS = [['opus', 'Opus', 'Sâu nhất, tốn quota nhất', 'crown'], ['sonnet', 'Sonnet', 'Cân bằng, dùng hằng ngày', 'spark'], ['haiku', 'Haiku', 'Nhanh, câu hỏi tra cứu', 'bolt']];
const EFFORTS = [['low', 'Low', 'Trả lời nhanh'], ['medium', 'Medium', 'Mức thường dùng'], ['high', 'High', 'Kiểm chéo kỹ hơn'], ['xhigh', 'Extra high', 'Đào sâu, chậm rõ rệt'], ['max', 'Max', 'Tối đa']];
const IDEAS = [['candles', 'Phiên hôm nay có gì đáng chú ý, ngày mai nên theo dõi mức nào?'], ['pie', 'Khách nào đang lỗ nặng và tập trung vào một mã?'], ['bolt', 'Các khuyến nghị đang mở còn cách dừng lỗ bao xa?'], ['news', 'Tin nào hôm nay ảnh hưởng tới các mã khách đang giữ nhiều?']];
function chat(page) {
  let id = page.id === undefined ? memory.get('ft.chat', '') : page.id;
  page.id = id;
  const talk = h('div.talk'), hello = h('div'), error = h('p.error', {role: 'alert', hidden: true});
  const warn = t => { error.textContent = t || ''; error.hidden = !t; };
  const text = h('textarea', {rows: 1, maxlength: 8000, placeholder: 'Hỏi bất cứ điều gì về Fincept', 'aria-label': 'Câu hỏi cho Claude', oninput: () => { grow(); warn(); },
    onfocus: () => { if (matchMedia('(pointer:coarse)').matches) document.body.classList.add('typingnow'); }, onblur: () => setTimeout(() => document.body.classList.remove('typingnow'), 120)});
  const grow = () => { text.style.height = 'auto'; text.style.height = text.scrollHeight + 'px'; };
  const model = h('button.pill'), think = h('button.pill'), send = h('button.send');
  const pills = () => {
    const m = memory.get('ft.model', 'sonnet'), e = memory.get('ft.effort', 'low');
    model.replaceChildren(h('span', null, MODELS.find(x => x[0] === m)[1]), icon('down')); model.setAttribute('aria-label', 'Model: ' + m);
    think.replaceChildren(h('span', null, 'Think: ' + EFFORTS.find(x => x[0] === e)[1]), icon('down')); think.setAttribute('aria-label', 'Mức suy nghĩ: ' + e);
  };
  model.onclick = () => choose('Model Claude', MODELS, memory.get('ft.model', 'sonnet'), v => { memory.set('ft.model', v); pills(); });
  think.onclick = () => choose('Mức suy nghĩ', EFFORTS, memory.get('ft.effort', 'low'), v => { memory.set('ft.effort', v); pills(); });
  let busy = false;
  const state = on => { busy = on; send.replaceChildren(icon(on ? 'pause' : 'send')); send.setAttribute('aria-label', on ? 'Dừng trả lời' : 'Gửi'); };
  const bubble = m => m.role === 'user' ? h('div.said', null, m.text) : h('div.answer', null, fillAnswer(h('div'), m));
  const fillAnswer = (el, m) => {
    const on = m.status === 'running';
    el.replaceChildren(...[(on || m.steps?.length > 0) && (on ? h('ul.steps', null, m.steps.slice(-4).map((s, i, a) => h('li', {class: i === a.length - 1 && !m.html ? 'on' : null}, icon(i === a.length - 1 && !m.html ? 'rotate' : 'check'), h('span', null, s))))
        : h('details', null, h('summary.note', {style: 'margin:0 0 8px'}, `Đã tra ${m.steps.length} nguồn`), h('ul.steps', null, m.steps.map(s => h('li', null, icon('check'), h('span', null, s)))))),
      m.html && markdown(m.html), on && !m.html && h('div.typing', {role: 'status', 'aria-label': 'Claude đang trả lời'}, h('i'), h('i'), h('i')),
      m.status === 'failed' && h('p.error', null, m.error), m.status === 'stopped' && h('p.note', null, 'Đã dừng.')].filter(Boolean));
    return el;
  };
  const atEnd = () => innerHeight + scrollY > document.documentElement.scrollHeight - 160;
  const end = () => scrollTo(0, document.documentElement.scrollHeight);
  const full = c => {
    id = page.id = c.id; memory.set('ft.chat', c.id); hello.hidden = true;
    talk.replaceChildren(...c.messages.map(bubble));
    const on = c.messages.at(-1).status === 'running'; state(on); end();
    if (on) follow();
  };
  const follow = () => { clearTimeout(timer); let seen = ''; timer = setTimeout(async function tick() {
    if (!alive(page)) return;
    let gap = document.hidden ? 5000 : 700;
    try {
      const mine = id, c = await api(`chats/${mine}?last=true`), m = c.messages[0], key = m.status + m.steps.length + m.html;
      if (!alive(page) || mine !== id) return;
      if (key !== seen) { seen = key; const stick = atEnd(); fillAnswer(talk.lastChild.firstChild, m); if (stick) end(); }
      if (m.status !== 'running') { state(false); return; }
    } catch { gap = 3000; }
    timer = setTimeout(tick, gap);
  }, 500); };
  const go = async q => {
    warn(); send.disabled = true;
    try { full(await api('chats', {chat: id || null, text: q, model: memory.get('ft.model', 'sonnet'), effort: memory.get('ft.effort', 'low'), screen: chatFrom})); text.value = ''; grow(); }
    catch (e) { warn(e.message); text.value = q; grow(); }
    chatFrom = ''; send.disabled = false;
  };
  send.onclick = async () => { if (busy) { try { await api(`chats/${id}/stop`, {}); } catch (e) { warn(e.message); } return; } const q = text.value.trim(); if (q) go(q); else text.focus(); };
  const fresh = () => { clearTimeout(timer); id = page.id = null; memory.set('ft.chat', ''); talk.replaceChildren(); hello.hidden = false; state(false); warn(); };
  hello.append(h('div.hello', null, pic(ART.icon('spark'), 'bot'), h('h1', null, 'Hỏi Claude'), h('p', null, 'Claude tra được giá, danh mục, khuyến nghị, tin tức, bản tin và báo cáo cũ của anh.')),
    h('div.ideas', null, IDEAS.map(([i, q]) => h('button', {onclick: () => go(q)}, icon(i), h('span', null, q)))));
  paint(h('div.pad.head', null, h('button.link', {onclick: () => history(page)}, 'Các cuộc trò chuyện'), h('button.link', {onclick: fresh}, 'Cuộc mới')), hello, talk,
    h('div.box', null, error, h('div.card', null, text, h('div.tools', null, model, think, send))));
  pills(); state(false);
  if (page.draft && page.send) { const q = page.draft; page.draft = null; go(q); }
  else if (id) { hello.hidden = true; talk.replaceChildren(wait()); api('chats/' + id).then(c => alive(page) && full(c)).catch(fresh); }
}
async function history(page) {
  let list;
  try { list = await api('chats'); } catch (e) { list = []; }
  const el = sheet('Các cuộc trò chuyện', h('div.options', null, list.length ? list.map(c => h('div.option', null, h('button.group', {onclick: () => { el.close(); stack = []; open({name: 'chat', id: c.id}); }}, h('span', null, h('b', null, c.title), h('small', null, c.running ? 'Đang trả lời' : ago(c.updated)))),
    h('button.more', {'aria-label': 'Xoá ' + c.title, onclick: async e => { const row = e.currentTarget.parentNode; if (!await sure('Xoá cuộc trò chuyện này? Không khôi phục được.')) return; try { await api(`chats/${c.id}/delete`, {}); row.remove(); if (page.id === c.id) { el.close(); stack = []; open({name: 'chat', id: null}); } } catch (x) { row.append(h('p.error', null, x.message)); } }}, icon('cross')))) : h('p.empty', null, 'Chưa có cuộc nào.')));
}

/* ---------- mở app ---------- */
const PAGES = {dash, news, book, signals, quant, desk, chat, mine, symbol: symbolPage, client, access, paper, brief, ips, ipsQueue};
function badge() { nav.querySelector('.badge')?.remove(); if (me.pending) nav.querySelector('[data-tab=book]')?.append(h('span.badge', {'aria-label': me.pending + ' khách chờ duyệt'}, String(me.pending))); }
/* Mỗi phút hỏi một lần: sổ mới, khuyến nghị mới, bản tin mới thì trang đang mở tự đổi theo */
const LIVE = {book: ['mine', 'client', 'book', 'desk', 'ips', 'ipsQueue'], signals: ['signals'], brief: ['dash', 'news']};
let beat = null;
async function pulse() {
  if (document.hidden) return;
  let now;
  try { now = await api('pulse'); } catch { return; } // lượt sau thử lại
  const page = stack.at(-1), old = beat;
  beat = now;
  if (!old || !page) return;
  const changed = Object.keys(LIVE).filter(k => JSON.stringify(old[k]) !== JSON.stringify(now[k]));
  if (changed.includes('book') && deskBox.firstChild) { deskBox.replaceChildren(); deskFrame.page = null; }
  if (changed.includes('brief') && page.brief) lastBrief(page.brief);
  if (sheetEl || page.name === 'dash' || page.name === 'news' && page.sub !== 'brief' || !changed.some(k => LIVE[k].includes(page.name))) return;
  page.restore = scrollY; show(page);
}
setInterval(pulse, 60000);
document.addEventListener('visibilitychange', pulse);
(async () => {
  tg?.ready(); tg?.expand(); tg?.disableVerticalSwipes?.(); theme(); tg?.onEvent('themeChanged', theme); tg?.BackButton?.onClick(back);
  try { me = await api('me'); } catch (e) { paint(h('div.empty', null, h('p', null, e.message))); return; }
  nav.replaceChildren(...roots().map(t => h('button', {'data-tab': t, onclick: () => tab(t)}, icon(TABS[t][0]), master() ? TABS[t][1] : {mine: 'Danh mục', dash: 'Thị trường', news: 'Tin tức', signals: 'Tín hiệu'}[t])));
  badge(); command(); nav.hidden = cmd.hidden = false;
  api('symbols').then(s => { symbols = s; }).catch(() => {});
  const q = new URLSearchParams(location.search);
  if (master() && q.get('chat')) { open({name: 'chat', id: q.get('chat')}); return; }
  open({name: roots()[0]}); pulse();
  if (q.get('brief')) { stack = [{name: 'news', sub: 'brief'}]; open({name: 'brief', id: q.get('brief')}); }
  if (master() && q.get('ips')) { stack = [{name: 'ipsQueue'}]; open({name: 'ips', id: q.get('ips')}); }
  if (me.noIps?.length) { const pid = me.noIps[0]; api('portfolio/' + encodeURIComponent(pid)).then(d => sheetEl || ipsForm(pid, d.name, () => open({name: 'ips', id: pid}))).catch(() => {}); }
  if (master() && q.get('access')) { stack = [{name: 'book'}]; open({name: 'access'}); }
})();
}
