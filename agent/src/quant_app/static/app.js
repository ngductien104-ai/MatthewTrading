'use strict';
{
const tg = window.Telegram?.WebApp;
const view = document.getElementById('view'), tabs = document.getElementById('tabs');
const STATE = {running: 'Đang chạy', queued: 'Chờ lượt', waiting: 'Chưa tới', done: 'Xong', failed: 'Lỗi', stopped: 'Đã dừng'};
const MODELS = [['opus', 'Opus', 'Sâu nhất'], ['sonnet', 'Sonnet', 'Cân bằng'], ['haiku', 'Haiku', 'Nhanh, rẻ']];
const EFFORTS = [
  ['low', 'Low', 'Trả lời nhanh, hợp câu hỏi hẹp.'],
  ['medium', 'Medium', 'Mức thường dùng cho việc hằng ngày.'],
  ['high', 'High', 'Kiểm chéo kỹ hơn, hợp phân tích một mã.'],
  ['xhigh', 'Extra high', 'Đào sâu, tốn quota rõ rệt.'],
  ['max', 'Max', 'Tối đa. Một nhóm lớn có thể dùng hết quota 5 giờ.']];
let data, quota = {}, stack = [], timer, group = 'Tất cả', query = '';
const memory = {
  get(k, d) { try { return localStorage.getItem('qt.' + k) || d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem('qt.' + k, v); } catch { /* bộ nhớ bị chặn: bỏ qua */ } }};

/* h('div.a.b', {thuộc tính}, ...con): con là chữ luôn vào textContent, không thành HTML */
function h(tag, props, ...kids) {
  const [name, ...cls] = tag.split('.');
  const el = document.createElement(name);
  if (cls.length) el.className = cls.join(' ');
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, '');
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  el.append(...kids.flat().filter(k => k != null && k !== false));
  return el;
}
/* hình tĩnh từ art.js, không bao giờ nhận dữ liệu từ máy chủ */
const pic = (markup, cls = 'pic') => { const el = h('span.' + cls, {'aria-hidden': 'true'}); el.innerHTML = markup; return el; };
const svg = (tag, props) => {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(props)) el.setAttribute(k, v);
  return el;
};

async function api(path, body) {
  let res;
  try {
    res = await fetch('api/' + path, {method: body ? 'POST' : 'GET', body: body && JSON.stringify(body),
      headers: {Authorization: 'tma ' + (tg?.initData || ''), 'Content-Type': 'application/json'}});
  } catch { throw new Error('Không nối được máy của anh. Kiểm tra cửa sổ QuantTrading còn mở không.'); }
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof json.detail === 'string' ? json.detail : 'Máy chủ báo lỗi ' + res.status);
  return json;
}

/* ---------- điều hướng ---------- */
function show(page) {
  clearTimeout(timer);
  const root = page.name === 'teams' || page.name === 'runs';
  tabs.hidden = !root;
  for (const b of tabs.children) b.toggleAttribute('aria-current', false), b.dataset.tab === page.name && b.setAttribute('aria-current', 'page');
  if (root) tg?.BackButton?.hide(); else tg?.BackButton?.show();
  view.classList.remove('enter'); void view.offsetWidth; view.classList.add('enter'); // chỉ chạy hiệu ứng khi đổi trang, không lặp theo nhịp cập nhật
  PAGES[page.name](page);
}
function open(page) {
  if (stack.length) stack.at(-1).y = scrollY;
  stack.push(page); show(page); scrollTo(0, 0);
}
function back() {
  if (stack.length < 2) stack = [{name: 'teams'}]; else stack.pop();
  const page = stack.at(-1);
  show(page); scrollTo(0, page.y || 0);
}
const alive = page => stack.at(-1) === page;
function paint(...kids) { view.replaceChildren(...kids.flat().filter(Boolean)); }
const backLink = () => !tg?.initData && h('button.link.pad', {onclick: back}, 'Quay lại');

/* ---------- hình sơ đồ nhóm ---------- */
function diagram(layers) {
  const el = svg('svg', {viewBox: '0 0 76 56', 'aria-hidden': 'true'});
  const at = layers.map((l, i) => l.map((_, j) => [layers.length < 2 ? 38 : 11 + i * 54 / (layers.length - 1), 28 + (j - (l.length - 1) / 2) * Math.min(12, 44 / l.length)]));
  for (let i = 1; i < at.length; i++) for (const [x, y] of at[i - 1]) for (const [u, v] of at[i])
    el.append(svg('path', {class: 'wire', pathLength: 100, d: `M${x} ${y}C${(x + u) / 2} ${y} ${(x + u) / 2} ${v} ${u} ${v}`}));
  at.forEach((l, i) => l.forEach(([x, y]) => el.append(svg('circle', {class: i === at.length - 1 ? 'dot last' : 'dot', cx: x, cy: y, r: 4}))));
  return el;
}
function quotaBars() {
  const items = [['five_hour', 'Quota 5 giờ'], ['seven_day', 'Quota 7 ngày']].filter(([k]) => quota[k]?.used != null);
  return items.length > 0 && h('div.quota', null, items.map(([k, name]) => {
    const pct = Math.round(quota[k].used * 100), bar = h('b');
    bar.style.width = Math.min(100, pct) + '%';
    const reset = new Date(quota[k].resets * 1000);
    const when = k === 'five_hour' ? reset.toLocaleTimeString('vi-VN', {hour: '2-digit', minute: '2-digit'}) : reset.toLocaleDateString('vi-VN', {day: '2-digit', month: '2-digit'});
    return h('div.num', null, `${name}: ${pct}%, làm mới ${when}`, h('i', null, bar));
  }));
}

/* ---------- danh sách nhóm ---------- */
const plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase();
function teams() {
  const list = h('div');
  const fill = () => {
    const q = plain(query.trim());
    const rows = data.presets.filter(p => q || group === 'Tất cả' || p.group === group).map(p => {
      const hits = q ? p.agents.filter(a => plain(a.role).includes(q)) : [];
      if (q && !hits.length && !plain(p.title + p.blurb + p.name).includes(q)) return null;
      return h('button.team', {onclick: () => open({name: 'setup', preset: p, agent: hits.length === 1 ? hits[0].id : null})},
        pic(ART.preset(p.name), 'tile'), h('div', null, h('h2', null, p.title), h('p', null, p.blurb),
          hits.length > 0 && h('div.hits', null, 'Có agent: ' + hits.map(a => a.role).join(', '))));
    }).filter(Boolean);
    list.replaceChildren(...(rows.length ? rows : [h('p.empty', null, 'Không có nhóm hay agent nào khớp.')]));
  };
  const chips = h('div.chips', null, ['Tất cả', ...data.groups].map(g => h('button', {'aria-pressed': String(g === group), onclick: e => {
    group = g; for (const b of chips.children) b.setAttribute('aria-pressed', String(b === e.currentTarget)); fill();
  }}, g)));
  const agents = data.presets.reduce((n, p) => n + p.agents.length, 0);
  paint(h('div.top.home', null, h('h1', null, 'QuantTrading'), h('p', null, `${data.presets.length} nhóm, ${agents} agent. Chạy cả nhóm hoặc chọn một người.`), quotaBars(), pic(ART.hero, 'heroBox')),
    h('div.find', null, h('input', {id: 'find', type: 'search', placeholder: 'Tìm nhóm hoặc agent', 'aria-label': 'Tìm nhóm hoặc agent', value: query,
      oninput: e => { query = e.target.value; fill(); }}), chips), list);
  fill();
}

/* ---------- dựng phiên ---------- */
function setup(page) {
  const p = page.preset;
  page.values ??= Object.fromEntries(p.fields.map(f => [f.name, f.default]));
  page.model ??= memory.get('model', 'sonnet');
  page.effort ??= memory.get('effort', 'medium');
  const role = id => p.agents.find(a => a.id === id).role;

  const flow = h('div.flow'), under = h('div');
  const drawFlow = () => {
    const seen = new Set();
    const layers = p.layers.map(l => l.filter(id => !seen.has(id) && seen.add(id))).filter(l => l.length);
    flow.replaceChildren(
      ...(p.prep ? [h('div.layer', null, h('div.agent.fixed', null, pic(ART.icon('book')), {facts: 'Phase 0: đọc BCTC gốc, lập FACTS.md', market: 'Dựng gói dữ liệu phiên', commodity: 'Dựng gói dữ liệu hàng hoá'}[p.prep]))] : []),
      ...layers.map(l => h('div.layer', null, l.map(id => h('button.agent', {'aria-pressed': String(!page.agent || page.agent === id),
        onclick: () => { page.agent = page.agent === id ? null : id; drawFlow(); }}, pic(ART.role(role(id))), h('span', null, role(id)))))));
    const turns = (page.agent ? 1 : p.steps) + (p.prep === 'facts' ? 1 : 0);
    under.replaceChildren(h('p.soft.small', {style: 'margin-top:12px'}, page.agent ? `Chỉ chạy ${role(page.agent)}, ${turns} lượt Claude.` : `Chạy cả nhóm, ${turns} lượt Claude. Chạm một agent để chạy riêng.`),
      ...(page.agent ? [h('button.link', {onclick: () => open({name: 'prompt', preset: p, agent: page.agent})}, 'Xem prompt của agent này')] : []));
    go.replaceChildren(pic(ART.icon('play')), page.agent ? 'Chạy agent này' : 'Chạy cả nhóm');
  };

  const field = f => {
    const id = 'f-' + f.name, set = v => { page.values[f.name] = v; };
    const name = h('label', {for: id}, f.label + (f.required ? '' : ' (không bắt buộc)'));
    if (f.strict && f.options.length > 4) {
      const sel = h('select', {id, onchange: e => set(e.target.value)}, f.options.map(o => h('option', {value: o.value}, o.label)));
      sel.value = page.values[f.name];
      return h('div.field', null, name, sel);
    }
    const picks = h('div.picks', {role: 'group', 'aria-label': f.label});
    const input = !f.strict && h(f.long ? 'textarea' : 'input', {id, placeholder: f.hint, autocomplete: 'off', oninput: e => { set(e.target.value); mark(); }});
    const mark = () => { for (const b of picks.children) b.setAttribute('aria-pressed', String(b.dataset.v === page.values[f.name])); };
    picks.append(...f.options.map(o => h('button', {'data-v': o.value, onclick: () => { set(o.value); if (input) input.value = o.value; mark(); }}, o.label)));
    if (input) input.value = page.values[f.name];
    mark();
    return h('div.field', null, name, input, f.options.length > 0 && picks);
  };
  const note = h('textarea', {id: 'f-note', placeholder: 'Bối cảnh, vị thế đang có, điều cần tập trung', oninput: e => { page.note = e.target.value; }});
  note.value = page.note || '';

  const models = h('div.seg', null, MODELS.map(([id, name, hint]) => h('button', {'aria-pressed': String(id === page.model), onclick: e => {
    page.model = id; memory.set('model', id); for (const b of models.children) b.setAttribute('aria-pressed', String(b === e.currentTarget));
  }}, name, h('small', null, hint))));

  const effortText = h('p.small.soft', {style: 'margin-top:10px', 'aria-live': 'polite'});
  const effort = h('div.effort', {role: 'radiogroup', 'aria-label': 'Mức suy nghĩ'}, EFFORTS.map(([id, name], i) => {
    const bar = h('i'); bar.style.height = 18 + i * 17 + 'px';
    return h('button', {role: 'radio', onclick: () => { page.effort = id; memory.set('effort', id); drawEffort(); }}, bar, h('span', null, name));
  }));
  const drawEffort = () => {
    const k = EFFORTS.findIndex(e => e[0] === page.effort);
    [...effort.children].forEach((b, i) => { b.className = i <= k ? 'on' : ''; b.setAttribute('aria-checked', String(i === k)); });
    effortText.textContent = EFFORTS[k][2];
  };

  const error = h('p.error', {role: 'alert', hidden: true});
  const go = h('button.go', {onclick: async () => {
    const missing = p.fields.find(f => f.required && !(page.values[f.name] || '').trim());
    if (missing) { error.textContent = 'Cần điền: ' + missing.label; error.hidden = false; document.getElementById('f-' + missing.name)?.focus(); return; }
    go.disabled = true; error.hidden = true;
    try {
      const {id} = await api('runs', {preset: p.name, agent: page.agent || null, values: page.values, note: page.note || '', model: page.model, effort: page.effort});
      stack = [{name: 'runs'}]; open({name: 'run', id});
    } catch (e) { error.textContent = e.message; error.hidden = false; go.disabled = false; }
  }});
  paint(backLink(), h('div.top.split', null, h('div', null, h('h1', null, p.title), h('p', null, p.blurb)), diagram(p.layers)),
    h('section', null, h('h2', null, 'Ai làm việc'), flow, under),
    h('section', null, h('h2', null, 'Đề bài'), p.fields.map(field), h('div.field', null, h('label', {for: 'f-note'}, 'Yêu cầu thêm (không bắt buộc)'), note)),
    h('section', null, h('h2', null, 'Model Claude'), models),
    h('section', null, h('h2', null, 'Mức suy nghĩ'), effort, effortText),
    h('div.bar', null, error, go));
  drawFlow(); drawEffort();
}

async function prompt(page) {
  paint(backLink(), h('p.empty', null, 'Đang ghép prompt…'));
  try {
    const {text} = await api(`prompt/${page.preset.name}/${page.agent}`);
    if (!alive(page)) return;
    paint(backLink(), h('div.top', null, h('h1', null, page.preset.agents.find(a => a.id === page.agent).role), h('p', null, 'STANDARDS.md đứng đầu, tiếp theo là vai trò trong preset.')), h('pre.prompt', null, text));
  } catch (e) { fail(page, e); }
}

/* ---------- phiên chạy ---------- */
const span = (a, b) => {
  const s = Math.max(0, Math.round(((b ? new Date(b) : new Date()) - new Date(a)) / 1000));
  return s < 60 ? s + ' giây' : s < 3600 ? Math.floor(s / 60) + ' phút' : Math.floor(s / 3600) + ' giờ ' + Math.floor(s % 3600 / 60) + ' phút';
};
const stamp = t => new Date(t).toLocaleString('vi-VN', {hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit'});
const tier = r => `${MODELS.find(m => m[0] === r.model)[1]}, ${EFFORTS.find(e => e[0] === r.effort)[1]}`;
const later = (page, fn) => { timer = setTimeout(() => alive(page) && fn(page), document.hidden ? 15000 : 4000); };
function fail(page, e) {
  if (!alive(page)) return;
  paint(backLink(), h('div.empty', null, h('p', null, e.message), h('button.link', {onclick: () => show(page)}, 'Thử lại')));
}

async function runs(page) {
  if (!page.loaded) paint(h('p.empty', null, 'Đang tải…'));
  try {
    const res = await api('runs');
    if (!alive(page)) return;
    page.loaded = true; quota = res.quota;
    paint(h('div.top', null, h('h1', null, 'Phiên chạy'), quotaBars()),
      res.runs.length ? res.runs.map(r => h('button.row', {onclick: () => open({name: 'run', id: r.id})}, pic(ART.icon(MARK[r.status]), 'mark.' + r.status),
        h('h2', null, r.subject || r.title), h('span.state.' + r.status, null, r.status === 'running' ? `${r.done}/${r.total}` : STATE[r.status]),
        h('p.small.soft', null, `${r.title}${r.agent_role ? ', ' + r.agent_role : ''}. ${tier(r)}. ${stamp(r.created)}`)))
        : h('div.empty', null, pic(ART.scene('empty'), 'sceneBox'), 'Chưa có phiên nào. Chọn một nhóm agent để bắt đầu.'));
    if (res.runs.some(r => r.status === 'running')) later(page, runs);
  } catch (e) { fail(page, e); }
}

async function run(page) {
  if (!page.live?.isConnected) paint(backLink(), h('p.empty', null, 'Đang tải…'));
  try {
    const r = await api('runs/' + page.id);
    if (!alive(page)) return;
    page.loaded = true; quota = r.quota; page.logs ??= new Set();
    const act = path => async e => { e.currentTarget.disabled = true; try { await api(`runs/${r.id}/${path}`, {}); } catch (x) { fail(page, x); return; } setTimeout(() => alive(page) && show(page), 900); };
    const final = r.steps.find(s => s.id === r.finals.at(-1));
    const step = s => {
      const last = s.log.at(-1);
      return h('div.step', null,
        h('header', null, pic(ART.icon(MARK[s.status]), 'mark.' + s.status), h('h2', null, s.role), h('span.state.small.num.' + s.status, null, s.started && s.status !== 'waiting' ? `${STATE[s.status]}, ${span(s.started, s.ended)}` : STATE[s.status])),
        s.error ? h('p.bad', null, s.error) : s.status === 'running' ? h('p', null, last ? last.text : 'Đang suy nghĩ…') : s.status === 'done' && s.summary ? h('p', null, s.summary) : null,
        h('div.acts', null, s.report && s.status === 'done' && h('button.link', {onclick: () => open({name: 'report', run: r.id, step: s.id})}, 'Đọc báo cáo'),
          s.log.length > 0 && h('button.link', {'data-log': s.id, onclick: () => { page.logs.has(s.id) ? page.logs.delete(s.id) : page.logs.add(s.id); clearTimeout(timer); run(page); }}, page.logs.has(s.id) ? 'Ẩn nhật ký' : 'Nhật ký')),
        page.logs.has(s.id) && h('ul.log', null, s.log.map(l => h('li.num', null, h('span', null, l.t.slice(11, 16)), l.text))));
    };
    if (!page.live?.isConnected) {
      page.live = h('div'); page.scene = h('div'); page.shown = '';
      paint(backLink(), h('div.top', null, h('h1', null, r.subject || r.title), h('p', null, `${r.title}${r.agent_role ? ', ' + r.agent_role : ''}. ${tier(r)}.`)), page.scene, page.live);
    }
    if (page.shown !== r.status) { page.shown = r.status; page.scene.replaceChildren(pic(ART.scene(r.status), 'sceneBox')); }
    page.live.replaceChildren(
      h('section', null, h('h2.' + r.status, null, r.status === 'running' ? `Đang chạy, xong ${r.done}/${r.total} bước, ${span(r.created)}` : `${STATE[r.status]} lúc ${stamp(r.ended)}`),
        h('div.meter', null, r.steps.map(s => h('i.' + s.status)))),
      h('section', null, r.steps.map(step)),
      h('div.bar', null, r.status === 'running' ? h('button.go.plain', {onclick: act('stop')}, pic(ART.icon('pause')), 'Dừng phiên')
        : r.status === 'done' ? h('button.go', {onclick: () => open({name: 'report', run: r.id, step: final.id})}, pic(ART.icon('doc')), 'Đọc báo cáo cuối')
        : h('button.go', {onclick: act('resume')}, pic(ART.icon('play')), 'Chạy tiếp từ bước dở')));
    if (r.status === 'running') later(page, run);
  } catch (e) { fail(page, e); }
}

async function report(page) {
  paint(backLink(), h('p.empty', null, 'Đang mở báo cáo…'));
  try {
    const r = await api(`runs/${page.run}/report/${page.step}`);
    if (!alive(page)) return;
    const art = h('article');
    art.innerHTML = r.html; // máy chủ render Markdown với HTML thô bị tắt
    for (const t of art.querySelectorAll('table')) { const w = h('div.scroll'); t.replaceWith(w); w.append(t); }
    for (const a of art.querySelectorAll('a')) a.addEventListener('click', e => { e.preventDefault(); if (/^https?:/.test(a.href)) tg?.openLink ? tg.openLink(a.href) : window.open(a.href, '_blank', 'noopener'); });
    paint(backLink(), h('div.top', null, h('p', {style: 'margin:0'}, r.role)), art);
  } catch (e) { fail(page, e); }
}

const MARK = {running: 'pulse', queued: 'clock', waiting: 'clock', done: 'check', failed: 'cross', stopped: 'pause'};
const PAGES = {teams, setup, prompt, runs, run, report};
const theme = () => {
  document.documentElement.dataset.theme = tg?.initData ? tg.colorScheme : matchMedia('(prefers-color-scheme:dark)').matches ? 'dark' : 'light';
  try { const s = getComputedStyle(document.documentElement); tg?.setHeaderColor(s.getPropertyValue('--main').trim()); tg?.setBackgroundColor(s.getPropertyValue('--bg').trim()); } catch { /* Telegram bản cũ */ }
};
(async () => {
  tg?.ready(); tg?.expand(); theme(); tg?.onEvent('themeChanged', theme); tg?.BackButton?.onClick(back);
  tabs.children[0].prepend(pic(ART.icon('team'))); tabs.children[1].prepend(pic(ART.icon('pulse')));
  for (const b of tabs.children) b.onclick = () => { stack = []; open({name: b.dataset.tab}); };
  try {
    data = await api('catalog');
    quota = (await api('runs')).quota;
  } catch (e) { paint(h('p.empty', null, e.message)); return; }
  open({name: 'teams'});
  const id = new URLSearchParams(location.search).get('run');
  if (id) { stack = [{name: 'runs'}]; open({name: 'run', id}); }
})();
}
