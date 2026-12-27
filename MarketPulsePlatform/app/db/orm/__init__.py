"""앱 DB 테이블.

    user.py           users · 포트폴리오 · 관심 종목 · 알림 · 노트 · 워크스페이스 · 백테스트 · 위젯(user_widgets 계열) · 퀀트
    data_catalog.py   data_sources · data_models · data_model_* — 등록된 (provider, model) 의 파라미터 · 칸 (위젯 만들기)
    menu.py           menu_management
    codes.py          common_codes · quant_factor_catalog — 코드 대신 DB 행으로 두는 기준 정보

빈 DB 에서는 이 선언대로 표를 만든다 (db/session). 기준 정보 행은 코드에 두지 않고 DB 에 직접 적재한다.
"""
from .base import Base
from .codes import CommonCode, QuantFactorCatalog
from .data_catalog import (
    DataModel, DataModelField, DataModelHint, DataModelParam, DataModelProvider, DataModelRoute, DataSource,
)
from .menu import MenuManagement
from .user import (
    Alert, AlertHistory, Holding, Portfolio, SavedScreener, Transaction, User, UserApiKey, UserBacktestItem,
    UserBacktestRun, UserNote, UserNotifyChannel, UserQuantPortfolio, UserQuantPortfolioItem, UserQuantStrategy, UserQuantStrategyFactor,
    UserScreenGroup, UserWidget, UserWidgetField, UserWidgetOption, UserWidgetOrigin, UserWidgetParam,
    UserWidgetParamOption, UserWidgetPref, UserWidgetPrefScreen, UserWidgetScreen, UserWidgetTab,
    UserWidgetTabItem, UserWorkspace, Watchlist, WatchlistItem, WidgetType,
)

__all__ = [
    "Base",
    "CommonCode", "QuantFactorCatalog",
    "DataModel", "DataModelField", "DataModelHint", "DataModelParam", "DataModelProvider", "DataModelRoute", "DataSource",
    "MenuManagement",
    "Alert", "AlertHistory", "Holding", "Portfolio", "SavedScreener", "Transaction", "User", "UserApiKey",
    "UserBacktestItem", "UserBacktestRun", "UserNote", "UserNotifyChannel", "UserQuantPortfolio", "UserQuantPortfolioItem", "UserQuantStrategy",
    "UserQuantStrategyFactor", "UserScreenGroup", "UserWidget", "UserWidgetField", "UserWidgetOption", "UserWidgetOrigin",
    "UserWidgetParam", "UserWidgetParamOption", "UserWidgetPref", "UserWidgetPrefScreen", "UserWidgetScreen",
    "UserWidgetTab", "UserWidgetTabItem", "UserWorkspace", "Watchlist", "WatchlistItem", "WidgetType",
]
