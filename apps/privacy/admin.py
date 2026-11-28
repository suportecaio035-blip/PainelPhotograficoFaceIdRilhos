"""
GhostWire Photo - Privacy Admin
===============================
"""
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import DataRequest, AuditLog, DownloadLog


@admin.register(DataRequest)
class DataRequestAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'request_type', 'status', 'created_at', 'completed_at']
    list_filter = ['request_type', 'status', 'created_at']
    search_fields = ['user__name', 'user__email', 'description']
    readonly_fields = ['user', 'request_type', 'description', 'ip_address', 'user_agent', 'created_at', 'updated_at', 'completed_at']
    raw_id_fields = ['user']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        (None, {'fields': ('user', 'request_type', 'status', 'description')}),
        (_('Resposta'), {'fields': ('response', 'completed_at')}),
        (_('Metadados'), {'fields': ('ip_address', 'user_agent', 'created_at', 'updated_at')}),
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'action', 'ip_address', 'created_at']
    list_filter = ['action', 'created_at']
    search_fields = ['user__name', 'user__email', 'description', 'ip_address']
    readonly_fields = ['user', 'action', 'description', 'ip_address', 'user_agent', 'metadata', 'created_at']
    raw_id_fields = ['user']
    date_hierarchy = 'created_at'
    
    def has_add_permission(self, request):
        return False
    
    def has_change_permission(self, request, obj=None):
        return False


@admin.register(DownloadLog)
class DownloadLogAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'order_item', 'ip_address', 'downloaded_at']
    list_filter = ['downloaded_at']
    search_fields = ['user__name', 'user__email', 'order_item__photo__filename', 'token']
    readonly_fields = ['user', 'order_item', 'token', 'ip_address', 'user_agent', 'downloaded_at']
    raw_id_fields = ['user', 'order_item']
    date_hierarchy = 'downloaded_at'
    
    def has_add_permission(self, request):
        return False
    
    def has_change_permission(self, request, obj=None):
        return False
