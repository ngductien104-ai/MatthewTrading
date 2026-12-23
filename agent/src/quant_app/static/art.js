'use strict';
/* Hình vẽ của app: icon nét 24px, linh vật bò tót và các cảnh động. Toàn bộ là chuỗi tĩnh, không ghép dữ liệu vào. */
const ART = (() => {
  const I = {
    book: 'M4 5c3-1 6-1 8 1 2-2 5-2 8-1v14c-3-1-6-1-8 1-2-2-5-2-8-1zM12 6v14',
    gavel: 'M13 4l7 7M10 7l7 7M12 5l-4 4 6 6 4-4M10 13l-6 6M12 21h8',
    crown: 'M4 18h16M4 15l-1-9 5 4 4-6 4 6 5-4-1 9z',
    search: 'M10.5 4a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM15.5 15.5L21 21M8 12v-2M10.5 13V8M13 12v-1',
    calendar: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M8 16l2.5-2.5 2 2L16 13',
    candles: 'M6 4v3M6 14v4M4 7h4v7H4zM12 3v6M12 17v4M10 9h4v8h-4zM18 2v3M18 11v5M16 5h4v6h-4z',
    bolt: 'M13 2L5 13h6l-1 9 8-12h-6z',
    news: 'M4 4h13v16H6a2 2 0 01-2-2zM17 9h3v9a2 2 0 01-2 2M7 8h7M7 12h7M7 16h4',
    globe: 'M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',
    percent: 'M19 5L5 19M7 4.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5zM17 14.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5z',
    rotate: 'M20 11A8 8 0 006 6L3 9M3 4v5h5M4 13a8 8 0 0014 5l3-3M21 20v-5h-5',
    pulse: 'M2 12h4l3-8 5 16 3-8h5',
    chat: 'M4 4h16v12H10l-5 5v-5H4zM8 9h8M8 12h5',
    ship: 'M3 15h18l-3 5H6zM6 15v-4h12v4M9 11V7h6v4M12 7V3',
    chart: 'M4 4v16h16M7 15l4-5 3 3 5-7',
    layers: 'M12 3l9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5',
    chip: 'M7 7h10v10H7zM10 10h4v4h-4zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4',
    pair: 'M3 8c4-6 6 6 10 0s5 2 8-2M3 17c4-6 6 6 10 0s5 2 8-2',
    scale: 'M12 4v16M7 20h10M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z',
    sigma: 'M18 5H6l7 7-7 7h12',
    eye: 'M2 12c4-7 16-7 20 0-4 7-16 7-20 0zM12 9a3 3 0 100 6 3 3 0 000-6z',
    flask: 'M9 3h6M10 3v6L4 19c0 1 1 2 2 2h12c1 0 2-1 2-2L14 9V3M7 15h10',
    shield: 'M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6zM9 12l2 2 4-4',
    clip: 'M6 5h12v16H6zM9 3h6v4H9zM9 12l1 1 2-2M9 17l1 1 2-2M14 12h2M14 17h2',
    pie: 'M11 4a8.5 8.5 0 109 9h-9zM15 3v6h6a6 6 0 00-6-6z',
    basket: 'M3 10h18l-2 10H5zM8 10l3-6M16 10l-3-6M9 14v3M12 14v3M15 14v3',
    plane: 'M21 3L3 11l6 3 3 7zM9 14l5-4',
    towers: 'M3 21h18M5 21V9h6v12M13 21V4h6v17M8 12v0M8 16v0M16 8v0M16 12v0M16 16v0',
    bank: 'M3 9l9-6 9 6zM5 9v9M10 9v9M14 9v9M19 9v9M3 21h18',
    swap: 'M4 8h14l-4-4M20 16H6l4 4',
    barrel: 'M6 3h12c2 6 2 12 0 18H6C4 15 4 9 6 3zM5 9h14M5 15h14',
    wheat: 'M12 21V9M12 9c-3-1-3-4 0-6 3 2 3 5 0 6zM12 14c-3 0-5-2-5-4 3 0 5 1 5 4zM12 14c3 0 5-2 5-4-3 0-5 1-5 4zM12 19c-3 0-5-2-5-4 3 0 5 1 5 4zM12 19c3 0 5-2 5-4-3 0-5 1-5 4z',
    link: 'M10 14l4-4M9 8l2-2a4 4 0 016 6l-2 2M15 16l-2 2a4 4 0 01-6-6l2-2',
    coin: 'M12 3a9 9 0 100 18 9 9 0 000-18zM9 8h4.5a2 2 0 010 4H9zM9 12h5a2 2 0 010 4H9zM11 6v2M11 16v2',
    yin: 'M12 3a9 9 0 100 18 9 9 0 000-18zM12 3a4.5 4.5 0 010 9 4.5 4.5 0 000 9M12 7.5v0M12 16.5v0',
    user: 'M12 4a4 4 0 100 8 4 4 0 000-8zM4 21c1-9 15-9 16 0',
    pen: 'M4 20l1-5L16 4l4 4L9 19zM14 6l4 4',
    team: 'M9 5a3 3 0 100 6 3 3 0 000-6zM3 20c0-8 12-8 12 0M16 6a3 3 0 010 6M17 14c3 0 4 3 4 6',
    play: 'M7 4l13 8-13 8z', check: 'M4 13l5 5L20 6', cross: 'M6 6l12 12M18 6L6 18', pause: 'M8 5v14M16 5v14',
    attach: 'M20 11l-8.5 8.5a5 5 0 01-7-7L13 4a3.5 3.5 0 015 5l-8.5 8.5a1.7 1.7 0 01-2.5-2.5L14.5 7.5', send: 'M12 20V5M5 12l7-7 7 7', down: 'M6 9l6 6 6-6', spark: 'M12 3l2 7 7 2-7 2-2 7-2-7-7-2 7-2z', arrow: 'M7 17L17 7M9 7h8v8',
    clock: 'M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l4 2', doc: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
    palette: 'M12 3a9 9 0 100 18c2 0 2-2 1-3s0-3 2-3h3a3 3 0 003-3c0-5-4-9-9-9zM7.5 11v0M10.5 7v0M15 7.5v0', terminal: 'M3 5h18v14H3zM7 10l3 2.5L7 15M12.5 15H17', phone: 'M7 3h10v18H7zM11 18h2', sun: 'M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5', moon: 'M20 14A8.5 8.5 0 0110 4a8.5 8.5 0 1010 10z',
  };
  const PRESET = {
    fundamental_research_team: 'book', investment_committee: 'gavel', value_investing_committee_VN: 'crown', equity_research_team: 'search',
    earnings_research_desk: 'calendar', technical_analysis_panel: 'candles', event_driven_task_force: 'bolt', vn_market_daily_brief: 'news',
    macro_strategy_forum: 'globe', macro_rates_fx_desk: 'percent', sector_rotation_team: 'rotate', sentiment_intelligence_team: 'pulse',
    social_alpha_team: 'chat', geopolitical_war_room: 'ship', quant_strategy_desk: 'chart', factor_research_committee: 'layers', ml_quant_lab: 'chip',
    pairs_research_lab: 'pair', statistical_arbitrage_desk: 'scale', derivatives_strategy_desk: 'sigma', third_eyes_watch: 'eye', third_eyes_research: 'flask',
    risk_committee: 'shield', portfolio_review_board: 'clip', etf_allocation_desk: 'pie', fund_selection_panel: 'basket', global_allocation_committee: 'plane',
    global_equities_desk: 'towers', credit_research_team: 'bank', convertible_bond_team_VN: 'swap', convertible_bond_team: 'swap',
    commodity_research_team_VN: 'wheat', commodity_research_team: 'barrel', crypto_research_lab: 'link', crypto_trading_desk: 'coin', iching_oracle_council_VN: 'yin'};
  const ROLE = [[/phase 0|gói dữ liệu/i, 'book'], [/risk|rủi ro|drawdown|liquidation/i, 'shield'], [/chief|chair|head|manager|judge|trưởng|chủ t|tổng hợp|synth/i, 'crown'],
    [/editor|biên tập/i, 'pen'], [/backtest|scientist|feature|factor/i, 'chip'], [/macro|global|econom|vĩ mô|geopol|policy/i, 'globe'],
    [/technical|ichimoku|gann|wave|smc|signal|giá/i, 'candles'], [/flow|dòng tiền|sentiment|tâm lý|funding/i, 'pulse'], [/news|tin tức|diễn đàn|kol/i, 'news'],
    [/sector|ngành/i, 'rotate'], [/rate|bond|credit|tín dụng|trái phiếu/i, 'percent'], [/financial|bctc|valuation|cơ bản/i, 'book'],
    [/screen|scout|scan|trinh sát/i, 'search'], [/strateg|allocat|optimi|chiến lược/i, 'chart']];
  const icon = (n, cls = '') => `<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true"><path pathLength="100" d="${I[n]}"/></svg>`;

  /* Bò tót: ánh sáng từ trái trên, nửa phải mặt tối hơn. */
  const bull = (mood = '') => `<g class="bull ${mood}">
    <path fill="#f4e3b0" d="M-24-20C-46-20-50-38-42-50c2 12 12 16 26 18zM24-20c22 0 26-18 18-30-2 12-12 16-26 18z"/>
    <path fill="#7a4a21" d="M-24-14c-12-4-20 0-22 6 8 6 16 6 24 2zM24-14c12-4 20 0 22 6-8 6-16 6-24 2z"/>
    <path fill="#9b6230" d="M-26-24C-14-36 14-36 26-24c4 18-2 36-10 46h-32c-8-10-14-28-10-46z"/>
    <path fill="#82501f" d="M4-32c10 1 17 4 22 8 4 18-2 36-10 46H4z"/>
    <path fill="#5d3716" d="M-9-33c5-6 13-6 18 0-3 8-6 12-9 14-3-2-6-6-9-14z"/>
    <ellipse fill="#f0cfa0" cx="0" cy="17" rx="19" ry="13"/><path fill="#d9b07c" d="M4 4.5c9 1 15 6 15 12.5S13 29 4 29.7z"/>
    <g class="eyes"><ellipse fill="#fff" cx="-12" cy="-7" rx="6" ry="7"/><ellipse fill="#fff" cx="12" cy="-7" rx="6" ry="7"/><circle fill="#1b120a" cx="-11" cy="-6" r="3.2"/><circle fill="#1b120a" cx="11" cy="-6" r="3.2"/></g>
    <ellipse fill="#6b3f1a" cx="-7" cy="13" rx="2.5" ry="3.2"/><ellipse fill="#6b3f1a" cx="7" cy="13" rx="2.5" ry="3.2"/>
    <path class="mouth" fill="none" stroke="#6b3f1a" stroke-width="2.2" stroke-linecap="round" d="${mood === 'sad' ? 'M-7 25q7-5 14 0' : 'M-8 21q8 7 16 0'}"/></g>`;
  const candle = (x, y, hgt, up, i) => `<g class="grow" style="animation-delay:${i * 70}ms"><path stroke="${up ? '#e9bb3f' : '#4f9a72'}" stroke-width="2" d="M${x + 6} ${y - 9}V${y + hgt + 8}"/><rect x="${x}" y="${y}" width="12" height="${hgt}" rx="1.5" fill="${up ? '#e0a920' : '#3b835d'}"/></g>`;

  const hero = `<svg class="hero" viewBox="0 0 360 132" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
    <path fill="#125a38" d="M0 92c40-34 78-30 120-8s88-34 134-26 70 20 106 4v70H0z"/><path fill="#0e5031" d="M0 112c60-24 110-6 170-10s110-24 190-8v38H0z"/>
    ${[[16, 78, 26, 0], [40, 68, 30, 1], [64, 74, 18, 0], [88, 54, 34, 1], [112, 46, 26, 1], [136, 56, 20, 0], [160, 38, 32, 1], [184, 28, 28, 1]].map((c, i) => candle(...c, i)).join('')}
    <path class="draw" pathLength="100" fill="none" stroke="#ffe08a" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" d="M8 96L46 80 70 88 96 64 120 54 142 66 168 44 196 28 226 14"/>
    <g class="float"><circle cx="238" cy="26" r="11" fill="#b98512"/><circle cx="236" cy="24" r="11" fill="#eec04a"/><path d="M236 18v12M232 21h6a2 2 0 010 4h-5 5a2 2 0 010 4h-6" fill="none" stroke="#8a6200" stroke-width="1.8"/></g>
    <g transform="translate(300 92) scale(1.150)"><path fill="#0a3f26" d="M-46 60c0-34 18-42 46-42s46 8 46 42z"/><path fill="#e0a920" d="M-6 24h12l4 22-10 12-10-12z"/>${bull()}</g></svg>`;

  const desk = (screen, mood, extra = '') => `<svg class="scene" viewBox="0 0 320 150" aria-hidden="true">
    <circle cx="112" cy="78" r="66" fill="var(--field)"/>${extra}
    <g transform="translate(112 74)"><path fill="var(--main)" d="M-44 52c0-24 16-30 44-30s44 6 44 30z"/><path fill="#e0a920" d="M-5 28H5l4 18-9 10-9-10z"/>${bull(mood)}</g>
    <path fill="#0a3f26" d="M168 58h92a5 5 0 015 5v58H163V63a5 5 0 015-5z"/><path fill="#f7fbf8" d="M170 65h88v49h-88z"/>${screen}
    <path fill="#c79219" d="M20 121h280v9H20z"/><path fill="#8a6200" d="M20 130h280v4H20z"/></svg>`;
  const scenes = {
    running: desk([0, 1, 2, 3, 4, 5].map(i => `<rect class="beat" style="animation-delay:${i * -260}ms" x="${177 + i * 13}" y="74" width="8" height="34" fill="${i % 2 ? '#e0a920' : '#0b6b40'}"/>`).join(''), 'think',
      '<g class="bubble"><path fill="var(--gold)" d="M176 12h52a8 8 0 018 8v14a8 8 0 01-8 8h-38l-14 9 3-9h-3a8 8 0 01-8-8V20a8 8 0 018-8z"/><circle class="d" cx="188" cy="27" r="4"/><circle class="d" cx="202" cy="27" r="4"/><circle class="d" cx="216" cy="27" r="4"/></g>'),
    done: desk('<path class="draw" pathLength="100" fill="none" stroke="#0b6b40" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" d="M196 90l13 13 25-28"/>', 'happy',
      [[48, 26, '#e0a920'], [26, 60, '#3b835d'], [176, 22, '#3b835d'], [204, 38, '#e0a920'], [236, 18, '#c8213a'], [68, 8, '#c8213a'], [270, 36, '#e0a920']].map(([x, y, c], i) => `<rect class="conf" style="animation-delay:${i * 90}ms" x="${x}" y="${y}" width="8" height="8" fill="${c}"/>`).join('')),
    failed: desk('<path fill="none" stroke="#c8213a" stroke-width="6" stroke-linecap="round" d="M204 79l20 20M224 79l-20 20"/>', 'sad'),
    stopped: desk('<path fill="none" stroke="#087c9c" stroke-width="7" stroke-linecap="round" d="M207 78v24M222 78v24"/>', 'sleep'),
    empty: desk('<path class="cursor" fill="#0b6b40" d="M180 74h9v3h-9z"/>', ''),
  };
  return {icon, hero, scene: s => scenes[s] || scenes.empty, preset: n => icon(PRESET[n] || 'team'), role: r => icon((ROLE.find(([re]) => re.test(r)) || [0, 'user'])[1])};
})();
