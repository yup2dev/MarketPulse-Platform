/**
 * SymbolPicker — 화면 머리줄의 종목 고르기 (종목 분석 화면).
 *
 * 지금 종목(코드 + 이름)을 버튼으로 보이고, 누르면 검색 입력(SymbolAutocomplete — 국내 · 해외 종목 마스터)이 열린다.
 * 고르면 onSelect(symbol) 후 닫힌다. Esc · 바깥 누르기로도 닫힌다.
 *
 * props: symbol, onSelect(symbol)
 */
import { useEffect, useRef, useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { apiClient, API_BASE } from '..';
import SymbolAutocomplete from './SymbolAutocomplete';

/** 종목 이름 — 종목 마스터(db StockList)에서. 모르면 '' */
function useSymbolName(symbol) {
  const [names, setNames] = useState({});
  useEffect(() => {
    if (!symbol || names[symbol] !== undefined) return undefined;
    let alive = true;
    apiClient.get(`${API_BASE}/data/db/StockList?symbols=${encodeURIComponent(symbol)}`)
      .then((data) => (data.results || [])[0]?.ticker_nm || '')
      .catch(() => '')
      .then((name) => { if (alive) setNames((prev) => ({ ...prev, [symbol]: name })); });
    return () => { alive = false; };
  }, [symbol, names]);
  return names[symbol] || '';
}

export default function SymbolPicker({ symbol, onSelect }) {
  const [open, setOpen] = useState(false);
  const boxRef = useRef(null);
  const name = useSymbolName(symbol);

  useEffect(() => {
    if (!open) return undefined;
    const outside = (e) => { if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false); };
    const escape = (e) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', outside);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('mousedown', outside);
      document.removeEventListener('keydown', escape);
    };
  }, [open]);

  return (
    <div ref={boxRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={`종목 선택 — 지금 ${symbol}${name ? ` ${name}` : ''}`}
        className="flex items-center gap-1.5 px-2 py-1 text-xs rounded border border-gray-700 hover:bg-gray-800 transition-colors max-w-[240px]"
      >
        <span className="font-mono font-semibold text-gray-200">{symbol}</span>
        {name && <span className="text-gray-400 truncate">{name}</span>}
        <ChevronDown size={12} className="text-gray-500 flex-shrink-0" />
      </button>
      {open && (
        <div role="dialog" aria-label="종목 선택" className="absolute right-0 z-[300] mt-1 w-72 p-2 rounded border border-gray-700 bg-[#0d0d12] shadow-2xl">
          <SymbolAutocomplete
            compact
            clearOnSelect
            autoFocus
            placeholder="종목 코드 · 이름 (AAPL, 삼성전자)"
            onSelect={(s) => { onSelect(String(s.symbol).toUpperCase()); setOpen(false); }}
          />
        </div>
      )}
    </div>
  );
}
