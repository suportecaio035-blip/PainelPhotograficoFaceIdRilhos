"""
GhostWire Photo - Orders Admin
==============================
"""
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Order, OrderItem, Cart, CartItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ['photo', 'unit_price', 'download_count', 'max_downloads', 'last_downloaded_at']
    fields = ['photo', 'unit_price', 'download_count', 'max_downloads', 'last_downloaded_at']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'customer', 'event', 'total_amount', 'status', 'created_at', 'paid_at']
    list_filter = ['status', 'event', 'created_at']
    search_fields = ['id', 'customer__name', 'customer__email', 'event__title']
    readonly_fields = ['customer', 'event', 'total_amount', 'ip_address', 'user_agent', 'created_at', 'updated_at', 'paid_at', 'completed_at', 'cancelled_at']
    raw_id_fields = ['customer', 'event']
    inlines = [OrderItemInline]
    date_hierarchy = 'created_at'
    
    fieldsets = (
        (None, {'fields': ('customer', 'event', 'status')}),
        (_('Valores'), {'fields': ('total_amount',)}),
        (_('Pagamento'), {'fields': ('paid_at', 'completed_at', 'cancelled_at')}),
        (_('Metadados'), {'fields': ('ip_address', 'user_agent', 'created_at', 'updated_at')}),
    )


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['order', 'photo', 'unit_price', 'download_count', 'max_downloads', 'last_downloaded_at']
    list_filter = ['order__status', 'order__event']
    search_fields = ['order__id', 'photo__filename']
    raw_id_fields = ['order', 'photo']


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ['user', 'event', 'count', 'total', 'updated_at']
    search_fields = ['user__name', 'user__email', 'event__title']
    raw_id_fields = ['user', 'event']


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ['cart', 'photo', 'added_at']
    raw_id_fields = ['cart', 'photo']
