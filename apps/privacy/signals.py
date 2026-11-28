"""
GhostWire Photo - Privacy Signals
=================================
Logs de auditoria automáticos.
"""
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver
from django.contrib.auth.signals import user_logged_in, user_logged_out

from apps.accounts.models import User
from apps.privacy.models import AuditLog


def get_client_info(request):
    """Extrai IP e User-Agent do request."""
    if not request:
        return {}, ''
    ip = request.META.get('REMOTE_ADDR')
    ua = request.META.get('HTTP_USER_AGENT', '')
    return {'ip': ip, 'ua': ua}, ip


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    info, ip = get_client_info(request)
    AuditLog.objects.create(
        user=user,
        action=AuditLog.Action.LOGIN,
        description='Login realizado',
        ip_address=ip,
        user_agent=info.get('ua', ''),
    )


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    if user:
        info, ip = get_client_info(request)
        AuditLog.objects.create(
            user=user,
            action=AuditLog.Action.LOGOUT,
            description='Logout realizado',
            ip_address=ip,
            user_agent=info.get('ua', ''),
        )


@receiver(post_save, sender=User)
def log_profile_update(sender, instance, created, **kwargs):
    if not created:
        # Verificar se foi mudança de senha ou perfil
        # Em implementação real, verificar quais campos mudaram
        pass
