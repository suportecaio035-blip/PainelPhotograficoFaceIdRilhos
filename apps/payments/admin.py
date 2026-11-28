"""
GhostWire Photo - Payments Admin
================================
"""
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Payment, PaymentWebhook, DownloadToken


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['id', 'order', 'provider', 'provider_transaction_id', 'amount', 'status', 'method', 'created_at']
    list_filter = ['provider', 'status', 'method', 'created_at']
    search_fields = ['id', 'order__id', 'provider_transaction_id', 'preference_id', 'payer_email']
    readonly_fields = ['order', 'provider', 'provider_transaction_id', 'amount', 'currency', 'preference_id', 
                       'payment_method_id', 'payer_email', 'webhook_received_at', 'webhook_payload', 
                       'webhook_signature_valid', 'created_at', 'updated_at', 'paid_at']
    raw_id_fields = ['order']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        (None, {'fields': ('order', 'provider', 'provider_transaction_id', 'status', 'method')}),
        (_('Valores'), {'fields': ('amount', 'currency')}),
        (_('Mercado Pago'), {'fields': ('preference_id', 'payment_method_id', 'payer_email')}),
        (_('Webhook'), {'fields': ('webhook_received_at', 'webhook_payload', 'webhook_signature_valid')}),
        (_('Datas'), {'fields': ('paid_at', 'created_at', 'updated_at')}),
    )


@admin.register(PaymentWebhook)
class PaymentWebhookAdmin(admin.ModelAdmin):
    list_display = ['id', 'provider', 'event_type', 'resource_id', 'status', 'signature_valid', 'created_at']
    list_filter = ['provider', 'status', 'signature_valid', 'created_at']
    search_fields = ['resource_id', 'event_type']
    readonly_fields = ['provider', 'event_type', 'resource_id', 'payload', 'headers', 
                       'signature_valid', 'status', 'error_message', 'processed_at', 'created_at']


@admin.register(DownloadToken)
class DownloadTokenAdmin(admin.ModelAdmin):
    list_display = ['id', 'order_item', 'token', 'expires_at', 'used_at', 'created_at']
    list_filter = ['created_at', 'expires_at']
    search_fields = ['token', 'order_item__order__id', 'order_item__photo__filename']
    readonly_fields = ['order_item', 'token', 'expires_at', 'used_at', 'ip_address', 'created_at']
    raw_id_fields = ['order_item']
