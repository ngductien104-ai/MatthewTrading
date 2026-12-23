'use strict';
/* QuantTrading chạy trong khung của FinceptTerminal: mượn Telegram của cửa sổ cha. */
{
  const host = parent.Telegram?.WebApp, frame = parent.quantFrame;
  let onBack = () => {}, onTheme = () => {};
  frame.back = () => onBack();
  frame.theme = () => onTheme();
  // Mọi lệnh gọi đi qua lớp mã hoá của cửa sổ cha.
  window.fetch = async (url, {method = 'GET', body} = {}) => {
    const at = new URL(url, location.href), res = await parent.sealed(at.pathname + at.search, method, body);
    return new Response(res.body, {status: res.status, headers: {'Content-Type': res.type}});
  };
  window.Telegram = {WebApp: {
    initData: host?.initData || '', initDataUnsafe: host?.initDataUnsafe || {}, get colorScheme() { return host?.colorScheme; },
    ready() {}, expand() {}, setHeaderColor() {}, setBackgroundColor() {}, openLink: url => parent.openOut(url),
    onEvent: (name, fn) => { if (name === 'themeChanged') onTheme = fn; },
    BackButton: {show: () => frame.deep(true), hide: () => frame.deep(false), onClick: fn => { onBack = fn; }}}};
}
