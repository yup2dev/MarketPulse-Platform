"""EIA provider — 미 에너지정보청: 계열 시계열 · 주간 석유 현황 · 단기 에너지 전망 (무료 키)."""
from MarketPulsePlatform.core.abstract import Provider
from MarketPulsePlatform.providers.models.eia.petroleum_status_report import EiaPetroleumStatusReportFetcher
from MarketPulsePlatform.providers.models.eia.series import EiaSeriesFetcher
from MarketPulsePlatform.providers.models.eia.short_term_energy_outlook import EiaShortTermEnergyOutlookFetcher

eia_provider = Provider(
    name="eia",
    description="미 에너지정보청 EIA — 에너지 계열 · 주간 석유 현황 · 단기 전망",
    website="https://www.eia.gov/opendata",
    credentials=["api_key"],
    fetcher_dict={
        "EiaSeries": EiaSeriesFetcher,
        "PetroleumStatusReport": EiaPetroleumStatusReportFetcher,
        "ShortTermEnergyOutlook": EiaShortTermEnergyOutlookFetcher,
    },
    cache_ttl=6 * 60 * 60,
)
