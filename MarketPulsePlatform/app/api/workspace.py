"""화면 배치(워크스페이스) — 화면(+탭)마다 위젯 그리드를 저장한다. /api/workspace/*  (로그인, 운영 user_workspaces 테이블)

  GET    /api/workspace?screen=dashboard      그 화면의 내 배치들 (기본 먼저)
  POST   /api/workspace                       {screen, name, layout, widgets, is_default} → 201
  PUT    /api/workspace/{id}                  {name?, layout?, widgets?} — 보낸 것만
  DELETE /api/workspace/{id}                  → 204
  POST   /api/workspace/{id}/default          그 화면의 기본 배치로

응답 행은 UserWorkspace.to_dict() — {id, user_id, screen, name, is_default, layout, widgets, created_at, updated_at}.
layout · widgets 는 화면이 정한 모양 그대로 JSON 으로 저장한다. 기본 배치는 화면마다 하나.
"""
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.deps import get_current_user, get_db
from MarketPulsePlatform.app.services.workspace_service import WorkspaceService
from MarketPulsePlatform.core import NotFoundError

router = APIRouter(prefix="/api/workspace", tags=["workspace"])


class WorkspaceCreate(BaseModel):
    screen: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    layout: List[Any] = Field(default_factory=list)
    widgets: List[Any] = Field(default_factory=list)
    is_default: bool = False


class WorkspaceUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    layout: Optional[List[Any]] = None
    widgets: Optional[List[Any]] = None


def _found(ws):
    if not ws:
        raise NotFoundError("Workspace not found")
    return ws.to_dict()


@router.get("")
def list_workspaces(screen: str = Query(..., description="화면 이름 (예: dashboard)"),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [ws.to_dict() for ws in WorkspaceService.get_workspaces(db, user.user_id, screen)]


@router.post("", status_code=201)
def create_workspace(body: WorkspaceCreate, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    return WorkspaceService.create_workspace(db, user.user_id, body.screen, body.name, body.layout, body.widgets,
                                             body.is_default).to_dict()


@router.put("/{workspace_id}")
def update_workspace(workspace_id: str, body: WorkspaceUpdate, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    return _found(WorkspaceService.update_workspace(db, user.user_id, workspace_id, body.name, body.layout, body.widgets))


@router.delete("/{workspace_id}", status_code=204)
def delete_workspace(workspace_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    if not WorkspaceService.delete_workspace(db, user.user_id, workspace_id):
        raise NotFoundError("Workspace not found")
    return Response(status_code=204)


@router.post("/{workspace_id}/default")
def set_default_workspace(workspace_id: str, user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> dict[str, Any]:
    return _found(WorkspaceService.set_default(db, user.user_id, workspace_id))
