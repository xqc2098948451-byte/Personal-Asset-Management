"""WU024 asset and WU025 risk/goal GET resources under the existing v1 prefix."""
from django.urls import path
from . import overview, holdings, equity, bonds, gold, cash, risk, goals, history

app_name = 'asset_read'
urlpatterns = [
    path('history/', history.history_list, name='history-list'),
    path('history/snapshots/<uuid:id>/', history.snapshot_detail, name='history-snapshot'),
    path('history/reports/<uuid:id>/', history.report_detail, name='history-report'),
    path('overview/', overview.overview, name='overview'),
    path('holdings/', holdings.holdings, name='holdings'),
    path('equity/', equity.equity, name='equity'),
    path('equity/fund-pool/', equity.fund_pool, name='fund-pool'),
    path('bonds/', bonds.bonds, name='bonds'),
    path('bonds/quotes/', bonds.quotes, name='bond-quotes'),
    path('bonds/cashflows/', bonds.cashflows, name='bond-cashflows'),
    path('gold/', gold.gold, name='gold'),
    path('cash/', cash.cash, name='cash'),
    path('risk/', risk.risk, name='risk'),
    path('goals/', goals.goals, name='goals'),
]
