"""
GhostWire Photo - Recognition Admin
===================================
"""
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import FaceReference, BiometricConsent, FaceSearch, FaceMatch


@admin.register(FaceReference)
class FaceReferenceAdmin(admin.ModelAdmin):
    list_display = ['provider_face_id', 'photo', 'event', 'processing_status', 'confidence', 'indexed_at']
    list_filter = ['processing_status', 'provider', 'event', 'indexed_at']
    search_fields = ['provider_face_id', 'photo__filename', 'event__title']
    readonly_fields = ['created_at', 'updated_at', 'indexed_at']
    raw_id_fields = ['photo', 'event']


@admin.register(BiometricConsent)
class BiometricConsentAdmin(admin.ModelAdmin):
    list_display = ['user', 'event', 'consent_status', 'notice_version', 'consented_at', 'withdrawn_at']
    list_filter = ['consent_status', 'notice_version', 'event', 'consented_at']
    search_fields = ['user__name', 'user__email', 'event__title']
    readonly_fields = ['created_at', 'updated_at', 'consented_at', 'withdrawn_at', 'selfie_hash']
    raw_id_fields = ['user', 'event']


@admin.register(FaceSearch)
class FaceSearchAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'event', 'status', 'matches_found', 'max_similarity', 'created_at']
    list_filter = ['status', 'event', 'created_at']
    search_fields = ['user__name', 'user__email', 'event__title']
    readonly_fields = ['created_at', 'completed_at', 'selfie_hash']
    raw_id_fields = ['user', 'event', 'consent']


@admin.register(FaceMatch)
class FaceMatchAdmin(admin.ModelAdmin):
    list_display = ['search', 'photo', 'similarity', 'user_feedback', 'created_at']
    list_filter = ['user_feedback', 'search__event', 'created_at']
    search_fields = ['search__user__name', 'photo__filename']
    readonly_fields = ['created_at', 'feedback_at']
    raw_id_fields = ['search', 'face_reference', 'photo']
