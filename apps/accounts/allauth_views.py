"""
GhostWire Photo - Allauth Views with Rate Limiting
==================================================
Custom views para adicionar rate limiting nas views do allauth.
"""
from django.contrib.auth.views import LoginView as DjangoLoginView
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.generic import FormView
from django_ratelimit.decorators import ratelimit
from allauth.account.views import (
    LoginView as AllauthLoginView,
    SignupView as AllauthSignupView,
    PasswordResetView as AllauthPasswordResetView,
    PasswordResetFromKeyView as AllauthPasswordResetFromKeyView,
)
from allauth.socialaccount.views import SignupView as SocialSignupView

User = get_user_model()


class RateLimitedLoginView(AllauthLoginView):
    """Login com rate limiting (Google OAuth para clientes)."""

    @method_decorator(ratelimit(key='ip', rate='5/m', method='POST', block=True))
    @method_decorator(ratelimit(key='ip', rate='20/m', method='GET', block=True))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class RateLimitedSignupView(AllauthSignupView):
    """Cadastro com rate limiting."""

    @method_decorator(ratelimit(key='ip', rate='3/m', method='POST', block=True))
    @method_decorator(ratelimit(key='ip', rate='10/m', method='GET', block=True))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class RateLimitedPasswordResetView(AllauthPasswordResetView):
    """Recuperação de senha com rate limiting."""

    @method_decorator(ratelimit(key='ip', rate='3/m', method='POST', block=True))
    @method_decorator(ratelimit(key='ip', rate='10/m', method='GET', block=True))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class RateLimitedPasswordResetFromKeyView(AllauthPasswordResetFromKeyView):
    """Confirmação de reset de senha com rate limiting."""

    @method_decorator(ratelimit(key='ip', rate='5/m', method='POST', block=True))
    @method_decorator(ratelimit(key='ip', rate='10/m', method='GET', block=True))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class RateLimitedSocialSignupView(SocialSignupView):
    """Cadastro social com rate limiting."""

    @method_decorator(ratelimit(key='ip', rate='10/m', method='GET', block=True))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class AdminPhotographerLoginView(DjangoLoginView):
    """
    Login com e-mail/senha para administradores e fotógrafos.
    Apenas usuários com role admin, photographer ou superuser podem acessar.
    """
    template_name = 'account/admin_login.html'
    redirect_authenticated_user = True

    @method_decorator(ratelimit(key='ip', rate='5/m', method='POST', block=True))
    @method_decorator(ratelimit(key='ip', rate='20/m', method='GET', block=True))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def form_valid(self, form):
        """Verifica se o usuário tem permissão de admin/fotógrafo após login."""
        user = form.get_user()
        if not (user.is_photographer or user.is_admin or user.is_superuser):
            messages.error(self.request, 'Acesso restrito a administradores e fotógrafos.')
            return redirect('account_login')
        return super().form_valid(form)

    def get_success_url(self):
        """Redireciona para o painel apropriado baseado no role."""
        user = self.request.user
        next_url = self.request.GET.get('next')
        if next_url:
            return next_url
        if user.is_superuser or user.is_admin:
            return reverse_lazy('admin_panel:dashboard')
        elif user.is_photographer:
            return reverse_lazy('accounts:photographer_dashboard')
        return reverse_lazy('events:event_list')