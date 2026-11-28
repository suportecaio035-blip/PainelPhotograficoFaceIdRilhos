"""
GhostWire Photo - Recognition Views
===================================
Views para busca facial, consentimento, resultados.
"""
import json
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views import View
from django.utils.translation import gettext_lazy as _
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from apps.events.models import Event
from apps.recognition.models import BiometricConsent, FaceSearch, FaceMatch
from apps.recognition.services import ConsentService, FaceSearchService


class FaceSearchView(LoginRequiredMixin, View):
    """Busca facial via selfie (AJAX/HTMX)."""

    @method_decorator(ratelimit(key='user', rate='10/m', method='POST', block=True))
    def post(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk, is_published=True)

        # Verificar consentimento
        consent = ConsentService.get_or_create_consent(request.user, event)

        # Se não tem consentimento válido, verificar se foi enviado no POST
        consent_given = request.POST.get('consent') == 'on'
        if consent_given and not consent.is_valid():
            # Registrar consentimento
            ip = request.META.get('REMOTE_ADDR')
            ua = request.META.get('HTTP_USER_AGENT', '')
            consent = ConsentService.give_consent(request.user, event, ip, ua)

        if not consent.is_valid():
            return JsonResponse({
                'success': False,
                'error': 'Consentimento biométrico necessário para busca facial.',
                'requires_consent': True,
            }, status=403)

        # Validar arquivo
        selfie = request.FILES.get('selfie')
        if not selfie:
            return JsonResponse({'success': False, 'error': 'Selfie não enviada'}, status=400)

        # Validar tipo/tamanho
        from apps.photos.storage import validate_image_file
        is_valid, error, mime_type = validate_image_file(selfie)
        if not is_valid:
            return JsonResponse({'success': False, 'error': error}, status=400)

        # Ler bytes
        selfie_bytes = selfie.read()

        # Realizar busca
        service = FaceSearchService(event)
        search = service.search(
            user=request.user,
            selfie_bytes=selfie_bytes,
            consent=consent,
        )

        # Preparar resposta
        matches_data = []
        for match in search.matches.select_related('photo', 'face_reference').all():
            matches_data.append({
                'match_id': match.pk,
                'photo_id': match.photo.pk,
                'preview_url': match.photo.preview_url,
                'similarity': float(match.similarity),
                'price': str(match.photo.price),
                'filename': match.photo.filename,
            })

        return JsonResponse({
            'success': True,
            'search_id': search.pk,
            'matches_found': search.matches_found,
            'max_similarity': float(search.max_similarity) if search.max_similarity else None,
            'matches': matches_data,
            'status': search.status,
        })


class FaceMatchFeedbackView(LoginRequiredMixin, View):
    """Feedback do usuário sobre correspondência (correto/incorreto)."""

    @method_decorator(ratelimit(key='user', rate='20/m', method='POST', block=True))
    def post(self, request, match_pk):
        match = get_object_or_404(FaceMatch, pk=match_pk, search__user=request.user)

        feedback = request.POST.get('feedback')
        if feedback == 'correct':
            match.mark_correct()
            message = 'Obrigado pelo feedback!'
        elif feedback == 'incorrect':
            match.mark_incorrect()
            message = 'Feedback registrado. Isso ajuda a melhorar o sistema.'
        else:
            return JsonResponse({'success': False, 'error': 'Feedback inválido'}, status=400)

        return JsonResponse({'success': True, 'message': message})


class ConsentView(LoginRequiredMixin, View):
    """Gerenciar consentimento biométrico."""

    @method_decorator(ratelimit(key='user', rate='10/m', method='GET', block=True))
    def get(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk)
        consent = ConsentService.get_or_create_consent(request.user, event)

        return render(request, 'recognition/consent.html', {
            'event': event,
            'consent': consent,
            'privacy_version': consent.notice_version,
        })

    @method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True))
    def post(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk)
        action = request.POST.get('action')

        if action == 'give':
            ip = request.META.get('REMOTE_ADDR')
            ua = request.META.get('HTTP_USER_AGENT', '')
            consent = ConsentService.give_consent(request.user, event, ip, ua)
            messages.success(request, _('Consentimento registrado com sucesso.'))
        elif action == 'withdraw':
            success = ConsentService.withdraw_consent(request.user, event)
            if success:
                messages.success(request, _('Consentimento retirado. Seus dados biométricos serão excluídos.'))
            else:
                messages.error(request, _('Nenhum consentimento encontrado.'))
        else:
            messages.error(request, _('Ação inválida.'))

        return redirect('recognition:consent', event_pk=event.pk)


class SearchHistoryView(LoginRequiredMixin, View):
    """Histórico de buscas do usuário."""

    @method_decorator(ratelimit(key='user', rate='20/m', method='GET', block=True))
    def get(self, request):
        searches = FaceSearch.objects.filter(user=request.user).select_related('event').order_by('-created_at')[:50]

        return render(request, 'recognition/search_history.html', {
            'searches': searches,
        })
