"""
Admin Panel - Custom Admin Site with Password Protection
=========================================================
Protege o Django Admin com senha adicional (1263).
"""
from django.contrib import admin
from django.contrib.admin.sites import AdminSite
from django.shortcuts import render, redirect
from django.urls import path
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages


class ProtectedAdminSite(AdminSite):
    """
    Admin site que exige senha adicional (1263) antes de acessar.
    O login customizado autentica o superuser E verifica a senha extra.
    """
    site_header = 'GhostWire Photo - Admin'
    site_title = 'GhostWire Admin'
    index_title = 'Painel de Administração'

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            # Login customizado que faz autenticação Django + senha extra
            path('login/', self.protected_login, name='login'),
            path('logout/', self.admin_view(self.protected_logout), name='logout'),
        ]
        return custom_urls + urls

    def protected_login(self, request):
        """Login: autentica superuser Django + verifica senha extra (1263)."""
        if request.method == 'POST':
            email = request.POST.get('email', '')
            password = request.POST.get('password', '')
            admin_password = request.POST.get('admin_password', '')

            # Verifica senha extra primeiro
            if admin_password != '1263':
                messages.error(request, 'Senha de administrador incorreta.')
            else:
                # Autentica superuser Django
                user = authenticate(request, username=email, password=password)
                if user is not None and user.is_superuser and user.is_active:
                    login(request, user)
                    request.session['admin_access_granted'] = True
                    return redirect('admin:index')
                else:
                    messages.error(request, 'Credenciais de superusuário inválidas.')

        return render(request, 'admin/protected_login.html', {
            'site_header': self.site_header,
            'site_title': self.site_title,
        })

    def protected_logout(self, request):
        """Logout do admin."""
        request.session.pop('admin_access_granted', None)
        logout(request)
        return redirect('admin:login')

    def has_permission(self, request):
        """Verifica se o usuário tem permissão (superuser + senha extra)."""
        has_base_permission = super().has_permission(request)
        has_admin_password = request.session.get('admin_access_granted', False)
        return has_base_permission and has_admin_password

    def index(self, request, extra_context=None):
        """Override index para verificar senha."""
        if not self.has_permission(request):
            return redirect('admin:login')
        return super().index(request, extra_context)


# Instância do admin protegido
protected_admin_site = ProtectedAdminSite(name='protected_admin')

# Registrar modelos existentes se necessário
# from django.contrib.auth.models import User, Group
# protected_admin_site.register(User)
# protected_admin_site.register(Group)