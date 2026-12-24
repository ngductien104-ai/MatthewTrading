'use strict';
/* Chạy mã Portfolio của website trong mini app. Ba thứ được thay: nguồn dữ liệu (đi qua lớp mã hoá của cửa sổ cha),
   nơi lưu trữ (bộ nhớ RAM, không để lại gì trong điện thoại) và các nút chỉ dùng được trên website. Phép tính giữ nguyên. */
{
  const frame = parent.deskFrame, {id: pid} = frame, base = '/api/desk/' + encodeURIComponent(pid);
  const NOTES = ['fvn.goals.v1', 'fvn.customIndices.v1', 'fvn.port.prefs.v1'], STORE = 'fvn.portfolios.v1', PREFS = 'fvn.port.prefs.v1';
  const $ = s => document.querySelector(s);

  /* ---------- giao diện ---------- */
  const root = document.documentElement;
  function theme() {
    const css = parent.getComputedStyle(parent.document.documentElement), look = parent.document.documentElement.dataset.theme;
    root.dataset.theme = look;
    if (look === 'fincept') return; // đúng bảng màu của website
    const take = {'--bg': '--bg', '--surface': '--field', '--fg': '--ink', '--muted': '--soft', '--border': '--line', '--accent': '--mainink', '--live': '--tang', '--down': '--giam'};
    for (const [to, from] of Object.entries(take)) root.style.setProperty(to, css.getPropertyValue(from).trim());
  }
  theme();
  frame.theme = () => location.reload(); // biểu đồ vẽ bằng canvas nên phải vẽ lại từ đầu

  // chữ trong biểu đồ canvas của website là 9px, quá nhỏ trên điện thoại
  const font = Object.getOwnPropertyDescriptor(CanvasRenderingContext2D.prototype, 'font');
  Object.defineProperty(CanvasRenderingContext2D.prototype, 'font', {...font, set(v) { font.set.call(this, v.replace(/\b(8|9|10)px/, '11px')); }});

  /* ---------- dữ liệu ---------- */
  const json = async (path, method = 'GET', body) => {
    const res = await parent.sealed(path, method, body && JSON.stringify(body));
    return {status: res.status, body: JSON.parse(new TextDecoder().decode(res.body))};
  };
  const ready = json(base).then(r => { if (r.status !== 200) throw new Error(r.body.detail || 'Máy chủ báo lỗi ' + r.status); return r.body; });
  ready.catch(() => {}); // lỗi được báo lúc mở màn hình

  let busy = 0;
  const queue = [];
  const next = () => { while (busy < 5 && queue.length) { busy++; queue.shift()(); } };
  const slot = work => new Promise((ok, no) => { queue.push(() => work().then(ok, no).finally(() => { busy--; next(); })); next(); });
  const reply = (body, status = 200) => new Response(JSON.stringify(body), {status, headers: {'Content-Type': 'application/json'}});
  const market = async (kind, name) => { const r = await slot(() => json(`/api/market/${kind}/${encodeURIComponent(name)}`)); return reply(r.status === 200 ? r.body : {error: r.body.detail || 'Chưa có dữ liệu'}, r.status); };

  window.fetch = async (input, init = {}) => {
    const path = decodeURIComponent(new URL(input, location.href).pathname), data = await ready, name = path.split('/').pop();
    if ((init.method || 'GET') !== 'GET') return reply({error: 'Việc này làm trên website'}, 405);
    if (path.endsWith('/data/snapshot.json')) return reply(data.snapshot);
    if (path === '/health') return reply({datapro: true});
    if (path === '/quotes') {
      if (parent.document.hidden || !innerWidth) return reply([]); // không ai nhìn thì không hỏi giá
      const r = await json(base + '/quotes');
      return reply(r.body, r.status);
    }
    if (path.startsWith('/daily/')) return market('daily', name);
    if (path.startsWith('/valuation-metrics/')) return market('valuation', name);
    if (path.startsWith('/intelligence/macro/')) return market('macro', name);
    if (path.startsWith('/reference/fund')) return reply({error: 'nguồn NAV quỹ của website đã ngừng'}, 404);
    return reply({error: 'Chưa có dữ liệu'}, 404);
  };

  /* ---------- lưu trữ ---------- */
  const memory = new Map(), late = {};
  const save = (key, value) => { clearTimeout(late[key]); late[key] = setTimeout(() => json(base + '/notes', 'POST', {key, value}).catch(() => {}), 800); };
  Object.defineProperty(window, 'localStorage', {configurable: true, value: {
    getItem: k => memory.get(k) ?? null,
    setItem(k, v) {
      const old = memory.get(k);
      memory.set(k, String(v));
      if (old === String(v)) return;
      if (NOTES.includes(k)) save(k, String(v));
    },
    removeItem: k => { memory.delete(k); }}});
  const tg = parent.Telegram?.WebApp;
  if (tg?.initData) window.alert = text => { try { tg.showAlert(String(text).slice(0, 250)); } catch { /* Telegram bản cũ */ } };

  /* ---------- dựng màn hình ---------- */
  const tidy = () => {
    const bar = $('#view > .module-head + .stack > .row:last-child');
    if (bar && !bar.dataset.ready) {
      bar.dataset.ready = '1';
      const on = bar.querySelector('.tool[data-on=true]'), all = document.createElement('button');
      all.className = 'tool'; all.type = 'button'; all.textContent = 'TỔNG QUAN'; if (!on) all.dataset.on = 'true';
      all.onclick = () => { bar.querySelector('.tool[data-on=true]:not(:first-child)')?.click(); scrollTo(0, 0); };
      bar.prepend(all);
      const now = on || all;
      bar.scrollLeft = now.offsetLeft - (bar.clientWidth - now.offsetWidth) / 2;
    }
    for (const b of document.querySelectorAll('#view .btn:not([hidden])')) if (b.textContent === 'ĐÓNG') b.hidden = true; // đã có TỔNG QUAN
  };
  const toBook = () => setTimeout(() => [...document.querySelectorAll('.panel-head')].find(x => /GIAO DỊCH/.test(x.textContent))?.scrollIntoView({block: 'start'}), 60);
  document.addEventListener('click', e => {
    if (e.target.textContent === 'GIAO DỊCH' && e.isTrusted) { // bảng giao dịch nằm ở màn hình tổng quan
      document.querySelector('.tool[data-on=true]:not(:first-child)')?.click();
      if (!JSON.parse(memory.get(PREFS)).showTransactions) toBook();
    }
  }, true);

  const defs = {};
  window.Modules = {define: (id, fn) => { defs[id] = fn; }};
  addEventListener('DOMContentLoaded', async () => {
    const view = $('#view');
    try {
      const data = await ready, mine = data.store.portfolios[0], past = data.snapshot.history;
      for (const h of Object.values(past)) h.t ??= past.VNINDEX.t;
      memory.set(STORE, JSON.stringify(data.store));
      memory.set('fvn.sectors.v1', JSON.stringify(data.sectors));
      for (const [k, v] of Object.entries(data.notes)) if (NOTES.includes(k)) memory.set(k, v);
      let prefs = {};
      try { prefs = JSON.parse(memory.get(PREFS)) || {}; } catch { /* chưa lưu lần nào */ }
      memory.set(PREFS, JSON.stringify({...prefs, detail: frame.tab === 'txn' ? null : frame.tab || null, showTransactions: frame.tab === 'txn', page: 1, view3d: false}));
      const {bn} = Feed.fmt; // website viết mọi số tiền bằng tỷ; dưới 1 tỷ thì ghi triệu để không ra "0,0 tỷ"
      Feed.fmt.bn = v => v && Math.abs(v) < 1 ? new Intl.NumberFormat('vi-VN', {maximumFractionDigits: 1}).format(v * 1000) + ' triệu' : bn(v);
      await Feed.boot();
      const asOf = Feed.fmt.datetime(data.snapshot.meta.generated);
      $('#who b').textContent = mine.name; $('#who span').textContent = `${mine.owner || ''} giá ${asOf.slice(11, 16)}`;
      window.FINCEPT_PORTFOLIO_EXPORT.asOf = asOf;
      new MutationObserver(tidy).observe(view, {childList: true, subtree: true});
      view.replaceChildren();
      defs.portfolio(view, {mod: {part: '', partName: '', code: '', name: 'Portfolio'}, ctx: {}, open: (to, {ctx} = {}) => { if (ctx?.symbol) frame.go(ctx.symbol); }});
      if (frame.tab === 'txn') toBook();
    } catch (e) {
      const p = document.createElement('p'), again = document.createElement('button');
      p.className = 'wait'; p.textContent = 'Chưa mở được bàn Portfolio: ' + e.message;
      again.className = 'btn'; again.textContent = 'THỬ LẠI'; again.onclick = () => location.reload();
      view.replaceChildren(p, again);
    }
  });
  window.FINCEPT_EDIT_PREVIEW = false;
  // Chế độ chỉ xem có sẵn của website: bỏ MUA, BÁN, CỔ TỨC và mọi nút sửa sổ. IPS có màn hình riêng trong app.
  window.FINCEPT_PORTFOLIO_EXPORT = {asOf: '', hiddenTabs: ['ai-agent', 'ips']};
}
