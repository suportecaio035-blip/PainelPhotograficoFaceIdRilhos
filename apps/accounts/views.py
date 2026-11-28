"""
GhostWire Photo - Accounts Views
================================
Views para dashboard, perfil, etc.
"""
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import TemplateView, UpdateView
from django.utils.translation import gettext_lazy as _
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from apps.events.models import Event
from apps.orders.models import Order


class PhotographerRequiredMixin(UserPassesTestMixin):
    """Mixin para views que exigem role de fotógrafo ou admin."""

    def test_func(self):
        return self.request.user.is_authenticated and (
            self.request.user.is_photographer or self.request.user.is_admin
        )

    def handle_no_permission(self):
        # Se usuário não está autenticado, delega para LoginRequiredMixin
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        # Se está autenticado mas não tem permissão, mostra erro
        messages.error(self.request, _('Acesso restrito a fotógrafos e administradores.'))
        return redirect('events:event_list')


class PhotographerDashboardView(LoginRequiredMixin, PhotographerRequiredMixin, TemplateView):
    """Dashboard do fotógrafo."""
    template_name = 'accounts/photographer_dashboard.html'

    @method_decorator(ratelimit(key='user', rate='30/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        # Eventos do fotógrafo
        events = Event.objects.filter(photographer=user).select_related('cover_image')

        # Estatísticas
        context.update({
            'events': events,
            'total_events': events.count(),
            'published_events': events.filter(is_published=True).count(),
            'total_photos': sum(e.photo_count for e in events),
            'recent_orders': Order.objects.filter(
                event__photographer=user
            ).select_related('customer', 'event').order_by('-created_at')[:10],
        })
        return context


class ProfileView(LoginRequiredMixin, UpdateView):
    """Perfil do usuário."""
    model = None  # Usamos request.user
    template_name = 'accounts/profile.html'
    fields = ['name', 'email']
    success_url = reverse_lazy('accounts:profile')

    @method_decorator(ratelimit(key='user', rate='10/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True))
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def get_object(self):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, _('Perfil atualizado com sucesso.'))
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['privacy_version'] = self.request.user.privacy_notice_version
        return context


class PrivacyAcceptView(LoginRequiredMixin, TemplateView):
    """Página para aceitar política de privacidade."""
    template_name = 'accounts/privacy_accept.html'

    @method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True))
    def post(self, request, *args, **kwargs):
        version = request.POST.get('version')
        if version:
            request.user.accept_privacy_notice(version)
            messages.success(request, _('Termos de privacidade aceitos.'))
            return redirect('events:event_list')
        return self.get(request, *args, **kwargs)

    @method_decorator(ratelimit(key='user', rate='10/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from django.conf import settings
        context['privacy_version'] = getattr(settings, 'PRIVACY_NOTICE_VERSION', '1.0')
        return context
