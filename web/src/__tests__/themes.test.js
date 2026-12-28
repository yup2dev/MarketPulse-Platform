import { describe, expect, it, vi } from 'vitest';

vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {}, removeItem: () => {} });
vi.mock('../widget/engine/Plot', () => ({ default: () => null, FONT: '', withAlpha: (c) => c }));

const {
  THEME_EXAMPLES, canProject, isTheme, newTheme, themeDefinition, themeDraft, themeProblem, themeSpec,
} = await import('../widget/registry/themes');

const paramsOf = (def) => Object.fromEntries(def.params.map((p) => [p.param_name, p.param_value]));

describe('themes', () => {
  it('examples are complete and survive a save and reopen', () => {
    for (const example of THEME_EXAMPLES) {
      expect(themeProblem(example)).toBeNull();
      const def = themeDefinition(example);
      expect(isTheme(def)).toBe(true);
      expect(themeDraft({ ...def, widget_id: null })).toEqual(example);
    }
  });

  it('sends only the parameters the calculation uses', () => {
    const d = { ...newTheme(), symbols: ['JPM', 'C'], base_symbols: ['AMZN'], base_item: 'Revenue', projection: true };
    expect(paramsOf(themeDefinition(d))).toEqual({ theme: 'custom', symbols: 'JPM,C', item: 'Revenue', measure: 'stack', period: 'quarter' });
    expect(paramsOf(themeDefinition({ ...d, period: 'annual' })).projection).toBe('true');
    expect(paramsOf(themeDefinition({ ...newTheme('fred'), symbols: ['GDP'] }))).toEqual({ theme: 'custom', symbols: 'GDP', measure: 'value', period: 'quarter' });
  });

  it('says what is missing', () => {
    expect(themeProblem(newTheme())).toContain('회사');
    expect(themeProblem({ ...newTheme(), symbols: ['A'], measure: 'ratio' })).toContain('항목(B)');
    expect(themeProblem({ ...newTheme('fred'), symbols: ['A'], measure: 'ratio' })).toContain('두 개');
    expect(canProject({ ...newTheme(), period: 'annual' }, '재무상태')).toBe(false);
  });

  it('draws like the built-in theme widgets', () => {
    const spec = themeSpec(themeDefinition(THEME_EXAMPLES[2]));
    expect(spec).toMatchObject({ view: 'stackedBar', source: 'sec', options: { x: 'period' } });
    expect(spec.api.endpoint).toContain('/data/sec/ThemeSeries?theme=custom&symbols=MSFT%2CGOOGL');
    expect(spec.api.endpoint).toContain('item=Research%20%26%20Development');
  });

  it('leaves other widgets alone', () => {
    expect(isTheme(null)).toBe(false);
    expect(isTheme({ model: 'ThemeSeries', params: [{ param_name: 'theme', param_value: 'federal_debt' }] })).toBe(false);
  });
});
