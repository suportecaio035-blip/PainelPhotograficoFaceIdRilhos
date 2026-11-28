"""
GhostWire Photo - Custom Middleware
===================================
Middleware personalizados para headers de segurança adicionais.
"""
from django.conf import settings


class PermissionsPolicyMiddleware:
    """
    Middleware para adicionar header Permissions-Policy (Feature Policy).
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.policy = getattr(settings, 'PERMISSIONS_POLICY', {})

    def __call__(self, request):
        response = self.get_response(request)

        if self.policy:
            policy_parts = []
            for feature, allowlist in self.policy.items():
                policy_parts.append(f"{feature}={allowlist}")
            response['Permissions-Policy'] = ', '.join(policy_parts)

        return response


class SecurityHeadersMiddleware:
    """
    Middleware para headers de segurança adicionais.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Referrer Policy
        if not response.has_header('Referrer-Policy'):
            response['Referrer-Policy'] = 'same-origin'

        # Cross-Origin-Opener-Policy
        if not response.has_header('Cross-Origin-Opener-Policy'):
            response['Cross-Origin-Opener-Policy'] = 'same-origin'

        # Cross-Origin-Resource-Policy
        if not response.has_header('Cross-Origin-Resource-Policy'):
            response['Cross-Origin-Resource-Policy'] = 'same-origin'

        return response