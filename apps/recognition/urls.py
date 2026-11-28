"""
GhostWire Photo - Recognition URLs
==================================
"""
from django.urls import path

from .views import (
    FaceSearchView,
    FaceMatchFeedbackView,
    ConsentView,
    SearchHistoryView,
)

app_name = 'recognition'

urlpatterns = [
    path('evento/<int:event_pk>/buscar/', FaceSearchView.as_view(), name='face_search'),
    path('match/<int:match_pk>/feedback/', FaceMatchFeedbackView.as_view(), name='match_feedback'),
    path('evento/<int:event_pk>/consentimento/', ConsentView.as_view(), name='consent'),
    path('historico/', SearchHistoryView.as_view(), name='search_history'),
]
