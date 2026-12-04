"""QuantLib 도우미 — 옵션 가격 · 그릭스 계산 한 번 (QuantLib 은 계산할 때 import).

QuantLib-Python 문서: https://quantlib-python-docs.readthedocs.io/
"""
import threading
from datetime import date
from typing import Any, Optional

from MarketPulsePlatform.core.common import InvalidParamsError

#: MC 난수 시드 — 같은 입력이면 같은 값 (캐시 · 테스트)
MC_SEED = 42
#: QuantLib 평가일은 프로세스 전역 값이다 — 워커 스레드 두 개가 동시에 계산하면 서로의 평가일을 덮어쓴다
EVAL_LOCK = threading.Lock()


def day_count(ql: Any, name: str) -> Any:
    """이름 → QuantLib DayCounter."""
    return {
        "act365": ql.Actual365Fixed,
        "act360": ql.Actual360,
        "30_360": lambda: ql.Thirty360(ql.Thirty360.BondBasis),
    }[name]()


def price_option(query: Any) -> dict[str, Any]:
    """QuantLib 계산 한 번 (EVAL_LOCK 안에서)."""
    import QuantLib as ql  # 계산할 때만

    def ql_date(d: date) -> Any:
        return ql.Date(d.day, d.month, d.year)

    eval_date = query.evaluation_date or date.today()
    ql_eval, ql_expiry = ql_date(eval_date), ql_date(query.expiry)
    if ql_expiry <= ql_eval:
        raise InvalidParamsError(f"만기({query.expiry})는 평가일({eval_date}) 뒤여야 합니다.")
    if query.engine in ("analytic", "mc") and query.exercise_style != "european":
        raise InvalidParamsError(f"{query.engine} 엔진은 유럽형만 계산합니다.")
    ql.Settings.instance().evaluationDate = ql_eval   # QuantLib 전역 설정 — 워커 스레드 사이에 공유된다

    counter = day_count(ql, query.day_count)
    exercise = ql.EuropeanExercise(ql_expiry) if query.exercise_style == "european" else ql.AmericanExercise(ql_eval, ql_expiry)
    payoff = ql.PlainVanillaPayoff(ql.Option.Call if query.option_type == "call" else ql.Option.Put, query.strike)
    option = ql.VanillaOption(payoff, exercise)

    process = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(ql.SimpleQuote(query.spot)),
        ql.YieldTermStructureHandle(ql.FlatForward(ql_eval, query.dividend_yield, counter)),
        ql.YieldTermStructureHandle(ql.FlatForward(ql_eval, query.risk_free_rate, counter)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(ql_eval, ql.NullCalendar(), query.volatility, counter)),
    )
    if query.engine == "analytic":
        option.setPricingEngine(ql.AnalyticEuropeanEngine(process))
    elif query.engine == "binomial":
        option.setPricingEngine(ql.BinomialVanillaEngine(process, "crr", query.binomial_steps))
    else:
        option.setPricingEngine(ql.MCEuropeanEngine(process, "pseudorandom", timeSteps=1, requiredSamples=query.mc_samples, seed=MC_SEED))

    npv = float(option.NPV())
    greeks: dict[str, Optional[float]] = dict.fromkeys(("delta", "gamma", "theta", "vega", "rho"))
    if query.engine != "mc":   # MC 는 그릭스를 주지 않는다
        try:
            greeks.update(delta=float(option.delta()), gamma=float(option.gamma()), theta=float(option.theta()))
        except RuntimeError:
            pass
        if query.engine == "analytic":   # vega · rho 는 해석해만
            try:
                greeks.update(vega=float(option.vega()) / 100.0, rho=float(option.rho()) / 100.0)
            except RuntimeError:
                pass

    intrinsic = max(query.spot - query.strike, 0.0) if query.option_type == "call" else max(query.strike - query.spot, 0.0)
    return {
        **query.model_dump(include={"option_type", "exercise_style", "engine", "spot", "strike", "expiry",
                                    "risk_free_rate", "dividend_yield", "volatility"}),
        "days_to_expiry": int(ql_expiry - ql_eval),
        "time_to_expiry": float(counter.yearFraction(ql_eval, ql_expiry)),
        "npv": npv,
        "intrinsic_value": intrinsic,
        "time_value": npv - intrinsic,
        **greeks,
    }
