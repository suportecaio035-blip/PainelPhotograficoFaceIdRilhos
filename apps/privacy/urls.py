"""
GhostWire Photo - Privacy URLs
==============================
"""
from django.urls import path

from .views import (
    DataRequestView,
    DataRequestListView,
    DeleteAccountView,
    ExportDataView,
)

app_name = 'privacy'

urlpatterns = [
    path('meus-direitos/', DataRequestView.as_view(), name='data_request'),
    path('solicitacoes/', DataRequestListView.as_view(), name='data_request_list'),
    path('excluir-conta/', DeleteAccountView.as_view(), name='delete_account'),
    path('exportar-dados/', ExportDataView.as_view(), name='export_data'),
]
