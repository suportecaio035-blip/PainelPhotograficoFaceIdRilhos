"""
GhostWire Photo - Views de erro personalizadas
"""
from django.shortcuts import render
from django.http import HttpResponseBadRequest, HttpResponseForbidden, HttpResponseNotFound, HttpResponseServerError, HttpResponse
from django.conf import settings


def _add_security_headers(response):
    """Adiciona headers de segurança a respostas de erro."""
    # CSP - usa a mesma configuração do CSPMiddleware
    if not response.has_header('Content-Security-Policy'):
        csp_config = getattr(settings, 'CONTENT_SECURITY_POLICY', {})
        directives = csp_config.get('DIRECTIVES', {})
        if directives:
            csp_parts = []
            for directive, values in directives.items():
                csp_parts.append(f"{directive} {' '.join(values)}")
            response['Content-Security-Policy'] = '; '.join(csp_parts)

    # X-Frame-Options
    if not response.has_header('X-Frame-Options'):
        response['X-Frame-Options'] = 'DENY'

    # X-Content-Type-Options
    if not response.has_header('X-Content-Type-Options'):
        response['X-Content-Type-Options'] = 'nosniff'

    # Referrer-Policy
    if not response.has_header('Referrer-Policy'):
        response['Referrer-Policy'] = 'same-origin'

    # Permissions-Policy
    if not response.has_header('Permissions-Policy'):
        permissions = getattr(settings, 'PERMISSIONS_POLICY', {})
        if permissions:
            policy_parts = []
            for feature, allowlist in permissions.items():
                policy_parts.append(f"{feature}={allowlist}")
            response['Permissions-Policy'] = ', '.join(policy_parts)

    return response


def bad_request(request, exception=None):
    response = render(request, 'errors/400.html', status=400)
    return _add_security_headers(response)


def permission_denied(request, exception=None):
    response = render(request, 'errors/403.html', status=403)
    return _add_security_headers(response)


def page_not_found(request, exception=None):
    response = render(request, 'errors/404.html', status=404)
    return _add_security_headers(response)


def server_error(request):
    response = render(request, 'errors/500.html', status=500)
    return _add_security_headers(response)


def ratelimited(request, exception=None):
    """View para rate limit exceeded - retorna 429."""
    if request.headers.get('HX-Request'):
        response = HttpResponse('Rate limit exceeded', status=429)
        response['HX-Redirect'] = '/'
        return _add_security_headers(response)
    response = render(request, 'errors/429.html', status=429)
    return _add_security_headers(response)
