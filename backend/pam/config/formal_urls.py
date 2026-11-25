"""Formal account routes are absent from the trial URL configuration."""

from django.urls import path

from pam.authentication import managed_views
from .urls import urlpatterns as application

urlpatterns = [
    *application,
    path('auth/activate/', managed_views.activate, name='managed-account-activate'),
    path('api/v1/admin/accounts/', managed_views.accounts, name='managed-accounts'),
    path('api/v1/admin/accounts/<int:identity>/reissue/', managed_views.change_account, {'reissue': True},
         name='managed-account-reissue'),
    path('api/v1/admin/accounts/<int:identity>/disable/', managed_views.change_account, {'reissue': False},
         name='managed-account-disable'),
]
