'use strict';
/* Vẽ khối chart, stats và bảng trong báo cáo. Dữ liệu do agent viết: chỉ đi qua textContent và số, không thành HTML. */
const CHARTS = (h, svg) => {
  const fmt = (v, d) => v == null ? 'thiếu số' : v.toLocaleString('vi-VN', d == null ? {maximumFractionDigits: Math.abs(v) >= 1000 ? 2 : 3} : {minimumFractionDigits: d, maximumFractionDigits: d});
  const mark = (tag, props, text) => { const el = svg(tag, props); if (text != null) el.textContent = text; return el; };
  const wide = text => text.length * 6.7; // bề rộng ước tính của chữ 11px, đủ để tránh đè
  const slot = i => 'c' + (i % 5 + 1);
  const key = (cls, name, value) => h('span.key', null, h('i', {class: cls}), name, value);

  function ticks(lo, hi, n = 4) {
    const raw = (hi - lo) / n, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].find(k => k * p >= raw * .999) * p;
    const from = Math.floor(lo / step + 1e-9), to = Math.ceil(hi / step - 1e-9);
    const at = Array.from({length: to - from + 1}, (_, i) => (from + i) * step);
    const digits = [0, 1, 2, 3, 4, 5].find(d => at.every(v => Math.abs(v * 10 ** d - Math.round(v * 10 ** d)) < 1e-6)) ?? 6;
    return {at, digits};
  }

  /* line, column, candle: chung trục, vạch tham chiếu, vùng giá và dòng đọc số khi chạm */
  function plane(c, W) {
    const {type, labels} = c, series = c.series || [], lines = c.lines || [], bands = c.bands || [], n = labels.length;
    const vals = [...series.flatMap(s => s.values), ...(c.ohlc || []).flat(), ...lines.map(l => l.value), ...bands.flatMap(b => [b.from, b.to])].filter(v => v != null);
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (type === 'column') { lo = Math.min(0, lo); hi = Math.max(0, hi); }
    if (lo === hi) { const pad = Math.abs(lo) * .02 || 1; lo -= pad; hi += pad; }
    const {at, digits} = ticks(lo, hi);
    lo = at[0]; hi = at.at(-1);
    const names = at.map(v => fmt(v, digits)), right = Math.max(...names.map(wide)) + 8;
    const H = 220, top = 10, bottom = 24, X1 = W - right, Y = v => top + (hi - v) / (hi - lo) * (H - top - bottom);
    const band = X1 / n, X = i => type === 'line' && n > 1 ? 5 + i * (X1 - 10) / (n - 1) : band * (i + .5);
    const el = svg('svg', {viewBox: `0 0 ${W} ${H}`, class: 'plot', tabindex: 0, role: 'img', 'aria-label': `${c.title}. Dùng phím mũi tên để đọc từng điểm, hoặc mở bảng số bên dưới.`});
    at.forEach((v, i) => el.append(mark('path', {class: 'grid', d: `M0 ${Y(v)}H${X1}`}), mark('text', {x: X1 + 6, y: Y(v) + 4}, names[i])));
    let last = -99;
    const every = Math.max(1, Math.ceil(n / Math.max(1, Math.floor(X1 / (Math.max(...labels.map(wide)) + 16)))));
    for (let i = 0; i < n; i += every) {
      const w = wide(labels[i]), x = Math.max(0, Math.min(X1 - w, X(i) - w / 2));
      if (x < last + 8) continue;
      el.append(mark('text', {x, y: H - 6}, labels[i])); last = x + w;
    }
    const tags = [];
    for (const b of bands) {
      const y1 = Y(Math.max(b.from, b.to)), y2 = Y(Math.min(b.from, b.to));
      el.append(mark('rect', {class: 'band', x: 0, y: y1, width: X1, height: Math.max(2, y2 - y1)}));
      tags.push([y1 + 12, `${b.name} ${fmt(Math.min(b.from, b.to))}–${fmt(Math.max(b.from, b.to))}`]);
    }
    const drawLine = (s, cls) => {
      let d = '', pen = false;
      s.values.forEach((v, i) => { if (v == null) { pen = false; return; } d += `${pen ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`; pen = true; });
      if (cls === 'c1' && series.length === 1 && !s.values.includes(null) && n > 1) el.append(mark('path', {class: 'wash ' + cls, d: `${d}L${X(n - 1)} ${H - bottom}L${X(0)} ${H - bottom}Z`}));
      el.append(mark('path', {class: 'stroke ' + cls, d}));
      const end = s.values.findLastIndex(v => v != null);
      el.append(mark('circle', {class: 'point ' + cls, cx: X(end), cy: Y(s.values[end]), r: 4}));
    };
    const over = type === 'candle' ? 1 : 0; // xanh, đỏ của nến là tăng giảm, nên đường MA lấy màu từ ô thứ hai
    if (type === 'column') {
      const room = Math.min(24 * series.length + 2 * (series.length - 1), band * .76), w = (room - 2 * (series.length - 1)) / series.length;
      series.forEach((s, k) => s.values.forEach((v, i) => {
        if (v == null) return;
        const x = X(i) - room / 2 + k * (w + 2), y0 = Y(0), y = Y(v), r = Math.min(4, w / 2, Math.abs(y - y0)), q = v < 0 ? -1 : 1;
        el.append(mark('path', {class: `fill ${slot(k)}`, 'data-i': i, d: `M${x} ${y0}V${y + q * r}Q${x} ${y} ${x + r} ${y}H${x + w - r}Q${x + w} ${y} ${x + w} ${y + q * r}V${y0}Z`}));
      }));
      el.append(mark('path', {class: 'axis', d: `M0 ${Y(0)}H${X1}`}));
    }
    if (type === 'candle') c.ohlc.forEach(([o, hh, l, cl], i) => {
      const x = X(i), w = Math.max(1.5, Math.min(12, band * .66)), up = cl >= o, y = Y(Math.max(o, cl)), size = Math.max(1.2, Math.abs(Y(o) - Y(cl)));
      el.append(mark('path', {class: 'wick ' + (up ? 'up' : 'down'), d: `M${x} ${Y(hh)}V${y}M${x} ${y + size}V${Y(l)}`}),
        mark('rect', {class: 'body ' + (up ? 'up' : 'down'), x: x - w / 2, y, width: w, height: size}));
    });
    for (const l of lines) { el.append(mark('path', {class: 'ref', d: `M0 ${Y(l.value)}H${X1}`})); tags.push([Y(l.value) - 5, `${l.name} ${fmt(l.value)}`]); }
    if (type !== 'column') series.forEach((s, i) => drawLine(s, slot(i + over)));
    tags.sort((a, b) => a[0] - b[0]).forEach((t, i) => { t[0] = Math.max(t[0], 11, i ? tags[i - 1][0] + 14 : 0); });
    for (let i = tags.length - 1, floor = H - bottom - 4; i >= 0; i--, floor = tags[i + 1][0] - 14) tags[i][0] = Math.min(tags[i][0], floor);
    for (const [y, text] of tags) el.append(mark('text', {class: 'tag', x: 4, y}, text));

    const cross = mark('path', {class: 'cross', d: ''}), dots = h('div.read.num', {'aria-live': 'off'});
    el.append(cross);
    const read = i => {
      const rows = type === 'candle' ? ['Mở', 'Cao', 'Thấp', 'Đóng'].map((t, k) => h('span.key', null, t, h('b', null, fmt(c.ohlc[i][k])))) : [];
      dots.replaceChildren(h('span.when', null, labels[i]), ...rows, ...series.map((s, k) => key(slot(k + over), series.length > 1 || over ? s.name : '', h('b', null, fmt(s.values[i])))));
    };
    let now = n - 1;
    const go = (i, show = true) => { now = Math.max(0, Math.min(n - 1, i)); read(now); cross.setAttribute('d', show ? `M${X(now)} ${top}V${H - bottom}` : ''); };
    const aim = e => { const b = el.getBoundingClientRect(), x = (e.clientX - b.left) * W / b.width; go(type === 'line' && n > 1 ? Math.round((x - 5) / ((X1 - 10) / (n - 1))) : Math.floor(x / band)); };
    el.addEventListener('pointerdown', aim); el.addEventListener('pointermove', aim);
    el.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') go(n - 1, false); });
    el.addEventListener('blur', () => go(n - 1, false));
    el.addEventListener('keydown', e => { const d = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (d) { e.preventDefault(); go(now + d); } });
    go(n - 1, false);
    return [dots, el];
  }

  function bar(c) {
    const v = c.series[0].values, max = Math.max(0, ...v), min = Math.min(0, ...v), span = max - min || 1, zero = -min / span * 100, both = min < 0;
    return [h('div.hbars.num', null, c.labels.map((name, i) => {
      const fill = h('i', {class: both ? v[i] < 0 ? 'neg' : 'pos' : 'c1'}), size = Math.abs(v[i] || 0) / span * 100;
      fill.style.cssText = `left:${v[i] < 0 ? zero - size : zero}%;width:${size}%`;
      return h('div', null, h('span', null, name), h('b', null, fmt(v[i])), h('div.track', null, fill));
    }))];
  }
  function split(c) {
    const v = c.series[0].values, sum = v.reduce((a, b) => a + b, 0), pct = v.map(x => x / sum * 100);
    return [h('div.split100', null, v.map((x, i) => { if (!x) return null; const el = h('i', {class: slot(i)}, pct[i] >= 13 ? fmt(pct[i], 0) + '%' : ''); el.style.flexGrow = pct[i]; return el; })),
      h('div.read.wrap.num', null, c.labels.map((name, i) => key(slot(i), name, h('b', null, `${fmt(v[i])}${c.unit === '%' ? '' : ` (${fmt(pct[i], 1)}%)`}`))))];
  }
  function range(c) {
    const lines = c.lines || [], all = [...c.rows.flatMap(r => [r.low, r.high]), ...lines.map(l => l.value)];
    let lo = Math.min(...all), hi = Math.max(...all);
    const pad = (hi - lo) * .04 || 1; lo -= pad; hi += pad;
    const at = x => (x - lo) / (hi - lo) * 100;
    return [lines.length > 0 && h('div.read.wrap.num', null, lines.map(l => key('refkey', l.name, h('b', null, fmt(l.value))))),
      h('div.ranges.num', null, c.rows.map(r => {
        const fill = h('i.c1'), mid = h('i.mid'), marks = lines.map(l => { const m = h('i.now'); m.style.left = at(l.value) + '%'; return m; });
        fill.style.cssText = `left:${at(r.low)}%;width:${Math.max(.8, at(r.high) - at(r.low))}%`; mid.style.left = at(r.mid) + '%';
        return h('div', null, h('span', null, r.name), h('b', null, fmt(r.mid)), h('div.track', null, fill, mid, marks), h('small', null, `${fmt(r.low)} – ${fmt(r.high)}`));
      }))];
  }
  function heat(c) {
    const max = Math.max(...c.series.flatMap(s => s.values.map(v => Math.abs(v || 0)))) || 1;
    return [h('div.scroll', null, h('table.heat', null, h('thead', null, h('tr', null, h('th'), c.labels.map(l => h('th', {scope: 'col'}, l)))),
      h('tbody', null, c.series.map(s => h('tr', null, h('th', {scope: 'row'}, s.name), s.values.map(v => {
        const td = h('td', null, v == null ? '' : fmt(v));
        if (v) td.style.background = `color-mix(in oklab, var(${v > 0 ? '--pos' : '--neg'}) ${Math.round(10 + Math.abs(v) / max * 48)}%, var(--bg))`;
        return td;
      }))))))];
  }

  function numbers(c) {
    const ohlc = c.type === 'candle', series = c.series || [];
    const head = c.type === 'range' ? ['', 'Thấp', 'Giữa', 'Cao'] : ['', ...(ohlc ? ['Mở', 'Cao', 'Thấp', 'Đóng'] : []), ...series.map(s => s.name)];
    const rows = c.type === 'range' ? c.rows.map(r => [r.name, r.low, r.mid, r.high]) : c.labels.map((l, i) => [l, ...(ohlc ? c.ohlc[i] : []), ...series.map(s => s.values[i])]);
    return h('table', null, h('thead', null, h('tr', null, head.map(t => h('th', {scope: 'col'}, t)))), h('tbody', null, rows.map(r => h('tr', null, r.map((v, i) => h('td', null, i ? fmt(v) : v))))));
  }
  function chart(c, W) {
    const draw = {line: plane, column: plane, candle: plane, bar, split, range, heat}[c.type];
    if (!draw) throw new Error('loại biểu đồ lạ');
    const more = h('details', {ontoggle: () => { if (more.open && !more.querySelector('table')) more.append(table(numbers(c))); }}, h('summary', null, 'Xem bảng số'));
    return h('figure.chart', null, h('figcaption', null, h('b', null, c.title), c.unit && h('small', null, 'Đơn vị: ' + c.unit)),
      draw(c, W), h('small.from', null, 'Nguồn: ' + c.source), !['heat', 'range'].includes(c.type) && more);
  }

  function stats(items) {
    return h('div.stats', null, items.map(x => {
      const t = x.trend || [], lo = Math.min(...t), hi = Math.max(...t);
      const line = t.length > 1 && svg('svg', {viewBox: '0 0 100 28', class: 'trend', preserveAspectRatio: 'none', 'aria-hidden': 'true'});
      if (line) line.append(svg('path', {d: 'M' + t.map((v, i) => `${(i / (t.length - 1) * 100).toFixed(1)} ${(hi === lo ? 14 : 26 - (v - lo) / (hi - lo) * 24).toFixed(1)}`).join('L')}));
      return h('div.stat', null, h('span', null, x.label), h('b', {class: x.delta ? null : x.tone || null}, x.value),
        x.delta && h('em', {class: x.tone || null}, ({up: '▲ ', down: '▼ '}[x.tone] || '') + x.delta), line, x.note && h('small', null, x.note));
    }));
  }

  /* Bảng: cột số canh phải, số có dấu + - được tô, chạm tiêu đề để xếp */
  const NUM = /^([+\-−–]?)\s*(\d[\d.,]*)\s*(%|[^\d\s][^\d]{0,12})?$/;
  function parse(text) {
    const m = NUM.exec(text.trim());
    if (!m) return null;
    let d = m[2];
    if (d.includes(',') && d.includes('.')) d = d.lastIndexOf(',') > d.lastIndexOf('.') ? d.replace(/\./g, '').replace(',', '.') : d.replace(/,/g, '');
    else if (d.includes(',')) d = d.replace(',', '.');
    else if (/^\d{1,3}(\.\d{3})+$/.test(d)) d = d.replace(/\./g, '');
    const v = +d;
    return Number.isFinite(v) ? {v: m[1] && m[1] !== '+' ? -v : v, sign: m[1], unit: (m[3] || '').trim()} : null;
  }
  function table(t) {
    const body = t.tBodies[0], rows = body ? [...body.rows] : [], heads = [...(t.tHead?.rows[0]?.cells || [])];
    heads.forEach((th, i) => {
      const cells = rows.map(r => r.cells[i]).filter(Boolean), got = cells.map(td => parse(td.textContent));
      const filled = cells.filter(td => /\d/.test(td.textContent)).length, ok = got.filter(Boolean);
      const numeric = i > 0 && ok.length > 0 && ok.length >= filled * .6;
      if (numeric) { th.classList.add('n'); cells.forEach((td, k) => { td.classList.add('n'); if (got[k]?.sign && got[k].v) td.classList.add(got[k].v < 0 ? 'down' : 'up'); }); }
      if (rows.length < 4 || !(i === 0 || numeric && new Set(ok.map(x => x.unit)).size === 1)) return;
      const sort = h('button', {onclick: () => {
        const desc = th.getAttribute('aria-sort') !== (numeric ? 'descending' : 'ascending') === numeric;
        for (const x of heads) x.removeAttribute('aria-sort');
        th.setAttribute('aria-sort', desc ? 'descending' : 'ascending');
        const val = r => numeric ? parse(r.cells[i]?.textContent || '')?.v : r.cells[i]?.textContent.trim() || undefined;
        body.append(...[...rows].sort((a, b) => {
          const x = val(a), y = val(b);
          if (x === undefined || y === undefined) return (x === undefined) - (y === undefined); // ô thiếu số luôn ở cuối
          return (numeric ? x - y : x.localeCompare(y, 'vi', {numeric: true})) * (desc ? -1 : 1);
        }));
      }});
      if (!th.textContent.trim()) return;
      sort.append(...th.childNodes); th.append(sort);
    });
    const box = h('div.scroll', {tabindex: 0, role: 'region', 'aria-label': 'Bảng số liệu'});
    if (t.parentNode) t.replaceWith(box);
    box.append(t);
    return box;
  }

  function report(art, W) {
    for (const t of art.querySelectorAll('table')) table(t);
    for (const code of art.querySelectorAll('pre>code.language-chart,pre>code.language-stats')) {
      const pre = code.parentNode;
      try {
        const data = JSON.parse(code.textContent);
        pre.replaceWith(code.classList.contains('language-stats') ? stats(data) : chart(data, W));
      } catch { pre.replaceWith(h('details.broken', null, h('summary', null, 'Không vẽ được hình này. Xem dữ liệu gốc'), h('pre', null, code.textContent))); }
    }
  }
  return {report};
};
