"""
GhostWire Photo - Orders URLs
=============================
"""
from django.urls import path

from .views import (
    AddToCartView,
    RemoveFromCartView,
    CartView,
    CheckoutView,
    OrderListView,
    OrderDetailView,
)

app_name = 'orders'

urlpatterns = [
    path('carrinho/adicionar/<int:photo_pk>/', AddToCartView.as_view(), name='add_to_cart'),
    path('carrinho/remover/<int:photo_pk>/', RemoveFromCartView.as_view(), name='remove_from_cart'),
    path('evento/<int:event_pk>/carrinho/', CartView.as_view(), name='cart'),
    path('evento/<int:event_pk>/checkout/', CheckoutView.as_view(), name='checkout'),
    path('meus-pedidos/', OrderListView.as_view(), name='order_list'),
    path('pedido/<int:pk>/', OrderDetailView.as_view(), name='order_detail'),
]
