/**
 * SettingsPage — 설정 (/settings). 탭: 위젯(기본 → settings/WidgetSettings) · 증권 계좌(?tab=broker → settings/BrokerKeys)
 *
 * API 키 탭은 없다 — 플랫폼은 사용자 키를 서버에 두지 않는다. 데이터는 운영자 키(서버 환경 변수)와
 * 사용자 PC 의 로컬 Fetcher 로만 받는다. 증권 계좌 키는 그 PC 의 Fetcher 에만 저장된다.
 */
import { useSearchParams } from 'react-router-dom';
import { LayoutGrid, Landmark } from 'lucide-react';
import WidgetSettings from './WidgetSettings';
import BrokerKeys from './BrokerKeys';

const TABS = [
  // 'API 키' 탭은 뺐다 — 플랫폼은 사용자 키를 서버에 두지 않는다 (운영자 키 · 로컬 Fetcher 만)
  { id: 'widgets', label: '위젯',   icon: LayoutGrid },
  // 증권 계좌 키는 이 PC 의 로컬 Fetcher 에만 저장한다 (서버로 보내지 않는다)
  { id: 'broker',  label: '증권 계좌', icon: Landmark },
];

export default function SettingsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = TABS.some((t) => t.id === searchParams.get('tab')) ? searchParams.get('tab') : 'widgets';

  return (
    // 위젯 편집은 표 두 개와 미리보기를 나란히 놓으므로 키 탭보다 넓게 쓴다
    <div className={`px-6 py-6 mx-auto ${tab === 'widgets' ? 'max-w-7xl' : 'max-w-3xl'}`}>
      <div role="tablist" aria-label="설정" className="flex gap-1 mb-6 border-b border-gray-800">
        {TABS.map((t) => {
          const active = t.id === tab;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSearchParams(t.id === 'widgets' ? {} : { tab: t.id }, { replace: true })}
              className={`flex items-center gap-1.5 px-3 py-2 text-sm -mb-px border-b-2 transition-colors ${
                active ? 'border-cyan-500 text-white' : 'border-transparent text-gray-500 hover:text-gray-300'
              }`}
            >
              <t.icon size={14} /> {t.label}
            </button>
          );
        })}
      </div>
      {tab === 'broker' ? <BrokerKeys /> : <WidgetSettings />}
    </div>
  );
}

