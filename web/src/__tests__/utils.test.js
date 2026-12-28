import { describe, expect, it } from 'vitest';
import { errorMessage } from '../common/api/errors';
import { resultsMeta } from '../common/api/mpResponse';
import { startCommand, webTelegramUrl } from '../common/util/telegram';
import { AUTO_MAX, autoColumns } from '../widget/engine/autoColumns';

describe('errorMessage', () => {
  it('falls back when there is nothing to show', () => {
    expect(errorMessage(null, '저장 실패')).toBe('저장 실패');
    expect(errorMessage({ detail: { nested: true } }, '조회 실패')).toBe('조회 실패');
  });

  it('maps server codes to fixed guidance', () => {
    expect(errorMessage({ code: 'fetcher_offline', detail: 'raw' })).toContain('Fetcher');
    expect(errorMessage({ code: 'missing_key', provider: 'fred' })).toMatch(/^FRED 키가/);
    expect(errorMessage({ code: 'missing_key' }, 'x', { provider: 'ecos' })).toMatch(/^ECOS 키가/);
  });

  it('takes the first FastAPI 422 message and strips internal URLs', () => {
    expect(errorMessage({ detail: [{ msg: 'field required' }, { msg: 'other' }] })).toBe('field required');
    expect(errorMessage({ message: '연결 실패 (http://127.0.0.1:8765/x)' })).toBe('연결 실패');
    expect(errorMessage('http://127.0.0.1:8765', '기본')).toBe('기본');
  });
});

describe('resultsMeta', () => {
  it('prefers results_metadata, then metadata, else empty', () => {
    expect(resultsMeta({ extra: { results_metadata: { a: 1 }, metadata: { b: 2 } } })).toEqual({ a: 1 });
    expect(resultsMeta({ extra: { metadata: { b: 2 } } })).toEqual({ b: 2 });
    expect(resultsMeta(undefined)).toEqual({});
  });
});

describe('telegram link helpers', () => {
  const url = 'https://t.me/MaeketPulse_bot?start=abc-_123';

  it('builds the /start command a user can send by hand', () => {
    expect(startCommand(url)).toBe('/start abc-_123');
  });

  it('builds a Telegram Web address carrying the same start code', () => {
    const web = webTelegramUrl(url);
    expect(web.startsWith('https://web.telegram.org/k/#?tgaddr=')).toBe(true);
    expect(decodeURIComponent(web.split('tgaddr=')[1])).toBe('tg://resolve?domain=MaeketPulse_bot&start=abc-_123');
  });

  it('returns null for links that are not t.me start links', () => {
    for (const bad of ['not a url', 'https://evil.example/bot?start=x', 'https://t.me/bot', '']) {
      expect(startCommand(bad)).toBeNull();
      expect(webTelegramUrl(bad)).toBeNull();
    }
  });
});

describe('autoColumns', () => {
  it('types columns from sample values and skips objects and private keys', () => {
    const cols = autoColumns([
      { date: '2026-12-01', name: 'A', price: 10.5, market_cap: 3e9, meta: { x: 1 }, _id: 1 },
      { date: '2026-12-02', name: 'B', price: null, market_cap: 2e5 },
    ]);
    expect(cols.map((c) => [c.field, c.type])).toEqual([
      ['date', 'date'], ['name', 'text'], ['price', 'number'], ['market_cap', 'compact'],
    ]);
    expect(cols.find((c) => c.field === 'market_cap').header).toBe('market cap');
  });

  it('hides columns past AUTO_MAX', () => {
    const row = Object.fromEntries(Array.from({ length: AUTO_MAX + 3 }, (_, i) => [`c${i}`, i]));
    const cols = autoColumns([row]);
    expect(cols.filter((c) => !c.hide)).toHaveLength(AUTO_MAX);
    expect(cols.filter((c) => c.hide)).toHaveLength(3);
  });

  it('handles empty input', () => {
    expect(autoColumns(null)).toEqual([]);
  });
});
