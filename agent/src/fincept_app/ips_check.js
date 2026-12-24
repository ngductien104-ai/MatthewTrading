'use strict';
/* Cảnh báo IPS tính bằng đúng bộ kiểm của website (ips-engine.js, portfolio-engine.js), chạy trên máy chủ app.
   Phần dựng số đầu vào theo buildSummary, navSeries, computeMetrics trong portfolio.js, vì các hàm đó không xuất ra ngoài.
   Nhận JSON ở stdin, trả JSON ở stdout. Tham số: thư mục app/core của website. */
const path = require('path'), core = process.argv[2];
const Ips = require(path.join(core, 'ips-engine.js')), E = require(path.join(core, 'portfolio-engine.js'));
let text = '';
process.stdin.setEncoding('utf8').on('data', d => { text += d; }).on('end', () => {
  const {clients, caps, closes, rf} = JSON.parse(text), tiers = Ips.capTiers(caps), tierOf = s => tiers.get(s) || '';
  const out = {};
  for (const {id, profile, holdings, pnlPct} of clients) {
    const weights = holdings.map(x => x.weight), priced = holdings.filter(x => closes[x.symbol]);
    const m = {samples: 0, full: priced.length === holdings.length};
    const len = Math.min(252, ...priced.map(x => closes[x.symbol].length));
    if (priced.length && len >= 5) {
      const nav = new Array(len).fill(0);
      for (const x of priced) closes[x.symbol].slice(-len).forEach((v, i) => { nav[i] += v * x.quantity; });
      const rets = E.returns(nav), bench = closes.VNINDEX ? E.returns(closes.VNINDEX.slice(-len)) : null;
      m.samples = rets.length; m.volatility = E.volatilityPct(rets); m.maxDrawdown = E.drawdown(nav).maxPct;
      m.beta = bench ? E.beta(rets, bench) : null; m.sharpe = E.sharpe(rets, rf);
      m.riskScore = E.riskScore({annVolPct: m.volatility, concTop3Pct: E.topConcentrationPct(weights, 3), maxDrawdownPct: m.maxDrawdown, betaValue: m.beta}).score;
    }
    out[id] = {alerts: Ips.check({holdings, totalUnrealizedPnlPct: pnlPct}, profile, {tierOf, metrics: m}), risk: Ips.riskLimits(profile.result),
      ready: Ips.metricsReady(m), metrics: m, small: holdings.filter(x => tierOf(x.symbol) === 'SMALL').reduce((n, x) => n + x.weight, 0)};
  }
  process.stdout.write(JSON.stringify(out));
});
