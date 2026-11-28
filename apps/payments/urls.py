"""
GhostWire Photo - Payments URLs
===============================
"""
from django.urls import path

from .views import (
    CheckoutView,
    WebhookView,
    PaymentSuccessView,
    PaymentFailureView,
    PaymentPendingView,
    DownloadPhotoView,
    DownloadExecuteView,
)

app_name = 'payments'

urlpatterns = [
    path('checkout/<int:order_pk>/', CheckoutView.as_view(), name='checkout'),
    path('webhook/', WebhookView.as_view(), name='webhook'),
    path('sucesso/', PaymentSuccessView.as_view(), name='success'),
    path('falha/', PaymentFailureView.as_view(), name='failure'),
    path('pendente/', PaymentPendingView.as_view(), name='pending'),
    path('download/<int:item_pk>/', DownloadPhotoView.as_view(), name='download_photo'),
    path('download/token/<str:token>/', DownloadExecuteView.as_view(), name='download_execute'),
]
