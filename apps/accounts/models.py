"""
GhostWire Photo - Accounts Models
=================================
User model with roles and profile.
"""
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class UserManager(BaseUserManager):
    """Manager para User sem username."""
    
    def create_user(self, email, name, password=None, **extra_fields):
        if not email:
            raise ValueError('O e-mail é obrigatório')
        if not password:
            raise ValueError('A senha é obrigatória')
        email = self.normalize_email(email)
        user = self.model(email=email, name=name, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, email, name, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', 'admin')
        if not password:
            raise ValueError('A senha é obrigatória para superusuário')
        return self.create_user(email, name, password, **extra_fields)


class User(AbstractUser):
    """
    Modelo de usuário personalizado.
    Usa email como username (USERNAME_FIELD).
    """
    class Role(models.TextChoices):
        CUSTOMER = 'customer', _('Cliente/Participante')
        PHOTOGRAPHER = 'photographer', _('Fotógrafo')
        ADMIN = 'admin', _('Administrador')
    
    username = None  # Removido - usamos email
    email = models.EmailField(_('e-mail'), unique=True)
    name = models.CharField(_('nome completo'), max_length=150)
    role = models.CharField(
        _('perfil'),
        max_length=20,
        choices=Role.choices,
        default=Role.CUSTOMER,
    )
    is_active = models.BooleanField(_('ativo'), default=True)
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizado em'), auto_now=True)
    
    # Campos para LGPD
    last_privacy_acceptance = models.DateTimeField(
        _('última aceitação de privacidade'), null=True, blank=True
    )
    privacy_notice_version = models.CharField(
        _('versão do aviso de privacidade'), max_length=20, blank=True
    )
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']
    
    objects = UserManager()
    
    class Meta:
        verbose_name = _('usuário')
        verbose_name_plural = _('usuários')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['role']),
            models.Index(fields=['is_active']),
        ]
    
    def __str__(self):
        return f'{self.name} ({self.email})'
    
    def get_short_name(self):
        return self.name.split()[0] if self.name else self.email.split('@')[0]
    
    @property
    def is_customer(self):
        return self.role == self.Role.CUSTOMER
    
    @property
    def is_photographer(self):
        return self.role == self.Role.PHOTOGRAPHER
    
    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser
    
    def can_manage_event(self, event):
        """Verifica se pode gerenciar o evento (fotógrafo dono ou admin)."""
        return self.is_admin or (self.is_photographer and event.photographer_id == self.id)
    
    def accept_privacy_notice(self, version: str):
        """Registra aceite da política de privacidade."""
        self.last_privacy_acceptance = timezone.now()
        self.privacy_notice_version = version
        self.save(update_fields=['last_privacy_acceptance', 'privacy_notice_version', 'updated_at'])
