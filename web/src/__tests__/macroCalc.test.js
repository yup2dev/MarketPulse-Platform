import { describe, expect, it } from 'vitest';
import {
  fearGreedLabel, hyScore, indexStats, pctChangeAt, points, sentimentRows, shiftMonth, vixScore, yoySeries,
} from '../widget/registry/macroCalc';

describe('date helpers', () => {
  it('shiftMonth crosses year boundaries and keeps the day', () => {
    expect(shiftMonth('2026-01-01', -1)).toBe('2025-12-01');
    expect(shiftMonth('2025-11-15', 3)).toBe('2026-02-15');
    expect(shiftMonth('2026-03-01', -12)).toBe('2025-03-01');
  });

  it('points keeps finite values only, newest first', () => {
    const rows = [{ date: '2026-01-01', v: 1 }, { date: '2026-03-01', v: '3' }, { date: '2026-02-01', v: null }, { date: null, v: 9 }];
    expect(points(rows, 'v')).toEqual([['2026-03-01', 3], ['2026-01-01', 1]]);
  });

  it('pctChangeAt finds the comparison by date, not position', () => {
    const byDate = new Map([['2026-11-01', 110], ['2025-11-01', 100]]);
    expect(pctChangeAt(byDate, '2026-11-01')).toBeCloseTo(10);
    expect(pctChangeAt(byDate, '2026-10-01')).toBeNull();
  });
});

describe('indexStats', () => {
  it('falls back to the latest month that has a year-ago value', () => {
    // 2026-11 의 전년동월(2025-11)이 비어 있다 (FRED 미발표 달) → 2026-10 으로 물러난다
    const rows = [
      { date: '2026-11-01', cpi: 330 }, { date: '2026-10-01', cpi: 324 }, { date: '2026-09-01', cpi: 320 },
      { date: '2025-10-01', cpi: 300 }, { date: '2025-09-01', cpi: 299 },
    ];
    const s = indexStats(rows, 'cpi');
    expect(s.date).toBe('2026-10-01');
    expect(s.yoy).toBe(8);
    expect(s.mom).toBe(1.25);
  });

  it('returns null without enough history', () => {
    expect(indexStats([{ date: '2026-11-01', cpi: 1 }], 'cpi')).toBeNull();
  });
});

describe('sentiment', () => {
  it('scores are monotonic in fear and clamp at zero', () => {
    expect(vixScore(12)).toBeGreaterThan(vixScore(18));
    expect(vixScore(18)).toBeGreaterThan(vixScore(25));
    expect(vixScore(100)).toBe(0);
    expect(hyScore(250)).toBeGreaterThan(hyScore(400));
    expect(hyScore(2000)).toBe(0);
  });

  it('labels the index by band', () => {
    expect([10, 30, 50, 70, 90].map(fearGreedLabel)).toEqual(['extreme_fear', 'fear', 'neutral', 'greed', 'extreme_greed']);
  });

  it('puts the fear & greed average first', () => {
    const rows = [
      { date: '2026-12-02', vix: 15, hy_spread: 3.0, treasury_10y: 4.0 },
      { date: '2026-12-01', treasury_10y: 4.0 },
    ];
    const out = sentimentRows(rows);
    expect(out[0]).toMatchObject({ section: 'Fear & Greed', metric: 'Index' });
    expect(out.slice(1).map((r) => r.metric)).toEqual(['VIX', 'High Yield Spread', 'Safe Haven Demand']);
    // VIX 15 → 70, HY 300bps → 80, 10년물 평균과 같음 → 50
    expect(out[0].value).toBeCloseTo((70 + 80 + 50) / 3, 1);
    expect(sentimentRows([])).toEqual([]);
  });
});

describe('yoySeries', () => {
  it('converts levels to year-over-year and trims to the requested years', () => {
    const rows = ['2024-01-01', '2025-01-01', '2026-01-01'].map((date, i) => ({ date, value: 100 * 1.1 ** i }));
    const all = yoySeries(rows);
    expect(all.map((r) => r.date)).toEqual(['2025-01-01', '2026-01-01']);
    expect(all.every((r) => r.value === 10)).toBe(true);
    expect(yoySeries(rows, 'value', 1).map((r) => r.date)).toEqual(['2026-01-01']);
  });
});
