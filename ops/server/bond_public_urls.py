"""One additional owner-authenticated GET. Original routes retain their handlers."""
from django.urls import path
from pam.config.urls import urlpatterns as base_patterns
from bond_market import market_data

urlpatterns = [path('api/v1/bonds/market-data/', market_data), *base_patterns]
