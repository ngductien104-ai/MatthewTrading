'use strict';
/* Biểu đồ nến vẽ được: đường xu hướng, kênh giá, hỗ trợ, kháng cự, bars pattern. Dùng cho chủ app vẽ dự báo và cho khách xem lại.
   Toạ độ của hình vẽ là [thứ tự nến, giá]; thứ tự lớn hơn nến cuối là tương lai. `slots` là các mốc giờ trong phiên của khung 15 phút, `room` là số nến tương lai cần chừa. Số liệu chỉ vẽ lên canvas, không thành HTML. */
const BOARD = (h, {bars, slots = null, room = 0, fan = null, drawings = [], edit = false, onchange = () => {}, onselect = () => {}}) => {
  const N = bars.length, AXIS = 54, FOOT = 22, NEED = {line: 2, channel: 3, support: 1, resist: 1, bars: 2};
  const NAMES = {line: 'Đường xu hướng', channel: 'Kênh giá', support: 'Hỗ trợ', resist: 'Kháng cự', bars: 'Bars pattern'};
  const canvas = h('canvas', {class: 'board' + (edit ? ' edit' : ''), tabindex: 0, role: 'img', 'aria-label': edit ? 'Biểu đồ nến để vẽ dự báo' : 'Biểu đồ dự báo giá'}), g = canvas.getContext('2d');
  let list = structuredClone(drawings), tool = '', part = [], picked = -1, cursor = null, W = 0, H = 0, lo = 0, hi = 1, frozen = false;
  const past = [], fingers = new Map();
  const reach = Math.max(N - 1, fan ? N - 1 + fan.length : 0, ...list.map(d => d.t === 'bars' ? d.p[0][0] + (d.b - d.a) * d.kx : d.t === 'support' || d.t === 'resist' ? 0 : Math.max(...d.p.map(p => p[0]))));
  const view = {n: 0, right: 0};
  const fit = () => { const ahead = edit ? Math.max(30, room + 3, reach - N + 6) : Math.max(4, reach - N + 3); view.n = Math.min(N, Math.max(60, ahead * 1.6)) + ahead; view.right = N - 1 + ahead; };
  fit();

  const css = k => getComputedStyle(canvas).getPropertyValue(k).trim();
  const plot = () => W - AXIS, step = () => plot() / view.n;
  const X = i => plot() - (view.right - i) * step(), Y = v => 8 + (hi - v) / (hi - lo) * (H - FOOT - 16);
  const I = x => view.right - (plot() - x) / step(), V = y => hi - (y - 8) / (H - FOOT - 16) * (hi - lo);
  const text = v => v.toLocaleString('vi-VN', {minimumFractionDigits: v < 1000 ? 2 : 0, maximumFractionDigits: v < 1000 ? 2 : 0});
  const day = i => {
    if (i < N) return bars[Math.max(0, i)][0];
    const last = bars[N - 1][0], at = slots ? slots.indexOf(last.slice(11)) + i - N + 1 : 0, d = new Date(last.slice(0, 10) + 'T00:00:00Z');
    if (slots && at < slots.length) return last.slice(0, 11) + slots[at];
    for (let k = slots ? Math.floor(at / slots.length) : i - N + 1; k > 0;) { d.setUTCDate(d.getUTCDate() + 1); if (d.getUTCDay() % 6 && !['01-01', '04-30', '05-01', '09-02'].includes(d.toISOString().slice(5, 10))) k--; } // Tết và nghỉ bù chưa tính
    return d.toISOString().slice(0, 10) + (slots ? ' ' + slots[at % slots.length] : '');
  };
  const short = i => { const [d, t] = day(i).slice(5).split(' '); return d.split('-').reverse().join('/') + (t ? ' ' + t : ''); };

  /* đoạn nến được chép: mỗi nến đổi thành chênh lệch so với giá mở đầu đoạn */
  const pattern = d => {
    let src = bars.slice(d.a, d.b + 1).map(b => b.slice(1, 5));
    if (d.mirror) src = src.reverse().map(([o, hh, l, c]) => [c, hh, l, o]);
    const base = src[0][0], s = d.flip ? -1 : 1;
    src = src.map(([o, hh, l, c]) => { const v = [o, hh, l, c].map(x => (x - base) * s); return d.flip ? [v[0], v[2], v[1], v[3]] : v; });
    const ext = src.reduce((m, r) => [r[1], r[2]].reduce((a, x) => Math.abs(x) > Math.abs(a) ? x : a, m), 0) || base * .01;
    return {rows: src.map((r, k) => [d.p[0][0] + k * d.kx, ...r.map(x => d.p[0][1] + x * d.ky)]), ext};
  };
  const handles = d => {
    if (d.t !== 'bars') return d.p;
    const {rows, ext} = pattern(d);
    return [d.p[0], [rows.at(-1)[0], d.p[0][1] + ext * d.ky]];
  };
  const slope = d => { const [[x1, y1], [x2, y2]] = d.p; return x => x1 === x2 ? y2 : y1 + (y2 - y1) * (x - x1) / (x2 - x1); };

  function range() {
    const from = view.right - view.n, seen = bars.filter((_, i) => i >= from - 1 && i <= view.right + 1), v = seen.flatMap(b => [b[2], b[3]]);
    if (!v.length) v.push(bars[N - 1][2], bars[N - 1][3]);
    if (fan && view.right > N) v.push(...fan.slice(0, Math.max(1, Math.ceil(view.right - N + 1))).flatMap(q => [q[0], q[4]]));
    const a = Math.min(...v), b = Math.max(...v), room = (b - a) * .6;
    const more = list.flatMap(d => d.t === 'bars' ? pattern(d).rows.flatMap(r => [r[2], r[3]]) : d.p.filter(p => d.t === 'support' || d.t === 'resist' || p[0] >= from).map(p => p[1])).filter(x => x > a - room && x < b + room);
    lo = Math.min(a, ...more); hi = Math.max(b, ...more);
    const pad = (hi - lo) * .06 || hi * .02; lo -= pad; hi += pad;
  }
  function draw() {
    if (!canvas.isConnected) return;
    const dpr = Math.min(3, devicePixelRatio || 1);
    W = canvas.clientWidth; H = canvas.clientHeight;
    if (!W) return;
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
    if (!frozen) range();
    const c = Object.fromEntries(['--ink', '--soft', '--line', '--field', '--pos', '--neg', '--gold', '--ongold', '--bg', '--san', '--tang', '--giam'].map(k => [k.slice(2), css(k)]));
    g.font = '11px ' + getComputedStyle(canvas).fontFamily; g.textBaseline = 'middle'; g.lineJoin = 'round';
    const P = plot(), stroke = (color, width, fn, dash = []) => { g.strokeStyle = color; g.lineWidth = width; g.setLineDash(dash); g.beginPath(); fn(); g.stroke(); g.setLineDash([]); };
    const label = (y, t, back, fore) => { y = Math.max(9, Math.min(H - FOOT - 9, y)); g.fillStyle = back; g.fillRect(P, y - 9, AXIS, 18); g.fillStyle = fore; g.textAlign = 'left'; g.fillText(t, P + 5, y); };
    g.save(); g.beginPath(); g.rect(0, 0, P, H - FOOT); g.clip();
    const next = X(N - .5);
    if (next < P) { g.fillStyle = c.field; g.fillRect(next, 0, P - next, H - FOOT); }
    g.restore();
    const raw = (hi - lo) / 5, p10 = 10 ** Math.floor(Math.log10(raw)), gap = [1, 2, 2.5, 5, 10].find(k => k * p10 >= raw * .999) * p10;
    const busy = [bars[N - 1][4], ...list.filter(d => d.t === 'support' || d.t === 'resist' || d.t === 'path').map(d => d.p.at(-1)[1]), ...fan ? [fan.at(-1)[0], fan.at(-1)[4]] : []].map(Y); // nhãn màu sẽ nằm ở đây
    g.textAlign = 'left';
    for (let v = Math.ceil(lo / gap) * gap; v < hi; v += gap) { stroke(c.line, 1, () => { g.moveTo(0, Y(v)); g.lineTo(P, Y(v)); }); if (!busy.some(y => Math.abs(y - Y(v)) < 16)) { g.fillStyle = c.soft; g.fillText(text(v), P + 5, Y(v)); } }
    const every = Math.max(1, Math.ceil(58 / step())); g.textAlign = 'center';
    if (slots) { // khung 15 phút: ghi ngày ở đầu phiên, phóng to thì thêm giờ
      const from = Math.max(0, Math.floor(view.right - view.n)), marks = step() * slots.length > 170 ? [slots[0], '13:00'] : [slots[0]];
      for (let i = from, was = -99; i < view.right; i++) {
        const [d, t] = short(i).split(' '), x = X(i);
        if (!marks.includes(t)) continue;
        if (t === slots[0]) stroke(c.line, 1, () => { g.moveTo(X(i - .5), 0); g.lineTo(X(i - .5), H - FOOT); }, [2, 4]);
        if (x - was >= 46 && x > 18 && x < P - 14) { g.fillStyle = c.soft; g.fillText(t === slots[0] ? d : t, x, H - FOOT / 2); was = x; }
      }
    } else
    for (let i = N - 1 - Math.floor((N - 1 - (view.right - view.n)) / every) * every; i < view.right; i += every) { const x = X(i); if (x > 18 && x < P - 14 && i >= 0) { g.fillStyle = c.soft; g.fillText(short(i), x, H - FOOT / 2); } }

    g.save(); g.beginPath(); g.rect(0, 0, P, H - FOOT); g.clip();
    if (fan) {
      const start = bars[N - 1][4], side = q => [[N - 1, start], ...fan.map((f, k) => [N + k, f[q]])];
      const area = (a, b, alpha) => { g.globalAlpha = alpha; g.fillStyle = c.gold; g.beginPath(); for (const [x, y] of side(a)) g.lineTo(X(x), Y(y)); for (const [x, y] of side(b).reverse()) g.lineTo(X(x), Y(y)); g.fill(); g.globalAlpha = 1; };
      area(0, 4, .22); area(1, 3, .32);
      stroke(c.gold, 2, () => side(2).forEach(([x, y]) => g.lineTo(X(x), Y(y))), [6, 4]);
    }
    const candle = (i, o, hh, l, cl, way = '', wide = 1) => { // way: màu chung của đoạn nến dự báo
      const x = X(i), w = Math.max(way ? 2 : 1, Math.min(13, step() * wide * .68)), color = way || (cl >= o ? c.pos : c.neg);
      if (x < -w || x > P + w) return;
      stroke(color, 1, () => { g.moveTo(x, Y(hh)); g.lineTo(x, Y(l)); });
      g.fillStyle = color; g.fillRect(x - w / 2, Y(Math.max(o, cl)), w, Math.max(1, Math.abs(Y(o) - Y(cl))));
    };
    bars.forEach((b, i) => candle(i, b[1], b[2], b[3], b[4]));
    const tags = [];
    const shape = (d, on) => {
      const width = on ? 3 : 2;
      if (d.t === 'support' || d.t === 'resist') {
        const color = d.t === 'support' ? c.tang : c.giam, y = Y(d.p[0][1]);
        stroke(color, width, () => { g.moveTo(0, y); g.lineTo(P, y); });
        g.fillStyle = color; g.textAlign = 'left'; g.fillText(NAMES[d.t], 6, y + (d.t === 'support' ? 11 : -10));
        tags.push([y, text(d.p[0][1]), color]);
      } else if (d.t === 'line') stroke(c.san, width, () => d.p.forEach(p => g.lineTo(X(p[0]), Y(p[1]))));
      else if (d.t === 'path') { // kịch bản của AI Technical Agent
        const color = d.main ? c.gold : c.soft, pts = d.p.map(p => [X(p[0]), Y(p[1])]), [ax, ay] = pts.at(-2), [bx, by] = pts.at(-1), turn = Math.atan2(by - ay, bx - ax);
        stroke(color, d.main ? 3.5 : 2, () => pts.forEach(p => g.lineTo(...p)), d.main ? [] : [5, 4]);
        g.fillStyle = color; g.beginPath(); g.moveTo(bx + 6 * Math.cos(turn), by + 6 * Math.sin(turn)); for (const s of [2.5, -2.5]) g.lineTo(bx + 9 * Math.cos(turn + s), by + 9 * Math.sin(turn + s)); g.fill();
        tags.push([by, text(d.p.at(-1)[1]), color, d.main ? c.ongold : c.bg]);
      } else if (d.t === 'channel') {
        const [a, b, e] = d.p, off = e ? e[1] - slope(d)(e[0]) : 0;
        if (e) { g.globalAlpha = .13; g.fillStyle = c.san; g.beginPath(); for (const [x, y] of [[a[0], a[1]], [b[0], b[1]], [b[0], b[1] + off], [a[0], a[1] + off]]) g.lineTo(X(x), Y(y)); g.fill(); g.globalAlpha = 1; }
        stroke(c.san, width, () => { g.moveTo(X(a[0]), Y(a[1])); g.lineTo(X(b[0]), Y(b[1])); });
        if (e) { stroke(c.san, width, () => { g.moveTo(X(a[0]), Y(a[1] + off)); g.lineTo(X(b[0]), Y(b[1] + off)); }); stroke(c.san, 1, () => { g.moveTo(X(a[0]), Y(a[1] + off / 2)); g.lineTo(X(b[0]), Y(b[1] + off / 2)); }, [4, 4]); }
      } else {
        const {rows} = pattern(d), way = rows.at(-1)[4] >= d.p[0][1] ? c.tang : c.giam; // cả đoạn một màu theo chiều đi: xanh là tăng, đỏ là giảm
        rows.forEach(r => candle(...r, way, d.kx));
        if (on) { const xs = rows.map(r => X(r[0])), top = Y(Math.max(...rows.map(r => r[2]))), foot = Y(Math.min(...rows.map(r => r[3]))); stroke(c.gold, 1, () => g.rect(xs[0] - 5, top - 5, xs.at(-1) - xs[0] + 10, foot - top + 10), [4, 4]); }
      }
      if (on) for (const [x, y] of handles(d)) { g.beginPath(); g.arc(X(x), Y(y), 7, 0, 7); g.fillStyle = c.bg; g.fill(); g.strokeStyle = c.gold; g.lineWidth = 2.5; g.stroke(); }
    };
    list.forEach((d, i) => shape(d, i === picked));
    if (part.length && tool) {
      const pts = cursor ? [...part, cursor] : part;
      if (tool === 'bars') { const a = X(Math.min(...pts.map(p => p[0])) - .5), b = X(Math.max(...pts.map(p => p[0])) + .5); g.globalAlpha = .25; g.fillStyle = c.gold; g.fillRect(a, 0, b - a, H); g.globalAlpha = 1; }
      else if (pts.length > 1) shape({t: tool, p: pts}, false);
      for (const [x, y] of part) { g.beginPath(); g.arc(X(x), Y(y), 5, 0, 7); g.fillStyle = c.gold; g.fill(); }
    }
    if (cursor) stroke(c.soft, 1, () => { const x = X(cursor[0]), y = Y(cursor[1]); g.moveTo(x, 0); g.lineTo(x, H); g.moveTo(0, y); g.lineTo(P, y); }, [3, 3]);
    g.restore();
    const end = bars[N - 1][4];
    tags.push([Y(end), text(end), c.ink]);
    if (fan) for (const q of [0, 4]) tags.push([Y(fan.at(-1)[q]), text(fan.at(-1)[q]), c.gold, c.ongold]);
    const inView = tags.filter(t => t[0] > -9 && t[0] < H - FOOT + 9).sort((m, n) => m[0] - n[0]); // nhãn sát nhau thì giãn ra, không đè lên nhau
    inView.forEach((t, i) => { t[0] = Math.max(t[0], i ? inView[i - 1][0] + 19 : 9); });
    for (let i = inView.length - 1, low = H - FOOT - 9; i >= 0; i--, low -= 19) { if (inView[i][0] <= low) break; inView[i][0] = low; }
    for (const [y, t, color, fore] of inView) label(y, t, color, fore || c.bg);
    if (cursor) {
      label(Y(cursor[1]), text(cursor[1]), c.gold, c.ongold);
      const i = Math.round(cursor[0]), b = bars[i], line = b && i < N ? `${short(i)}  M ${text(b[1])}  C ${text(b[2])}  T ${text(b[3])}  Đ ${text(b[4])}` : short(i);
      g.textAlign = 'left'; const w = g.measureText(line).width + 12; g.fillStyle = c.bg; g.fillRect(4, 4, w, 20); g.fillStyle = c.ink; g.fillText(line, 10, 14);
    }
  }
  let queued = 0;
  const paint = () => { cancelAnimationFrame(queued); queued = requestAnimationFrame(draw); };

  /* ---------- thao tác ---------- */
  const keep = () => { past.push(JSON.stringify(list)); if (past.length > 60) past.shift(); };
  const changed = () => { onchange(list); paint(); };
  const select = i => { picked = i; onselect(list[i] || null, part, tool); paint(); };
  const at = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const snap = (x, y) => { // x về đúng một nến, y hít vào giá mở cao thấp đóng khi đủ gần
    const i = Math.max(0, Math.min(N + 129, Math.round(I(x)))), b = bars[i];
    const near = b && b.slice(1, 5).map(v => [Math.abs(Y(v) - y), v]).sort((a, c) => a[0] - c[0])[0];
    return [i, near && near[0] < 10 ? near[1] : Math.max(1e-6, V(y))];
  };
  const far = (x, y, [x1, y1], [x2, y2]) => { const dx = x2 - x1, dy = y2 - y1, t = Math.max(0, Math.min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy || 1))); return Math.hypot(x - x1 - t * dx, y - y1 - t * dy); };
  const hit = (x, y) => {
    if (picked >= 0) { const k = handles(list[picked]).findIndex(p => Math.hypot(X(p[0]) - x, Y(p[1]) - y) < 22); if (k >= 0) return [picked, k]; }
    for (let i = list.length - 1; i >= 0; i--) {
      const d = list[i], p = d.p.map(q => [X(q[0]), Y(q[1])]);
      if (d.t === 'bars') { const {rows} = pattern(d), xs = rows.map(r => X(r[0])); if (x > xs[0] - 8 && x < xs.at(-1) + 8 && y > Y(Math.max(...rows.map(r => r[2]))) - 8 && y < Y(Math.min(...rows.map(r => r[3]))) + 8) return [i, -1]; }
      else if (d.t === 'support' || d.t === 'resist') { if (Math.abs(p[0][1] - y) < 14) return [i, -1]; }
      else { const off = d.t === 'channel' ? Y(d.p[2][1]) - Y(slope(d)(d.p[2][0])) : 0; if (far(x, y, p[0], p[1]) < 14 || off && far(x, y, [p[0][0], p[0][1] + off], [p[1][0], p[1][1] + off]) < 14) return [i, -1]; }
    }
    return null;
  };
  const place = p => {
    part.push(p);
    if (part.length < NEED[tool]) { select(-1); return; }
    let d = {t: tool, p: part};
    if (tool === 'bars') {
      const [a, b] = part.map(q => Math.min(N - 1, q[0])).sort((m, n) => m - n);
      if (a === b) { part = [part[0]]; select(-1); return; }
      d = {t: 'bars', p: [[N, bars[N - 1][4]]], a, b, kx: 1, ky: 1, flip: false, mirror: false}; // đặt ngay sau nến cuối, nối từ giá hiện tại
      const end = N + b - a; if (view.right < end + 3) { view.n += end + 3 - view.right; view.right = end + 3; }
    } else if (part.length > 1 && part[0][0] === part[1][0] && tool === 'channel') { part = [part[0]]; select(-1); return; }
    keep(); list.push(d); part = []; tool = ''; select(list.length - 1); changed();
  };
  let drag = null, pinch = null;
  const bound = () => { view.n = Math.max(20, Math.min(N + 130, view.n)); view.right = Math.max(Math.min(20, view.n), Math.min(N + 129, view.right)); };
  const zoom = (k, x) => { const i = I(x); view.n *= k; bound(); view.right = i + (plot() - x) / step(); bound(); paint(); };
  canvas.addEventListener('pointerdown', e => {
    canvas.setPointerCapture?.(e.pointerId); const [x, y] = at(e); fingers.set(e.pointerId, [x, y]);
    if (fingers.size === 2) { const [a, b] = [...fingers.values()]; pinch = {gap: Math.abs(a[0] - b[0]) || 1}; if (drag?.saved) { list = JSON.parse(drag.saved); past.pop(); frozen = false; } drag = null; cursor = null; paint(); return; }
    if (tool) { cursor = snap(x, y); paint(); return; }
    const found = edit && hit(x, y);
    if (found) { select(found[0]); drag = {on: found, from: [I(x), V(y)], start: structuredClone(list[found[0]]), x, y}; }
    else drag = {x, y, right: view.right, moved: false};
  });
  canvas.addEventListener('pointermove', e => {
    const [x, y] = at(e);
    if (fingers.has(e.pointerId)) fingers.set(e.pointerId, [x, y]);
    if (pinch && fingers.size === 2) { const [a, b] = [...fingers.values()], gap = Math.max(12, Math.abs(a[0] - b[0])); zoom(pinch.gap / gap, (a[0] + b[0]) / 2); pinch.gap = gap; return; }
    if (tool) { if (fingers.size || e.pointerType === 'mouse') { cursor = snap(x, y); paint(); } return; }
    if (!drag) { if (e.pointerType === 'mouse') { cursor = x < plot() && y < H - FOOT ? snap(x, y) : null; paint(); } return; }
    if (!drag.on) {
      if (Math.abs(x - drag.x) > 5) drag.moved = true;
      if (drag.moved) { view.right = drag.right - (x - drag.x) / step(); bound(); cursor = null; paint(); }
      return;
    }
    if (!drag.saved) { if (Math.hypot(x - drag.x, y - drag.y) < 4) return; keep(); drag.saved = past.at(-1); frozen = true; } // khung giá đứng yên trong lúc kéo
    const [i, k] = drag.on, d = list[i], s = drag.start, spot = snap(x, y);
    if (k < 0 || d.t === 'bars' && k === 0) { const dx = Math.round(I(x) - drag.from[0]), dy = V(y) - drag.from[1]; const p = s.p.map(q => [Math.max(0, Math.min(N + 129, q[0] + dx)), Math.max(1e-6, q[1] + dy)]); d.p = k === 0 ? [spot] : p; }
    else if (d.t === 'bars') { const {ext} = pattern({...s, ky: 1}); d.kx = Math.max(.2, Math.min(5, (spot[0] - d.p[0][0]) / (d.b - d.a))); d.ky = Math.max(.05, Math.min(8, (V(y) - d.p[0][1]) / ext)); }
    else d.p[k] = spot;
    cursor = null; paint();
  });
  const up = e => {
    const held = fingers.delete(e.pointerId);
    if (pinch) { if (!fingers.size) pinch = null; return; }
    if (!held) return;
    if (tool && cursor) { const p = cursor; if (e.pointerType !== 'mouse') cursor = null; if (e.type === 'pointerup') place(p); paint(); return; }
    if (drag?.saved) { frozen = false; changed(); }
    else if (drag && !drag.on && !drag.moved) { if (picked >= 0) select(-1); else if (e.pointerType !== 'mouse') cursor = cursor ? null : snap(drag.x, drag.y); }
    drag = null; paint();
  };
  canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);
  canvas.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse' && !fingers.size) { cursor = null; paint(); } });
  canvas.addEventListener('wheel', e => { e.preventDefault(); zoom(e.deltaY > 0 ? 1.12 : .89, at(e)[0]); }, {passive: false});
  const api = {
    el: canvas, NAMES, get list() { return list; }, get tool() { return tool; }, get part() { return part.length; }, get canUndo() { return past.length > 0; },
    use(t) { tool = t; part = []; cursor = null; select(-1); },
    undo() { if (part.length) { part.pop(); select(-1); return; } if (!past.length) return; list = JSON.parse(past.pop()); select(-1); changed(); },
    remove() { if (picked < 0) return; keep(); list.splice(picked, 1); select(-1); changed(); },
    clear() { if (!list.length) return; keep(); list = []; select(-1); changed(); },
    turn(k) { const d = list[picked]; if (d?.t !== 'bars') return; keep(); d[k] = !d[k]; changed(); onselect(d, part, tool); },
    zoom: k => zoom(k, plot()), fit() { fit(); paint(); }};
  canvas.addEventListener('keydown', e => {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { view.right += e.key === 'ArrowLeft' ? -4 : 4; bound(); paint(); e.preventDefault(); }
    else if (edit && (e.key === 'Delete' || e.key === 'Backspace')) { api.remove(); e.preventDefault(); }
    else if (edit && e.key === 'z' && (e.ctrlKey || e.metaKey)) { api.undo(); e.preventDefault(); }
    else if (e.key === 'Escape' && tool) { api.use(''); e.stopPropagation(); }
  });
  new ResizeObserver(paint).observe(canvas);
  new MutationObserver((_, me) => { if (!canvas.isConnected) me.disconnect(); else paint(); }).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
  document.fonts?.ready.then(paint);
  return api;
};
