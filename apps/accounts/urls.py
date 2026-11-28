"""
GhostWire Photo - Accounts URLs
===============================
"""
from django.urls import path

from .views import (
    PhotographerDashboardView,
    ProfileView,
    PrivacyAcceptView,
)

app_name = 'accounts'

urlpatterns = [
    # App views (dashboard, profile, privacy)
    path('dashboard/', PhotographerDashboardView.as_view(), name='photographer_dashboard'),
    path('perfil/', ProfileView.as_view(), name='profile'),
    path('privacidade/aceitar/', PrivacyAcceptView.as_view(), name='privacy_accept'),
]