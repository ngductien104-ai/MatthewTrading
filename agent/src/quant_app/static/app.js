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

async function api(path, body, raw) {
  let res;
  try {
    res = await fetch('api/' + path, {method: body ? 'POST' : 'GET', body: raw ? body : body && JSON.stringify(body),
      headers: {Authorization: 'tma ' + (tg?.initData || ''), 'Content-Type': 'application/json'}});
  } catch { throw new Error('Không nối được máy của anh. Kiểm tra cửa sổ QuantTrading còn mở không.'); }
  // Cloudflare trả 502/530 khi đường hầm cũ đã đóng: địa chỉ này không sống lại, bấm Thử lại cũng vô ích.
  if (res.status === 502 || res.status === 530) throw new Error('App trên máy vừa khởi động lại nên địa chỉ đã đổi. Đóng cửa sổ này rồi mở lại bằng nút QuantTrading cạnh ô nhập tin. Phiên và báo cáo vẫn còn trong tab Phiên chạy.');
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof json.detail === 'string' ? json.detail : 'Máy chủ báo lỗi ' + res.status);
  return json;
}

/* ---------- điều hướng ---------- */
function show(page) {
  clearTimeout(timer);
  const root = ['home', 'teams', 'runs'].includes(page.name);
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
  if (sheetEl) { sheetEl.close(); return; }
  if (stack.length < 2) stack = [{name: 'home'}]; else stack.pop();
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

/* ---------- bảng trượt từ dưới lên ---------- */
let sheetEl = null;
function sheet(title, body, foot) {
  const el = h(foot ? 'dialog.sheet.tall' : 'dialog.sheet', {'aria-label': title, tabindex: -1, onclick: e => { if (e.target === el) el.close(); }},
    h('header', null, h('h2', null, title), h('button.close', {'aria-label': 'Đóng', onclick: () => el.close()}, pic(ART.icon('cross')))), body, foot);
  el.addEventListener('close', () => { el.remove(); sheetEl = null; if (tabs.hidden) return; tg?.BackButton?.hide(); });
  document.body.append(el);
  sheetEl = el; el.showModal(); el.focus({preventScroll: true}); tg?.BackButton?.show();
  return el;
}

/* ---------- trang chủ: ô hỏi ---------- */
const MAX_AGENTS = 4, MAX_FILES = 8, MAX_MB = 25;
const ACCEPT = '.pdf,.png,.jpg,.jpeg,.webp,.xlsx,.xls,.csv,.docx,.pptx,.txt,.md,.json,.html';
const draft = {text: '', files: [], team: null, agents: [], values: {}, model: 'sonnet', effort: 'medium', topic: 'Cổ phiếu'};
const preset = name => data.presets.find(p => p.name === name);
const roleOf = ([p, a]) => preset(p).agents.find(x => x.id === a).role;
function loadDraft() {
  draft.model = memory.get('model', 'sonnet'); draft.effort = memory.get('effort', 'medium');
  try {
    const old = JSON.parse(memory.get('pick', '{}'));
    if (preset(old.team)) draft.team = old.team;
    else draft.agents = (old.agents || []).filter(([p, a]) => preset(p)?.agents.some(x => x.id === a)).slice(0, MAX_AGENTS);
  } catch { /* lựa chọn cũ hỏng: bắt đầu trống */ }
}
function pick(team, agents) {
  draft.team = team; draft.agents = agents;
  memory.set('pick', JSON.stringify({team, agents}));
}
const picked = () => draft.team ? preset(draft.team).title : draft.agents.length > 1 ? draft.agents.length + ' agent' : draft.agents.length ? roleOf(draft.agents[0]) : 'Chọn agent';
const used = () => draft.team ? [preset(draft.team)] : [...new Set(draft.agents.map(a => a[0]))].map(preset);
function cost() {
  if (!draft.team && !draft.agents.length) return 'Chọn một nhóm, hoặc tích tối đa 4 agent.';
  const facts = used().some(p => p.prep === 'facts');
  const turns = (draft.team ? preset(draft.team).steps : draft.agents.length + (draft.agents.length > 1 ? 1 : 0)) + (facts ? 1 : 0);
  return `${turns} lượt Claude.` + (facts ? ' Đọc BCTC gốc trước nếu hỏi về doanh nghiệp.' : '') + (draft.agents.length > 1 ? ' Có bước tổng hợp cuối.' : '');
}

const TOPICS = {
  'Cổ phiếu': ['chart', [
    ['HPG: vùng mua, điểm dừng lỗ và mục tiêu trên khung ngày và tuần', 'technical_analysis_panel'],
    ['Có nên mua MWG ở giá hiện tại không?', 'investment_committee'],
    ['Phân tích cơ bản FPT và định giá hợp lý cho 12 tháng tới', 'fundamental_research_team'],
    ['Tuần tới có sự kiện doanh nghiệp nào đáng chú ý?', 'event_driven_task_force']]],
  'Thị trường': ['candles', [
    ['Tổng kết phiên gần nhất: dòng tiền, ngành dẫn dắt, khối ngoại', 'vn_market_daily_brief', () => ({session: new Date().getHours() >= 15 ? 'close' : 'morning'})],
    ['Ngành nào đang hút tiền và ngành nào nên tránh?', 'sector_rotation_team'],
    ['Tâm lý nhà đầu tư đang hưng phấn hay sợ hãi?', 'sentiment_intelligence_team']]],
  'Vĩ mô': ['globe', [
    ['Kịch bản VN-Index trong 3 tháng tới và tỷ trọng cổ phiếu phù hợp', 'macro_strategy_forum'],
    ['Lãi suất và USD/VND sẽ đi về đâu trong quý tới?', 'macro_rates_fx_desk'],
    ['Căng thẳng địa chính trị nào tác động mạnh nhất tới Việt Nam lúc này?', 'geopolitical_war_room']]],
  'Danh mục': ['pie', [
    ['Soát xét danh mục theo file sao kê đính kèm', 'portfolio_review_board'],
    ['Phân bổ ETF trong nước cho khẩu vị cân bằng', 'etf_allocation_desk'],
    ['Rủi ro sụt giảm lớn nhất của danh mục trong file đính kèm là gì?', 'risk_committee']]],
  'Hàng hoá': ['barrel', [
    ['Vàng thế giới 3 tháng tới: cung cầu và vùng giá', 'commodity_research_team_VN', () => ({commodity: 'gold'})],
    ['Dầu thô ảnh hưởng thế nào tới cổ phiếu dầu khí Việt Nam?', 'commodity_research_team_VN', () => ({commodity: 'oil_crude'})],
    ['Bitcoin đang ở đâu trong chu kỳ?', 'crypto_research_lab']]]};

function pickAgents(done) {
  let find = '', cat = 'Tất cả';
  const opened = new Set(used().filter(() => draft.agents.length).map(p => p.name));
  const list = h('div.options'), count = h('p.small.soft', {'aria-live': 'polite'});
  const has = (p, a) => draft.agents.some(x => x[0] === p && x[1] === a);
  const box = on => pic(on ? ART.icon('check') : '', on ? 'tick.on' : 'tick');
  const say = text => { count.textContent = text || (draft.team || draft.agents.length ? `Đang chọn: ${picked()}. ${cost()}` : cost()); };
  const fill = () => {
    const q = plain(find.trim()), rows = [];
    for (const p of data.presets) {
      if (!q && cat !== 'Tất cả' && p.group !== cat) continue;
      const hits = q ? p.agents.filter(a => plain(a.role).includes(q)) : [];
      if (q && !hits.length && !plain(p.title + p.blurb + p.name).includes(q)) continue;
      const wide = opened.has(p.name) || hits.length > 0, on = draft.team === p.name;
      rows.push(h('div.option', null,
        h('button.group', {role: 'checkbox', 'aria-checked': String(on), 'data-k': p.name, onclick: () => { pick(on ? null : p.name, []); redo(p.name); }},
          box(on), pic(ART.preset(p.name), 'tile.mini'), h('span', null, h('b', null, p.title), h('small', null, `Cả nhóm, ${p.agents.length} agent`))),
        h('button.more', {'aria-expanded': String(wide), 'aria-label': `Từng agent của ${p.title}`, 'data-k': p.name + '+', onclick: () => { opened.has(p.name) ? opened.delete(p.name) : opened.add(p.name); redo(p.name + '+'); }}, pic(ART.icon('down'))),
        wide && h('div.members', null, (hits.length ? hits : p.agents).map(a => {
          const sel = has(p.name, a.id);
          return h('button', {role: 'checkbox', 'aria-checked': String(sel), 'data-k': p.name + '/' + a.id, onclick: () => {
            if (!sel && draft.agents.length >= MAX_AGENTS) { say(`Tối đa ${MAX_AGENTS} agent một lần. Bỏ bớt một agent, hoặc chọn cả nhóm.`); return; }
            pick(null, sel ? draft.agents.filter(x => !(x[0] === p.name && x[1] === a.id)) : [...draft.agents, [p.name, a.id]]); redo(p.name + '/' + a.id);
          }}, box(sel), pic(ART.role(a.role)), h('span', null, a.role));
        }))));
    }
    list.replaceChildren(...(rows.length ? rows : [h('p.empty', null, 'Không có nhóm hay agent nào khớp.')]));
    say();
  };
  const redo = key => { const y = list.scrollTop; fill(); list.scrollTop = y; list.querySelector(`[data-k="${key}"]`)?.focus({preventScroll: true}); };
  const chips = h('div.chips', null, ['Tất cả', ...data.groups].map(g => h('button', {'aria-pressed': String(g === cat), onclick: e => {
    cat = g; for (const b of chips.children) b.setAttribute('aria-pressed', String(b === e.currentTarget)); fill(); list.scrollTop = 0;
  }}, g)));
  const el = sheet('Chọn agent', h('div.findbox', null, h('input', {type: 'search', placeholder: 'Tìm nhóm hoặc agent', 'aria-label': 'Tìm nhóm hoặc agent', oninput: e => { find = e.target.value; fill(); }}), chips, list),
    h('footer', null, count, h('button.go', {onclick: () => el.close()}, 'Xong')));
  el.addEventListener('close', done);
  fill();
  list.querySelector('[aria-checked=true]')?.scrollIntoView({block: 'center'});
}
function pickOne(title, options, key, done) {
  const el = sheet(title, h('div.options', {role: 'radiogroup', 'aria-label': title}, options.map(([id, name, hint], i) =>
    h('button.choice', {role: 'radio', 'aria-checked': String(draft[key] === id), onclick: () => { draft[key] = id; memory.set(key, id); el.close(); }},
      key === 'effort' ? bars(i) : pic(ART.icon({opus: 'crown', sonnet: 'spark', haiku: 'bolt'}[id]), 'tile.mini'),
      h('span', null, h('b', null, name), h('small', null, hint)), draft[key] === id && pic(ART.icon('check'), 'tick.on')))));
  el.addEventListener('close', done);
}
const bars = k => h('span.bars', {'aria-hidden': 'true'}, EFFORTS.map((_, i) => h('i', {class: i <= k ? 'on' : null})));
const mb = n => n < 1048576 ? Math.max(1, Math.round(n / 1024)) + ' KB' : (n / 1048576).toFixed(1).replace('.', ',') + ' MB';

function home(page) {
  const name = tg?.initDataUnsafe?.user?.first_name, hour = new Date().getHours();
  const left = quota.five_hour?.used != null && `quota 5 giờ còn ${Math.max(0, 100 - Math.round(quota.five_hour.used * 100))}%`;
  const day = new Date().toLocaleDateString('vi-VN', {weekday: 'long', day: 'numeric', month: 'numeric'});
  const error = h('p.error', {role: 'alert', hidden: true});
  const warn = text => { error.textContent = text || ''; error.hidden = !text; };
  const grow = () => { text.style.height = 'auto'; text.style.height = Math.min(text.scrollHeight, innerHeight * .38) + 'px'; };
  const text = h('textarea', {id: 'ask', rows: 2, maxlength: 8000, placeholder: 'Hỏi về một mã, thị trường, vĩ mô hoặc danh mục của anh…', 'aria-label': 'Câu hỏi',
    oninput: () => { draft.text = text.value; warn(); grow(); }});
  text.value = draft.text;

  const files = h('div.files'), input = h('input', {type: 'file', multiple: true, accept: ACCEPT, hidden: true, onchange: () => { add([...input.files]); input.value = ''; }});
  const drawFiles = () => {
    files.replaceChildren(...draft.files.map(f => h('span.file', {class: 'file' + (f.id ? '' : ' busy')}, pic(ART.icon(f.id ? 'doc' : 'clock')), h('span', null, f.name), h('small', null, f.id ? mb(f.size) : 'đang tải'),
      h('button', {'aria-label': 'Bỏ ' + f.name, onclick: () => { draft.files = draft.files.filter(x => x !== f); page.drawFiles(); }}, pic(ART.icon('cross'))))));
    send.disabled = draft.files.some(f => !f.id);
  };
  page.drawFiles = drawFiles;
  const add = async list => {
    warn();
    for (const f of list) {
      if (draft.files.length >= MAX_FILES) { warn(`Tối đa ${MAX_FILES} file cho một câu hỏi.`); break; }
      if (f.size > MAX_MB * 1048576) { warn(`${f.name} lớn hơn ${MAX_MB} MB.`); continue; }
      const item = {name: f.name, size: f.size};
      draft.files.push(item); drawFiles();
      try { item.id = (await api('files?name=' + encodeURIComponent(f.name), f, true)).id; }
      catch (e) { draft.files = draft.files.filter(x => x !== item); warn(`${f.name}: ${e.message}`); }
      page.drawFiles();
    }
  };

  const who = h('button.pill.who', {'aria-haspopup': 'dialog', onclick: () => { warn(); pickAgents(draw); }});
  const model = h('button.pill', {'aria-haspopup': 'dialog', onclick: () => pickOne('Model Claude', MODELS, 'model', draw)});
  const think = h('button.pill.think', {'aria-haspopup': 'dialog', onclick: () => pickOne('Mức suy nghĩ', EFFORTS, 'effort', draw)});
  const extra = h('div.extra'), under = h('p.small.soft.cost');
  const draw = () => {
    who.replaceChildren(pic(draft.team ? ART.preset(draft.team) : ART.icon(draft.agents.length === 1 ? 'user' : 'team')), h('span', null, picked()), pic(ART.icon('down')));
    who.classList.toggle('none', !draft.team && !draft.agents.length);
    const k = EFFORTS.findIndex(e => e[0] === draft.effort);
    model.replaceChildren(h('span', null, MODELS.find(m => m[0] === draft.model)[1]), pic(ART.icon('down')));
    model.setAttribute('aria-label', 'Model Claude: ' + model.textContent);
    think.replaceChildren(bars(k), h('span', null, 'Think: ' + (draft.effort === 'xhigh' ? 'Extra' : EFFORTS[k][1])), pic(ART.icon('down')));
    think.setAttribute('aria-label', 'Mức suy nghĩ: ' + EFFORTS[k][1]);
    under.textContent = cost();
    // Vài nhóm có ô phải chọn đúng giá trị (phiên, hàng hoá, phép gieo): không suy ra được từ câu hỏi.
    const fields = used().flatMap(p => p.fields).filter(f => f.strict || f.name === 'pack');
    extra.replaceChildren(...fields.map(f => {
      if (!f.strict) return h('label', null, f.label, h('input', {placeholder: f.hint, value: draft.values.pack || '', oninput: e => { draft.values.pack = e.target.value; }}));
      const sel = h('select', {onchange: e => { draft.values[f.name] = e.target.value; }}, f.options.map(o => h('option', {value: o.value}, o.label)));
      sel.value = draft.values[f.name] ??= f.default;
      return h('label', null, f.label, sel);
    }));
  };

  const send = h('button.send', {'aria-label': 'Gửi câu hỏi', onclick: async () => {
    if (!draft.text.trim()) { warn('Anh nhập câu hỏi trước nhé.'); text.focus(); return; }
    if (!draft.team && !draft.agents.length) { pickAgents(draw); return; }
    send.disabled = true; warn();
    try {
      const {id} = await api('ask', {question: draft.text, team: draft.team, agents: draft.agents, values: draft.values, files: draft.files.map(f => f.id), model: draft.model, effort: draft.effort});
      draft.text = ''; draft.files = [];
      if (!alive(page)) return;
      stack = [{name: 'runs'}]; open({name: 'run', id});
    } catch (e) { warn(e.message); send.disabled = false; }
  }}, pic(ART.icon('send')));

  const ideas = h('div.ideas');
  const fillIdeas = () => ideas.replaceChildren(...TOPICS[draft.topic][1].filter(([, team]) => preset(team)).map(([q, team, values]) => h('button', {onclick: () => {
    pick(team, []); Object.assign(draft.values, values?.()); draft.text = text.value = q; warn(); draw(); grow(); text.focus(); scrollTo({top: 0, behavior: 'smooth'});
  }}, pic(ART.icon('arrow')), h('span', null, q, h('small', null, preset(team).title)))));
  const topics = h('div.topics', null, Object.entries(TOPICS).map(([t, [icon]]) => h('button', {'aria-pressed': String(t === draft.topic), onclick: e => {
    draft.topic = t; for (const b of topics.children) b.setAttribute('aria-pressed', String(b === e.currentTarget)); fillIdeas();
  }}, pic(ART.icon(icon)), t)));

  paint(h('div.top.home', null, themeButton(), h('p.day', null, [day[0].toUpperCase() + day.slice(1), left].filter(Boolean).join(' • ')),
      h('h1', null, h('span', null, `Chào buổi ${hour < 11 ? 'sáng' : hour < 13 ? 'trưa' : hour < 18 ? 'chiều' : 'tối'},`), ' ', h('em', null, name || 'anh')), pic(ART.hero, 'heroBox')),
    h('div.composer', null, h('div.card', null, text, files, extra, input,
      h('div.tools', null, h('button.clip', {'aria-label': 'Đính kèm file', onclick: () => input.click()}, pic(ART.icon('attach'))), who, model, think, send)), error, under),
    topics, ideas);
  draw(); drawFiles(); fillIdeas(); grow();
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
  paint(h('div.top', null, h('h1', null, 'Nhóm agent'), h('p', null, `${data.presets.length} nhóm, ${agents} agent. Chọn để điền đề bài chi tiết và xem prompt.`)),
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
        : h('div.empty', null, pic(ART.scene('empty'), 'sceneBox'), 'Chưa có phiên nào. Đặt câu hỏi ở tab Hỏi để bắt đầu.'));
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
      paint(backLink(), h('div.top', null, h(r.question ? 'h1.ask' : 'h1', null, r.subject || r.title), h('p', null, `${r.title}${r.agent_role ? ', ' + r.agent_role : ''}. ${tier(r)}.`),
        r.question.length > r.subject.length && h('details', null, h('summary', null, 'Xem cả câu hỏi'), h('p.pre', null, r.question)),
        r.files.length > 0 && h('div.files', null, r.files.map(f => h('span.file', null, pic(ART.icon('doc')), h('span', null, f.replace(/^\d+-/, '')))))), page.scene, page.live);
    }
    if (page.shown !== r.status) { page.shown = r.status; page.scene.replaceChildren(pic(ART.scene(r.status), 'sceneBox')); }
    page.live.replaceChildren(
      h('section', null, h('h2.' + r.status, null, r.status === 'running' ? `Đang chạy, xong ${r.done}/${r.total} bước, ${span(r.created)}` : `${STATE[r.status]} lúc ${stamp(r.ended)}`),
        h('div.meter', null, r.steps.map(s => h('i.' + s.status))),
        r.vault ? h('p.small', null, 'Đã lưu vào Obsidian: ' + r.vault) : r.vault_error && h('p.small', null, 'Chưa lưu được vào Obsidian: ' + r.vault_error)),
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
    charts.report(art, Math.min(innerWidth, 760) - 36);
    for (const a of art.querySelectorAll('a')) a.addEventListener('click', e => { e.preventDefault(); if (/^https?:/.test(a.href)) tg?.openLink ? tg.openLink(a.href) : window.open(a.href, '_blank', 'noopener'); });
    paint(backLink(), h('div.top.slim', null, h('p', null, r.role), themeButton()), art);
  } catch (e) { fail(page, e); }
}

const MARK = {running: 'pulse', queued: 'clock', waiting: 'clock', done: 'check', failed: 'cross', stopped: 'pause'};
const PAGES = {home, teams, setup, prompt, runs, run, report};
const LOOKS = [
  ['auto', 'Theo Telegram', 'Xanh vàng, tự sáng hoặc tối theo Telegram.', 'phone'],
  ['light', 'Sáng', 'Xanh vàng trên nền trắng.', 'sun'],
  ['dark', 'Tối', 'Xanh vàng trên nền tối.', 'moon'],
  ['fincept', 'Fincept Terminal', 'Nền đen, chữ ngà, điểm nhấn cam, phông máy.', 'terminal']];
const look = () => { const id = memory.get('look', 'auto'); return LOOKS.some(l => l[0] === id) ? id : 'auto'; };
const theme = () => {
  const auto = tg?.initData ? tg.colorScheme : matchMedia('(prefers-color-scheme:dark)').matches ? 'dark' : 'light';
  document.documentElement.dataset.theme = look() === 'auto' ? auto : look();
  try { const s = getComputedStyle(document.documentElement); tg?.setHeaderColor(s.getPropertyValue('--main').trim()); tg?.setBackgroundColor(s.getPropertyValue('--bg').trim()); } catch { /* Telegram bản cũ */ }
};
const themeButton = () => h('button.looks', {'aria-label': 'Đổi giao diện', 'aria-haspopup': 'dialog', onclick: () => {
  const el = sheet('Giao diện', h('div.options', {role: 'radiogroup', 'aria-label': 'Giao diện'}, LOOKS.map(([id, name, hint, icon]) =>
    h('button.choice', {role: 'radio', 'aria-checked': String(look() === id), onclick: () => { memory.set('look', id); theme(); el.close(); }},
      pic(ART.icon(icon), 'tile.mini.look-' + id), h('span', null, h('b', null, name), h('small', null, hint)), look() === id && pic(ART.icon('check'), 'tick.on')))));
}}, pic(ART.icon('palette')));
const charts = CHARTS(h, svg);
(async () => {
  tg?.ready(); tg?.expand(); theme(); tg?.onEvent('themeChanged', theme); tg?.BackButton?.onClick(back);
  ['spark', 'team', 'pulse'].forEach((n, i) => tabs.children[i].prepend(pic(ART.icon(n))));
  for (const b of tabs.children) b.onclick = () => { stack = []; open({name: b.dataset.tab}); };
  try {
    data = await api('catalog');
    quota = (await api('runs')).quota;
  } catch (e) { paint(h('p.empty', null, e.message)); return; }
  loadDraft();
  open({name: 'home'});
  const id = new URLSearchParams(location.search).get('run');
  if (id) { stack = [{name: 'runs'}]; open({name: 'run', id}); }
})();
}
