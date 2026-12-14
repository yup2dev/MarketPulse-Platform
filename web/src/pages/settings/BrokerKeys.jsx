/**
 * BrokerKeys — 설정 › 증권 계좌 (?tab=broker). 한국투자증권(KIS) 본인 계좌 키를 이 PC 의 로컬 Fetcher 에 저장한다.
 *
 * 키는 백엔드로 가지 않는다 — 127.0.0.1:8765 의 /keys 만 부른다 (common/api/localFetcher).
 * Fetcher 는 Windows DPAPI 로 암호화해 이 PC 사용자 폴더에 둔다. 화면에는 가린 값만 돌아온다.
 * 이 키로 도는 모델: kis/EquityQuote · EquityHistorical · StockRisk(시세 · 차트 · 베타) · AccountBalance(잔고) ·
 * OrderPreview(주문 미리보기 — 실제 주문은 꺼져 있다). 운영 서버에는 KIS 키가 없다 — 모든 KIS 조회가 이 키로 이 PC 에서 돈다.
 */
import { useCallback, useEffect, useState } from 'react';
import { KeyRound, Save, Trash2, ShieldCheck, Download, RefreshCw } from 'lucide-react';
import { notify, confirmDialog, getFetcherKeys, saveFetcherKeys, clearFetcherKeys } from '../../common';

const FETCHER_DOWNLOAD_URL = 'https://github.com/yup2dev/MarketPulse-Platform/releases/latest';

const FIELDS = [
  { key: 'appkey', label: 'App Key', secret: true, placeholder: 'KIS Developers 에서 발급한 App Key' },
  { key: 'appsecret', label: 'App Secret', secret: true, placeholder: 'App Secret' },
  { key: 'account', label: '계좌번호', secret: false, placeholder: '12345678-01 (종합계좌 8자리-상품코드 2자리)' },
];

export default function BrokerKeys() {
  const [state, setState] = useState('checking');   // checking | offline | ready
  const [saved, setSaved] = useState({});            // 칸 → 가린 값 | null
  const [inputs, setInputs] = useState({});
  const [env, setEnv] = useState('real');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setState('checking');
    const body = await getFetcherKeys();
    if (!body) { setState('offline'); return; }
    const kis = body.keys?.kis || {};
    setSaved(kis);
    setEnv(kis.env === 'paper' ? 'paper' : 'real');
    setState('ready');
  }, []);

  useEffect(() => { load(); }, [load]);

  const save = async () => {
    // 입력한 칸만 보낸다 — 비워 둔 칸은 저장된 값을 그대로 둔다
    const values = Object.fromEntries(Object.entries(inputs).filter(([, v]) => v.trim()).map(([k, v]) => [k, v.trim()]));
    if ((saved.env || 'real') !== env) values.env = env;
    if (!Object.keys(values).length) { notify.info('바뀐 값이 없습니다.'); return; }
    setBusy(true);
    try {
      const body = await saveFetcherKeys('kis', values);
      setSaved(body.keys?.kis || {});
      setInputs({});
      notify.success('이 PC 의 Fetcher 에 저장했습니다.');
    } catch (e) {
      notify.error(`저장 실패: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const clear = async () => {
    const ok = await confirmDialog({ title: 'KIS 키 지우기', message: '이 PC 에 저장한 KIS 키와 계좌번호를 모두 지웁니다.', okText: '지우기', danger: true });
    if (!ok) return;
    setBusy(true);
    try {
      const body = await clearFetcherKeys('kis');
      setSaved(body.keys?.kis || {});
      setEnv('real');
      notify.success('지웠습니다.');
    } catch (e) {
      notify.error(`지우기 실패: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const complete = saved.appkey && saved.appsecret && saved.account;

  return (
    <div className="max-w-2xl space-y-4">
      <div className="rounded-lg border border-gray-800 bg-gray-900/60 p-4 text-sm text-gray-300 space-y-2">
        <div className="flex items-center gap-2 text-white font-medium"><ShieldCheck size={16} className="text-cyan-400" /> 키는 이 PC 에만 저장됩니다</div>
        <p className="text-gray-400 leading-relaxed">
          매매까지 가능한 키라 서버에는 보내지 않습니다. 로컬 Fetcher 가 Windows 계정 암호화(DPAPI)로 저장하고,
          시세 · 차트 · 위험 지표 · 잔고 요청이 오면 이 PC 에서 KIS 를 직접 부른 뒤 결과만 돌려줍니다.
          주문 보내기는 꺼져 있습니다 — 주문 미리보기만 됩니다.
        </p>
      </div>

      {state === 'checking' && <div className="text-sm text-gray-500">로컬 Fetcher 확인 중…</div>}

      {state === 'offline' && (
        <div className="rounded-lg border border-amber-700/50 bg-amber-900/10 p-4 text-sm space-y-3">
          <p className="text-amber-200">로컬 Fetcher 가 실행 중이 아니거나 이전 버전입니다 (1.1.0 이상 필요).</p>
          <div className="flex gap-2">
            <a href={FETCHER_DOWNLOAD_URL} target="_blank" rel="noreferrer"
               className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 text-white text-xs">
              <Download size={13} /> Fetcher 받기
            </a>
            <button type="button" onClick={load}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-gray-700 hover:bg-gray-800 text-gray-300 text-xs">
              <RefreshCw size={13} /> 다시 확인
            </button>
          </div>
        </div>
      )}

      {state === 'ready' && (
        <div className="rounded-lg border border-gray-800 p-4 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-white font-medium"><KeyRound size={16} /> 한국투자증권 (KIS)</div>
            <span className={`text-xs px-2 py-0.5 rounded ${complete ? 'bg-emerald-900/40 text-emerald-300' : 'bg-gray-800 text-gray-400'}`}>
              {complete ? '설정됨' : '미설정'}
            </span>
          </div>

          {FIELDS.map((f) => (
            <label key={f.key} className="block text-sm">
              <span className="text-gray-400">{f.label}</span>
              {saved[f.key] && <span className="ml-2 text-xs text-gray-500">저장됨: {saved[f.key]}</span>}
              <input
                type={f.secret ? 'password' : 'text'}
                autoComplete="off"
                value={inputs[f.key] || ''}
                onChange={(e) => setInputs((s) => ({ ...s, [f.key]: e.target.value }))}
                placeholder={saved[f.key] ? '바꿀 때만 입력' : f.placeholder}
                className="mt-1 w-full rounded bg-gray-900 border border-gray-700 px-3 py-2 text-gray-100 focus:outline-none focus:border-cyan-600"
              />
            </label>
          ))}

          <div className="text-sm">
            <span className="text-gray-400">서버</span>
            <div className="mt-1 flex gap-2">
              {[['real', '실전투자'], ['paper', '모의투자']].map(([id, label]) => (
                <button key={id} type="button" onClick={() => setEnv(id)}
                        className={`px-3 py-1.5 rounded text-xs border ${env === id ? 'border-cyan-500 text-white bg-cyan-900/30' : 'border-gray-700 text-gray-400 hover:bg-gray-800'}`}>
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex gap-2 pt-1">
            <button type="button" onClick={save} disabled={busy}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-sm">
              <Save size={14} /> 저장
            </button>
            {(saved.appkey || saved.appsecret || saved.account) && (
              <button type="button" onClick={clear} disabled={busy}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-gray-700 hover:bg-gray-800 text-gray-300 text-sm">
                <Trash2 size={14} /> 지우기
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
