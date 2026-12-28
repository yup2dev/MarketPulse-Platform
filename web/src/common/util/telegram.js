/**
 * 텔레그램 연결 링크(https://t.me/<봇>?start=<코드>) 다루기 — 알림 위젯의 연결 도움말이 쓴다.
 *
 *   webTelegramUrl(url)   텔레그램 웹 주소 (PC 에 앱이 없으면 t.me 의 START BOT(tg://)이 아무 일도 하지 않는다)
 *   startCommand(url)     봇에게 직접 보낼 글 '/start <코드>' (이미 대화한 봇이면 앱이 코드를 빼고 열 때가 있다)
 *
 * 링크가 이상하면 둘 다 null.
 */
function parse(url) {
  try {
    const u = new URL(url);
    if (u.hostname !== 't.me') return null;
    const bot = u.pathname.replace(/^\//, '');
    const start = u.searchParams.get('start');
    return bot && start ? { bot, start } : null;
  } catch {
    return null;
  }
}

export function webTelegramUrl(url) {
  const p = parse(url);
  if (!p) return null;
  return `https://web.telegram.org/k/#?tgaddr=${encodeURIComponent(`tg://resolve?domain=${p.bot}&start=${p.start}`)}`;
}

export function startCommand(url) {
  const p = parse(url);
  return p ? `/start ${p.start}` : null;
}
