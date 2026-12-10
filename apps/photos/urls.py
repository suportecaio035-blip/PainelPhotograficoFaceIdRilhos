"""
GhostWire Photo - Photos URLs
=============================
"""
from django.urls import path

from .views import (
    PhotoUploadView,
    PhotoListView,
    PhotoDetailView,
    PhotoDeleteView,
    PhotoBatchStatusView,
    PhotoReprocessView,
    PhotoPriceUpdateView,
    PhotoBulkDeleteView,
    PhotoBulkPriceUpdateView,
    PhotoBulkGalleryUpdateView,
)

app_name = 'photos'

urlpatterns = [
    path('evento/<int:event_pk>/upload/', PhotoUploadView.as_view(), name='photo_upload'),
    path('evento/<int:event_pk>/fotos/', PhotoListView.as_view(), name='photo_list'),
    path('foto/<int:pk>/', PhotoDetailView.as_view(), name='photo_detail'),
    path('foto/<int:pk>/excluir/', PhotoDeleteView.as_view(), name='photo_delete'),
    path('foto/<int:pk>/reprocessar/', PhotoReprocessView.as_view(), name='photo_reprocess'),
    path('foto/<int:pk>/preco/', PhotoPriceUpdateView.as_view(), name='photo_price_update'),
    path('evento/<int:event_pk>/lote/<int:batch_pk>/status/', PhotoBatchStatusView.as_view(), name='batch_status'),
    # Bulk Actions
    path('evento/<int:event_pk>/fotos/excluir-lote/', PhotoBulkDeleteView.as_view(), name='photo_bulk_delete'),
    path('evento/<int:event_pk>/fotos/preco-lote/', PhotoBulkPriceUpdateView.as_view(), name='photo_bulk_price_update'),
    path('evento/<int:event_pk>/fotos/galeria-lote/', PhotoBulkGalleryUpdateView.as_view(), name='photo_bulk_gallery_update'),
]
