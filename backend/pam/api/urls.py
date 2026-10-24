"""WU024 adds exactly nine GET resources, using the existing v1 prefix."""
from django.urls import path
from . import overview, holdings, equity, bonds, gold, cash

app_name = 'asset_read'
urlpatterns = [
    path('overview/', overview.overview, name='overview'),
    path('holdings/', holdings.holdings, name='holdings'),
    path('equity/', equity.equity, name='equity'),
    path('equity/fund-pool/', equity.fund_pool, name='fund-pool'),
    path('bonds/', bonds.bonds, name='bonds'),
    path('bonds/quotes/', bonds.quotes, name='bond-quotes'),
    path('bonds/cashflows/', bonds.cashflows, name='bond-cashflows'),
    path('gold/', gold.gold, name='gold'),
    path('cash/', cash.cash, name='cash'),
]
