"""
GhostWire Photo - Allauth Adapters
==================================
Customizações do fluxo de autenticação.
"""
from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialLogin
from django.conf import settings
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django_ratelimit.decorators import ratelimit


class AccountAdapter(DefaultAccountAdapter):
    @method_decorator(ratelimit(key='ip', rate='5/m', method='POST', block=True))
    def get_login_redirect_url(self, request):
        """Redireciona após login baseado no role."""
        user = request.user
        if user.is_photographer:
            return reverse('accounts:photographer_dashboard')
        elif user.is_admin:
            return reverse('admin:index')
        return reverse('events:event_list')

    def get_signup_redirect_url(self, request):
        """Redireciona após cadastro."""
        return self.get_login_redirect_url(request)

    @method_decorator(ratelimit(key='ip', rate='3/m', method='POST', block=True))
    def save_user(self, request, user, form, commit=True):
        """Salva usuário com role padrão customer."""
        user = super().save_user(request, user, form, commit=False)
        user.role = 'customer'  # Default
        if commit:
            user.save()
        return user

    def is_open_for_signup(self, request):
        """Permite cadastro público."""
        return getattr(settings, 'ACCOUNT_ALLOW_SIGNUP', True)

    def send_mail(self, template_prefix, email, context):
        """Sobrescreve para adicionar contexto customizado."""
        context.update({
            'site_name': getattr(settings, 'SITE_NAME', 'GhostWire Photo'),
            'site_url': getattr(settings, 'SITE_URL', 'http://localhost:8000'),
        })
        return super().send_mail(template_prefix, email, context)


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    """Adapter para contas sociais (Google OAuth)."""

    @method_decorator(ratelimit(key='ip', rate='10/m', method='GET', block=True))
    def is_open_for_signup(self, request, sociallogin: SocialLogin):
        """Permite cadastro via Google OAuth."""
        return True

    @method_decorator(ratelimit(key='ip', rate='10/m', method='GET', block=True))
    def pre_social_login(self, request, sociallogin: SocialLogin):
        """Chamado antes do login social - conecta conta existente se email já existe."""
        if sociallogin.is_existing:
            return

        # Tenta encontrar usuário pelo email do Google
        email = sociallogin.user.email
        if email:
            from apps.accounts.models import User
            try:
                existing_user = User.objects.get(email__iexact=email)
                # Conecta a conta social ao usuário existente
                sociallogin.connect(request, existing_user)
            except User.DoesNotExist:
                pass  # Usuário novo, fluxo normal de signup

    def save_user(self, request, sociallogin: SocialLogin, form=None):
        """Salva usuário do Google com role customer."""
        user = super().save_user(request, sociallogin, form)
        user.role = 'customer'
        user.save()
        return user

    def get_signup_redirect_url(self, request):
        return reverse('events:event_list')

    def get_login_redirect_url(self, request):
        user = request.user
        if user.is_photographer:
            return reverse('accounts:photographer_dashboard')
        elif user.is_admin:
            return reverse('admin:index')
        return reverse('events:event_list')
