"""
GhostWire Photo - Events Admin
==============================
"""
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Event, Gallery


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ['title', 'photographer', 'event_date', 'photo_count', 'is_published', 'processing_status', 'created_at']
    list_filter = ['is_published', 'processing_status', 'event_date', 'created_at']
    search_fields = ['title', 'description', 'photographer__name', 'photographer__email']
    readonly_fields = ['created_at', 'updated_at', 'published_at', 'processing_started_at', 'processing_completed_at']
    raw_id_fields = ['photographer', 'cover_image']
    date_hierarchy = 'event_date'
    
    fieldsets = (
        (None, {'fields': ('photographer', 'title', 'description', 'event_date')}),
        (_('Imagem'), {'fields': ('cover_image',)}),
        (_('Publicação'), {'fields': ('is_published', 'published_at')}),
        (_('Processamento Facial'), {
            'fields': ('processing_status', 'processing_started_at', 'processing_completed_at', 'processing_error'),
        }),
        (_('Metadados'), {'fields': ('created_at', 'updated_at')}),
    )
    
    def photo_count(self, obj):
        return obj.photo_count
    photo_count.short_description = _('Fotos')


@admin.register(Gallery)
class GalleryAdmin(admin.ModelAdmin):
    list_display = ['name', 'event', 'order', 'is_public', 'created_at']
    list_filter = ['is_public', 'event']
    search_fields = ['name', 'description', 'event__title']
    raw_id_fields = ['event']
