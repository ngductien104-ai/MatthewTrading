'use strict';
/* QuantTrading chạy trong khung của FinceptTerminal: mượn Telegram của cửa sổ cha. */
{
  const host = parent.Telegram?.WebApp, frame = parent.quantFrame;
  let onBack = () => {}, onTheme = () => {}, report = [];
  frame.back = () => onBack();
  frame.theme = () => onTheme();
  // Mọi lệnh gọi đi qua lớp mã hoá của cửa sổ cha.
  window.fetch = async (url, {method = 'GET', body} = {}) => {
    const at = new URL(url, location.href), res = await parent.sealed(at.pathname + at.search, method, body);
    const opened = at.pathname.match(/\/runs\/([\w-]+)\/report\/([\w-]+)$/);
    if (opened) report = opened.slice(1);
    return new Response(res.body, {status: res.status, headers: {'Content-Type': res.type}});
  };
  window.Telegram = {WebApp: {
    initData: host?.initData || '', initDataUnsafe: host?.initDataUnsafe || {}, get colorScheme() { return host?.colorScheme; },
    ready() {}, expand() {}, setHeaderColor() {}, setBackgroundColor() {}, openLink: url => parent.openOut(url),
    onEvent: (name, fn) => { if (name === 'themeChanged') onTheme = fn; },
    BackButton: {show: () => frame.deep(true), hide: () => frame.deep(false), onClick: fn => { onBack = fn; }}}};
  // Trang báo cáo có thêm nút chuyển cho khách qua Xsigma Chat.
  new MutationObserver(() => {
    const art = document.querySelector('main>article');
    if (!art || art.previousElementSibling?.className === 'forward') return;
    const [run, step] = report, b = document.createElement('button');
    b.className = 'forward'; b.type = 'button'; b.textContent = 'Gửi báo cáo này cho khách';
    b.onclick = () => frame.forward(run, step, art.querySelector('h1,h2')?.textContent || 'Báo cáo');
    art.before(b);
  }).observe(document, {childList: true, subtree: true});
}
