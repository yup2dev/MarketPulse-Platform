/**
 * 매크로 요약 계산 — fred 묶음 모델(1행 = 날짜 하나, 칸마다 시리즈)의 행 → 화면이 쓰는 요약.
 *
 *   cpiDecomposition(rows)   InflationDecomposition → { rows: 구성요소(가중치 · YoY · 기여도), meta: 헤드라인 · 근원 }
 *   laborRows(rows)          LaborMarketIndicators  → [{ section, metric, value, unit, status }]
 *   sentimentRows(rows)      MarketSentiment        → [{ section, metric, value, unit, score, status }] (맨 앞이 공포·탐욕 지수)
 *
 * 서버의 묶음 모델은 이 계산에 필요한 만큼의 관측을 준다 (CPI · 임금 14개월, 10년물 20일 …).
 * 전년 대비는 위치가 아니라 날짜로 찾는다 — FRED 가 미발표 달(2025-10 셧다운)을 비워 두기 때문이다.
 * 계산은 index_analyzer 의 services/analysis/macro (inflation · labor · conditions) 와 같다.
 */

/** 행들에서 한 칸의 [날짜, 값] — 값 있는 것만, 최신이 앞 */
export function points(rows, key) {
  return (rows || [])
    .filter((r) => r?.date != null && r[key] != null && Number.isFinite(Number(r[key])))
    .map((r) => [String(r.date).slice(0, 10), Number(r[key])])
    .sort((a, b) => b[0].localeCompare(a[0]));
}

/** 'YYYY-MM-DD' 를 months 개월 옮긴다 (일자 유지 — FRED 월간은 01) */
export function shiftMonth(ymd, months) {
  const total = Number(ymd.slice(0, 4)) * 12 + Number(ymd.slice(5, 7)) - 1 + months;
  const y = Math.floor(total / 12);
  const m = (total % 12) + 1;
  return `${String(y).padStart(4, '0')}-${String(m).padStart(2, '0')}${ymd.slice(7, 10)}`;
}

/** byDate[ymd] 의 months 개월 전 대비 변화율 (%) — 어느 한쪽이 없거나 0 이면 null */
export function pctChangeAt(byDate, ymd, months = 12) {
  const cur = byDate.get(ymd);
  const ago = byDate.get(shiftMonth(ymd, -months));
  if (cur == null || !ago) return null;
  return ((cur - ago) / ago) * 100;
}

const round = (v, digits) => (v == null ? null : Math.round(v * 10 ** digits) / 10 ** digits);
const clamp100 = (x) => Math.max(0, Math.min(100, x));

// ── 인플레이션 ────────────────────────────────────────────────────────────────
// 기여도(%p) = 가중치(%) × YoY(%) / 100. 가중치는 FRED 에 없는 BLS CPI relative importance 라 상수로 둔다
// (BLS 는 매년 1월에 갱신). 구성요소 다섯은 서로 겹치지 않고 합이 100.

export const CPI_WEIGHTS_VINTAGE = 'BLS CPI-U relative importance, Dec 2023 (approx.)';
export const CPI_COMPONENTS = [
  // [묶음 칸, 화면 이름, FRED 시리즈, 가중치 %]
  ['food', 'Food', 'CPIUFDSL', 13.6],
  ['energy', 'Energy', 'CPIENGSL', 6.7],
  ['core_goods', 'Goods (ex-food, energy)', 'CUSR0000SACL1E', 19.0],
  ['shelter', 'Shelter', 'CUSR0000SAH1', 36.2],
  ['core_services', 'Services (ex-shelter)', 'CUSR0000SASL2RS', 24.5],
];

/**
 * 월간 지수 → 최신값 · YoY · MoM. 최신월의 전년동월이 비었으면 YoY 가 나오는 달로 물러난다 (최대 2개월) —
 * 그 달이 date 로 나가므로 화면은 어느 달 값인지 그대로 보여 준다.
 */
export function indexStats(rows, key) {
  const pts = points(rows, key);
  const byDate = new Map(pts);
  for (const [d, cur] of pts.slice(0, 3)) {
    const yoy = pctChangeAt(byDate, d, 12);
    if (yoy == null) continue;
    return { date: d, current: round(cur, 3), yoy: round(yoy, 2), mom: round(pctChangeAt(byDate, d, 1), 2) };
  }
  return null;
}

export function cpiDecomposition(rows) {
  const components = CPI_COMPONENTS.map(([key, category, seriesId, weight]) => {
    const st = indexStats(rows, key);
    const yoy = st?.yoy ?? null;
    return {
      category, weight, yoy_change: yoy,
      contribution: yoy != null ? round((weight * yoy) / 100, 2) : null,
      series_id: seriesId, date: st?.date ?? null,
    };
  });
  const latest = (key) => round(points(rows, key)[0]?.[1] ?? null, 2);
  const contribs = components.map((c) => c.contribution).filter((v) => v != null);
  return {
    rows: components.some((c) => c.yoy_change != null) ? components : [],
    meta: {
      headline: indexStats(rows, 'headline'),
      core: indexStats(rows, 'core'),
      sticky_core_cpi_yoy: latest('sticky_core_cpi_yoy'),
      flexible_core_cpi_yoy: latest('flexible_core_cpi_yoy'),
      breakeven_5y: latest('breakeven_5y'),
      breakeven_10y: latest('breakeven_10y'),
      sum_of_contributions: contribs.length ? round(contribs.reduce((a, b) => a + b, 0), 2) : null,
      weights_vintage: CPI_WEIGHTS_VINTAGE,
    },
  };
}

// ── 고용 ──────────────────────────────────────────────────────────────────────

/** 시리즈별 최신값 → 대시보드 행 + 실업률 · 이직률 · 신규 청구로 만든 노동시장 열기 (0~100) */
export function laborRows(rows) {
  const out = [];
  const heat = [];
  const add = (section, metric, value, unit, extra = {}) => {
    if (value != null) out.push({ section, metric, value, unit, ...extra });
  };
  const last = (key) => points(rows, key)[0]?.[1] ?? null;
  const int = (v) => (v == null ? null : Math.trunc(v));

  const u3pts = points(rows, 'unemployment_rate');
  if (u3pts.length) {
    const u3 = u3pts[0][1];
    let status = 'stable';
    if (u3pts.length >= 2) {
      const prev = u3pts[1][1];
      status = u3 < prev - 0.1 ? 'improving' : u3 > prev + 0.1 ? 'deteriorating' : 'stable';
    }
    add('Unemployment', 'U3 Rate', round(u3, 1), '%', { status });
    heat.push(clamp100(100 - u3 * 20));
  }
  add('Unemployment', 'U6 Rate', round(last('u6_rate'), 1), '%');
  add('Unemployment', 'Participation Rate', round(last('participation_rate'), 1), '%');

  const payroll = points(rows, 'nonfarm_payroll');
  if (payroll.length >= 2) {
    add('Job Market', 'Nonfarm Payrolls', int(payroll[0][1]), 'K');
    add('Job Market', 'Payroll Change MoM', int(payroll[0][1] - payroll[1][1]), 'K');
  }
  add('Job Market', 'JOLTS Openings', int(last('job_openings')), 'K');
  const quits = last('quits_rate');
  if (quits != null) {
    add('Job Market', 'Quits Rate', round(quits, 1), '%');
    heat.push(Math.min(100, quits * 40));
  }
  const claims = last('initial_claims');
  if (claims != null) {
    add('Job Market', 'Initial Claims', int(claims), '');
    heat.push(clamp100(100 - (claims - 200000) / 2000));
  }
  add('Job Market', 'Continuing Claims', int(last('continuing_claims')), '');

  const earnings = points(rows, 'hourly_earnings');
  if (earnings.length) {
    add('Wages', 'Hourly Earnings', round(earnings[0][1], 2), '$/hr');
    add('Wages', 'Earnings YoY', round(pctChangeAt(new Map(earnings), earnings[0][0], 12), 2), '%');
  }
  add('Wages', 'Unit Labor Cost', round(last('unit_labor_cost'), 1), '');
  add('Wages', 'Productivity', round(last('productivity'), 1), '');

  if (heat.length) add('Heat Index', 'Labor Market Heat', round(heat.reduce((a, b) => a + b, 0) / heat.length, 1), '/100');
  return out;
}

// ── 시장 심리 ─────────────────────────────────────────────────────────────────

export function vixScore(v) {
  if (v < 15) return 100 - ((v - 10) / 5) * 30;
  if (v < 20) return 70 - ((v - 15) / 5) * 40;
  if (v < 30) return 30 - ((v - 20) / 10) * 20;
  return Math.max(0, 10 - ((v - 30) / 10) * 10);
}

/** 하이일드 스프레드 점수 — bps 로 받는다 */
export function hyScore(bps) {
  if (bps < 300) return 100 - ((300 - bps) / 100) * 20;
  if (bps < 500) return 80 - ((bps - 300) / 200) * 50;
  return Math.max(0, 30 - ((bps - 500) / 500) * 30);
}

export const fearGreedLabel = (s) => (s < 20 ? 'extreme_fear' : s < 40 ? 'fear' : s < 60 ? 'neutral' : s < 80 ? 'greed' : 'extreme_greed');

/** VIX · 하이일드 스프레드 · 10년물(최근 평균 대비)을 점수로 → 평균이 공포·탐욕 지수 (맨 앞 행) */
export function sentimentRows(rows) {
  const out = [];
  const scores = [];

  const vix = points(rows, 'vix')[0]?.[1];
  if (vix != null) {
    const score = round(vixScore(vix), 1);
    const status = vix < 15 ? 'low' : vix < 20 ? 'normal' : vix < 30 ? 'elevated' : 'high';
    out.push({ section: 'Components', metric: 'VIX', value: round(vix, 2), unit: '', score, status,
      percentile: round(clamp100(((vix - 10) / 70) * 100), 1) });
    scores.push(score);
  }

  // FRED BAMLH0A0HYM2 는 % 단위 (3.48 = 348bps)
  const hy = points(rows, 'hy_spread')[0]?.[1];
  if (hy != null) {
    const bps = hy * 100;
    const score = round(hyScore(bps), 1);
    out.push({ section: 'Components', metric: 'High Yield Spread', value: round(bps, 0), unit: 'bps', score });
    scores.push(score);
  }

  const dgs10 = points(rows, 'treasury_10y');
  if (dgs10.length >= 2) {
    const cur = dgs10[0][1];
    const avg = dgs10.reduce((a, [, v]) => a + v, 0) / dgs10.length;
    const score = round(clamp100(50 - (cur - avg) * 10), 1);
    out.push({ section: 'Components', metric: 'Safe Haven Demand', value: round(cur, 2), unit: '%', score });
    scores.push(score);
  }

  if (scores.length) {
    const fg = round(scores.reduce((a, b) => a + b, 0) / scores.length, 1);
    out.unshift({ section: 'Fear & Greed', metric: 'Index', value: fg, unit: '/100', status: fearGreedLabel(fg) });
  }
  return out;
}

// ── 수준 → 전년 대비 ──────────────────────────────────────────────────────────

/**
 * 수준 시계열 → 전년 같은 때 대비 (%) — 비교 시점은 날짜로 찾는다 (월 · 분기 통계는 기간 첫날).
 * years 를 주면 최신 관측에서 그만큼만 남긴다 (전년 값을 위해 1년 더 받은 앞부분을 잘라낸다).
 */
export function yoySeries(rows, key = 'value', years = null) {
  const byDate = new Map(points(rows, key));
  const out = (rows || [])
    .filter((r) => r?.date != null)
    .map((r) => ({ ...r, [key]: round(pctChangeAt(byDate, String(r.date).slice(0, 10), 12), 2) }))
    .filter((r) => r[key] != null);
  if (!years || !out.length) return out;
  const latest = out.reduce((m, r) => (String(r.date) > m ? String(r.date) : m), '');
  const from = shiftMonth(latest.slice(0, 10), -12 * years);
  return out.filter((r) => String(r.date).slice(0, 10) > from);
}
