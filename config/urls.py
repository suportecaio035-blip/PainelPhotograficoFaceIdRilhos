"""
GhostWire Photo - URL Configuration
===================================
Roteamento principal do projeto.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView
from apps.accounts.allauth_views import (
    RateLimitedLoginView,
    RateLimitedSignupView,
    RateLimitedPasswordResetView,
    RateLimitedPasswordResetFromKeyView,
    RateLimitedSocialSignupView,
    AdminPhotographerLoginView,
)
from admin_panel.admin import protected_admin_site

urlpatterns = [
    # Admin (protegido com senha 1263)
    path('admin/', protected_admin_site.urls),

    # Autenticação - Critical paths with rate limiting (no namespace)
    path('accounts/login/', RateLimitedLoginView.as_view(), name='account_login'),
    path('accounts/login/admin/', AdminPhotographerLoginView.as_view(), name='admin_photographer_login'),
    path('accounts/signup/', RateLimitedSignupView.as_view(), name='account_signup'),
    path('accounts/password/reset/', RateLimitedPasswordResetView.as_view(), name='account_reset_password'),
    path('accounts/password/reset/key/<str:uidb36>/<str:key>/', RateLimitedPasswordResetFromKeyView.as_view(), name='account_reset_password_from_key'),
    path('accounts/social/signup/', RateLimitedSocialSignupView.as_view(), name='socialaccount_signup'),

    # Remaining allauth URLs (without our rate limiting)
    path('accounts/', include('allauth.urls')),

    # Apps locais
    path('', include('apps.events.urls', namespace='events')),
    path('photos/', include('apps.photos.urls', namespace='photos')),
    path('recognition/', include('apps.recognition.urls', namespace='recognition')),
    path('orders/', include('apps.orders.urls', namespace='orders')),
    path('payments/', include('apps.payments.urls', namespace='payments')),
    path('privacy/', include('apps.privacy.urls', namespace='privacy')),
    path('earnings/', include('apps.earnings.urls', namespace='earnings')),
    path('', include('apps.accounts.urls', namespace='accounts')),
    path('painel/', include('admin_panel.urls', namespace='admin_panel')),

    # Páginas estáticas
    path('sobre/', TemplateView.as_view(template_name='pages/about.html'), name='about'),
    path('privacidade/', TemplateView.as_view(template_name='pages/privacy.html'), name='privacy_policy'),
    path('termos/', TemplateView.as_view(template_name='pages/terms.html'), name='terms'),
]

# Media files em desenvolvimento
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

    # Debug toolbar (se instalado)
    try:
        import debug_toolbar
        urlpatterns = [
            path('__debug__/', include(debug_toolbar.urls)),
        ] + urlpatterns
    except ImportError:
        pass

# Handler de erros personalizados
handler400 = 'config.views.bad_request'
handler403 = 'config.views.permission_denied'
handler404 = 'config.views.page_not_found'
handler500 = 'config.views.server_error'