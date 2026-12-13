/**
 * McpConnect — "내 Claude 로 쓰기". Claude Code · Claude Desktop 에 MarketPulse MCP 서버(/api/mcp)를 붙이는 안내.
 * 서버에는 Anthropic 키가 없다 — 사용자 자신의 Claude 가 플랫폼 도구(데이터 조회 · 내 관심종목 · 포트폴리오, 읽기만)를 부른다.
 * 토큰은 POST /api/copilot/mcp-token 이 만든다 (기본 30일). 화면에 한 번 보여 주고 저장하지 않는다.
 */
import { useState } from 'react';
import { Check, Copy, KeyRound, Loader2, Plug } from 'lucide-react';
import { API_BASE, API_BASE_URL, apiClient, notify } from '../common';

const mcpUrl = (path) => `${API_BASE_URL || window.location.origin}${path || '/api/mcp'}`;

function CopyBlock({ label, text }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 1500);
    } catch {
      notify.fail(null, '복사하지 못했어요 — 직접 선택해 복사하세요');
    }
  };
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between">
        <span className="text-[11px] font-semibold text-gray-400">{label}</span>
        <button onClick={copy} className="flex items-center gap-1 px-1.5 py-0.5 text-[10px] text-gray-400 hover:text-white hover:bg-gray-800 rounded"
          aria-label={`${label} 복사`}>
          {done ? <Check size={11} className="text-green-400" /> : <Copy size={11} />} {done ? '복사됨' : '복사'}
        </button>
      </div>
      <pre className="p-2 bg-black/40 border border-gray-800 rounded text-[10.5px] text-cyan-200 whitespace-pre-wrap break-all font-mono leading-relaxed select-all">{text}</pre>
    </div>
  );
}

export default function McpConnect({ panelOff }) {
  const [issued, setIssued] = useState(null);   // {token, expires_days, path}
  const [busy, setBusy] = useState(false);

  const issue = async () => {
    setBusy(true);
    try {
      setIssued(await apiClient.post(`${API_BASE}/copilot/mcp-token`, {}));
    } catch (e) {
      notify.fail(e, '연결 토큰을 만들지 못했어요 (로그인이 필요해요)');
    } finally {
      setBusy(false);
    }
  };

  const url = mcpUrl(issued?.path);
  const token = issued?.token;
  const code = token && `claude mcp add --transport http marketpulse ${url} --header "Authorization: Bearer ${token}"`;
  const desktop = token && JSON.stringify({
    mcpServers: {
      marketpulse: {
        command: 'npx',
        args: ['-y', 'mcp-remote', url, '--header', 'Authorization:${MP_AUTH}'],
        env: { MP_AUTH: `Bearer ${token}` },
      },
    },
  }, null, 2);

  return (
    <div className="p-3 bg-gray-900/60 border border-gray-800 rounded-lg space-y-3 text-[12px] text-gray-300 leading-relaxed">
      <div className="flex items-center gap-2">
        <Plug size={14} className="text-cyan-400" />
        <span className="font-semibold text-gray-100">내 Claude 로 쓰기 (MCP)</span>
      </div>
      <p className="text-[11.5px] text-gray-400">
        {panelOff && <>이 서버의 Copilot 패널은 꺼져 있어요. </>}
        Claude Code · Claude Desktop 에 MarketPulse 를 연결하면, 내 Claude 가 플랫폼 데이터와 내 관심종목 · 포트폴리오를
        직접 조회해 답해요. 서버에 AI 키가 필요 없어요.
      </p>

      {!token ? (
        <button onClick={issue} disabled={busy}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12px] font-medium bg-cyan-600 hover:bg-cyan-500 text-white disabled:opacity-50">
          {busy ? <Loader2 size={13} className="animate-spin" /> : <KeyRound size={13} />} 연결 토큰 만들기
        </button>
      ) : (
        <>
          <CopyBlock label="Claude Code — 터미널에서" text={code} />
          <CopyBlock label="Claude Desktop — claude_desktop_config.json (Node.js 필요)" text={desktop} />
          <ul className="list-disc pl-4 text-[11px] text-gray-500 space-y-0.5">
            <li>토큰은 {issued.expires_days}일 동안 쓸 수 있고, 지금만 보여요. 만료되면 다시 만드세요.</li>
            <li>이 토큰을 가진 사람은 내 관심종목 · 포트폴리오를 읽을 수 있어요. 공유하지 마세요.</li>
            <li>도구는 읽기만 해요 — 모델 목록 · 파라미터 확인 · 데이터 조회 · 내 관심종목 · 내 포트폴리오.</li>
          </ul>
        </>
      )}
    </div>
  );
}
