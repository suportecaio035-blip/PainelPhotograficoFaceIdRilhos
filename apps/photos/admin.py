"""
GhostWire Photo - Photos Admin
==============================
"""
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Photo, PhotoBatch


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ['filename', 'event', 'gallery', 'mime_type', 'file_size_mb', 'processing_status', 'price', 'is_available', 'created_at']
    list_filter = ['processing_status', 'is_available', 'mime_type', 'event', 'gallery', 'created_at']
    search_fields = ['filename', 'event__title', 'original_storage_key']
    readonly_fields = ['original_storage_key', 'preview_storage_key', 'file_size', 'width', 'height', 'mime_type', 'created_at', 'updated_at']
    raw_id_fields = ['event', 'gallery']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        (None, {'fields': ('event', 'gallery', 'filename', 'original_file', 'preview_file')}),
        (_('Metadados'), {'fields': ('mime_type', 'file_size', 'width', 'height')}),
        (_('Storage'), {'fields': ('original_storage_key', 'preview_storage_key')}),
        (_('Processamento'), {'fields': ('processing_status', 'processing_error', 'processing_started_at', 'processing_completed_at')}),
        (_('Comercial'), {'fields': ('price', 'is_available')}),
        (_('Metadados'), {'fields': ('created_at', 'updated_at')}),
    )
    
    def file_size_mb(self, obj):
        return f'{obj.file_size / (1024*1024):.1f} MB'
    file_size_mb.short_description = _('Tamanho')


@admin.register(PhotoBatch)
class PhotoBatchAdmin(admin.ModelAdmin):
    list_display = ['id', 'event', 'uploaded_by', 'total_files', 'processed_files', 'failed_files', 'status', 'created_at']
    list_filter = ['status', 'event', 'created_at']
    search_fields = ['event__title', 'uploaded_by__name']
    readonly_fields = ['created_at', 'completed_at']
    raw_id_fields = ['event', 'uploaded_by']
