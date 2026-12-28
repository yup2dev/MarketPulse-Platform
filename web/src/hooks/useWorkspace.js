/**
 * useWorkspace — convenience hook for a single screen's workspace.
 *
 * Usage:
 *   const { workspace, workspaces, saveLayout, createWorkspace, isDirty, isLoading }
 *     = useWorkspace('dashboard');
 *
 * 스토어 전체가 아니라 이 화면의 칸만 구독한다 — 전체를 구독하면 다른 화면의 저장 · 로딩에도 대시보드가 다시 그려진다.
 * 스토어 동작(action)은 바뀌지 않는 함수라 getState() 로 한 번 묶는다.
 */
import { useEffect, useMemo } from 'react';
import useWorkspaceStore from '../store/workspaceStore';

const EMPTY = [];

export default function useWorkspace(screen) {
  const workspaces = useWorkspaceStore((s) => s.workspaces[screen]) || EMPTY;
  const activeId = useWorkspaceStore((s) => s.activeId[screen]);
  const isDirty = useWorkspaceStore((s) => s.pendingChanges[screen] || false);
  const isLoading = useWorkspaceStore((s) => s.loading[screen] || false);

  // Load workspaces on mount (if not already loaded)
  useEffect(() => {
    if (!screen) return;
    const store = useWorkspaceStore.getState();
    if (!store.workspaces[screen]) store.loadWorkspaces(screen);
  }, [screen]);

  const actions = useMemo(() => {
    const store = useWorkspaceStore.getState();
    return {
      saveLayout: (layout, widgets) => store.saveLayout(screen, layout, widgets),
      createWorkspace: (name) => store.createWorkspace(screen, name),
      deleteWorkspace: (id) => store.deleteWorkspace(screen, id),
      setActive: (id) => store.setActive(screen, id),
      setDefault: (id) => store.setDefault(screen, id),
      markDirty: () => store.markDirty(screen),
      renameWorkspace: (id, name) => store.renameWorkspace(screen, id, name),
    };
  }, [screen]);

  const workspace = workspaces.find((w) => w.id === activeId) || workspaces[0] || null;

  return { workspace, workspaces, isDirty, isLoading, ...actions };
}
