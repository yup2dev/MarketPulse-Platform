"""헤더 메뉴 — 운영 menu_management 테이블. 응답은 MpResponse (results = 메뉴 행 · 트리).

  GET    /api/menu/list?pkg_type=MARKETPULSE        켜진 메뉴 (평평한 목록)
  GET    /api/menu/hierarchy?pkg_type=MARKETPULSE   트리 — results 에 루트 노드, 노드마다 children (화면 머리줄이 쓴다)
                                                    user_type_cd 가 있는 메뉴는 그 역할(users.role)에게만 (admin)
  GET    /api/menu/first-page                       첫 화면 메뉴 (없으면 빈 목록)
  POST   /api/menu/create                           (관리자) 새 메뉴
  PUT    /api/menu/update/{menu_id}                 (관리자) 보낸 칸만
  DELETE /api/menu/delete/{menu_id}                 (관리자) use_yn='N' 로 숨긴다

읽기는 로그인 없이 된다 — 로그인 화면 전에도 메뉴 이름을 그릴 수 있게.
메뉴가 곧 화면이다 — menu_path 가 화면 주소('/stock'), 2단계 행이 그 화면의 탭('/stock?tab=chart').
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.deps import get_db, get_user_id, require_admin
from MarketPulsePlatform.app.services.menu_service import MenuService
from MarketPulsePlatform.core import InvalidParamsError, MpResponse, NotFoundError

router = APIRouter(prefix="/api/menu", tags=["menu"])

PROVIDER = "db"
PKG = Query("MARKETPULSE", description="패키지 구분")


class MenuCreate(BaseModel):
    menu_id: str
    pkg_type: str = "MARKETPULSE"
    menu_name: str
    menu_level: int
    menu_icon: Optional[str] = None
    menu_parent_id: Optional[str] = None
    menu_path: str
    menu_script: Optional[str] = None
    user_type_cd: Optional[str] = None
    menu_desc: Optional[str] = None
    display_seq: int = 0
    use_yn: str = "Y"
    first_page_yn: str = "N"


class MenuUpdate(BaseModel):
    menu_name: Optional[str] = None
    menu_icon: Optional[str] = None
    menu_path: Optional[str] = None
    menu_script: Optional[str] = None
    menu_desc: Optional[str] = None
    display_seq: Optional[int] = None
    use_yn: Optional[str] = None
    first_page_yn: Optional[str] = None


@router.get("/list")
def menu_list(pkg_type: str = PKG, db: Session = Depends(get_db)) -> MpResponse:
    return MpResponse(results=[m.to_dict() for m in MenuService.get_all_menus(db, pkg_type)], provider=PROVIDER)


@router.get("/hierarchy")
def menu_hierarchy(pkg_type: str = PKG, user_id: Optional[str] = Depends(get_user_id),
                   db: Session = Depends(get_db)) -> MpResponse:
    user = db.get(User, user_id) if user_id else None
    role = (user.role or "").lower() if user else None
    return MpResponse(results=MenuService.get_menus_by_user_type(db, role or None, pkg_type), provider=PROVIDER)


@router.get("/first-page")
def first_page(pkg_type: str = PKG, db: Session = Depends(get_db)) -> MpResponse:
    menu = MenuService.get_first_page(db, pkg_type)
    return MpResponse(results=[menu.to_dict()] if menu else [], provider=PROVIDER)


@router.post("/create")
def create_menu(body: MenuCreate, db: Session = Depends(get_db), _: User = Depends(require_admin)) -> MpResponse:
    if MenuService.get_menu_by_id(db, body.menu_id):
        raise InvalidParamsError(f"Menu '{body.menu_id}' already exists", status_code=400, code="menu_exists")
    return MpResponse(results=[MenuService.create_menu(db, body.model_dump()).to_dict()], provider=PROVIDER)


@router.put("/update/{menu_id}")
def update_menu(menu_id: str, body: MenuUpdate, db: Session = Depends(get_db),
                _: User = Depends(require_admin)) -> MpResponse:
    menu = MenuService.update_menu(db, menu_id, body.model_dump(exclude_none=True))
    if not menu:
        raise NotFoundError(f"Menu '{menu_id}' not found")
    return MpResponse(results=[menu.to_dict()], provider=PROVIDER)


@router.delete("/delete/{menu_id}")
def delete_menu(menu_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)) -> MpResponse:
    if not MenuService.delete_menu(db, menu_id):
        raise NotFoundError(f"Menu '{menu_id}' not found")
    return MpResponse(results=[], provider=PROVIDER, extra={"deleted": menu_id})
