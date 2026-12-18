"""
GhostWire Photo - Privacy Views
===============================
Views para solicitações de direitos (LGPD), exclusão de dados, etc.
"""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import FormView, ListView
from django.utils.translation import gettext_lazy as _

from .models import DataRequest, AuditLog
from .forms import DataRequestForm


class DataRequestView(LoginRequiredMixin, FormView):
    """Solicitar exercício de direitos (LGPD Art. 18)."""
    template_name = 'privacy/data_request.html'
    form_class = DataRequestForm
    success_url = reverse_lazy('privacy:data_request')
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs
    
    def form_valid(self, form):
        data_request = form.save(commit=False)
        data_request.user = self.request.user
        data_request.ip_address = self.request.META.get('REMOTE_ADDR')
        data_request.user_agent = self.request.META.get('HTTP_USER_AGENT', '')
        data_request.save()
        
        # Log de auditoria
        AuditLog.objects.create(
            user=self.request.user,
            action=AuditLog.Action.DATA_REQUEST,
            description=f'Solicitação de {data_request.get_request_type_display()}',
            ip_address=data_request.ip_address,
            user_agent=data_request.user_agent,
        )
        
        messages.success(self.request, _(
            'Sua solicitação foi registrada. Nossa equipe processará em até 15 dias '
            'conforme a LGPD. Você receberá resposta por e-mail.'
        ))
        return super().form_valid(form)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['user_requests'] = DataRequest.objects.filter(
            user=self.request.user
        ).order_by('-created_at')[:10]
        return context


class DataRequestListView(LoginRequiredMixin, ListView):
    """Lista de solicitações do usuário."""
    model = DataRequest
    template_name = 'privacy/data_request_list.html'
    context_object_name = 'requests'
    paginate_by = 20
    
    def get_queryset(self):
        return DataRequest.objects.filter(user=self.request.user).order_by('-created_at')


class DeleteAccountView(LoginRequiredMixin, View):
    """Exclusão de conta e dados (LGPD Art. 18, VI)."""
    template_name = 'privacy/delete_account.html'
    
    def get(self, request):
        return render(request, self.template_name)
    
    def post(self, request):
        confirm = request.POST.get('confirm')
        if confirm != 'DELETE':
            messages.error(request, _('Digite "DELETE" para confirmar.'))
            return render(request, self.template_name)
        
        # Log antes de deletar
        AuditLog.objects.create(
            user=request.user,
            action=AuditLog.Action.DATA_DELETED,
            description='Exclusão de conta solicitada pelo usuário',
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
        )
        
        # Agendar exclusão assíncrona
        from apps.privacy.tasks import delete_user_data
        delete_user_data.delay(request.user.pk)
        
        # Logout imediato
        from django.contrib.auth import logout
        logout(request)
        
        messages.success(request, _(
            'Sua solicitação de exclusão foi registrada. Seus dados serão removidos '
            'conforme a LGPD (exceto dados com obrigação legal de retenção). '
            'Você será deslogado automaticamente.'
        ))
        return redirect('events:event_list')


class ExportDataView(LoginRequiredMixin, View):
    """Exportação de dados do usuário (Portabilidade - LGPD Art. 18, V)."""

    def get(self, request):
        import json
        from django.core.serializers import serialize
        from apps.events.models import Event
        from apps.photos.models import Photo
        from apps.orders.models import Order, OrderItem
        from apps.payments.models import Payment, DownloadLog
        from apps.recognition.models import BiometricConsent, FaceSearch, FaceMatch

        user = request.user

        # Biometric consents - exclude selfie_hash and IP/UA
        biometric_consents = list(BiometricConsent.objects.filter(user=user).values(
            'id', 'event_id', 'purpose', 'notice_version', 'consent_status',
            'consented_at', 'withdrawn_at', 'selfie_stored', 'selfie_deleted_at',
            'created_at', 'updated_at'
        ))

        # Face searches - exclude selfie_hash (biometric data)
        face_searches = list(FaceSearch.objects.filter(user=user).values(
            'id', 'event_id', 'consent_id', 'status', 'matches_found',
            'max_similarity', 'similarity_threshold', 'max_faces',
            'error_message', 'completed_at', 'created_at'
        ))

        # Face matches - exclude similarity scores (biometric inference)
        face_matches = list(FaceMatch.objects.filter(search__user=user).values(
            'id', 'search_id', 'face_reference_id', 'photo_id',
            'confidence', 'user_feedback', 'feedback_at', 'created_at'
        ))

        data = {
            'user': {
                'id': user.pk,
                'name': user.name,
                'email': user.email,
                'role': user.role,
                'created_at': user.created_at.isoformat(),
                'last_privacy_acceptance': user.last_privacy_acceptance.isoformat() if user.last_privacy_acceptance else None,
            },
            'events': list(Event.objects.filter(photographer=user).values()),
            'photos': list(Photo.objects.filter(event__photographer=user).values()),
            'orders': list(Order.objects.filter(customer=user).values()),
            'order_items': list(OrderItem.objects.filter(order__customer=user).values()),
            'payments': list(Payment.objects.filter(order__customer=user).values()),
            'downloads': list(DownloadLog.objects.filter(user=user).values()),
            'biometric_consents': biometric_consents,
            'face_searches': face_searches,
            'face_matches': face_matches,
        }
        
        response = HttpResponse(
            json.dumps(data, indent=2, ensure_ascii=False, default=str),
            content_type='application/json; charset=utf-8'
        )
        response['Content-Disposition'] = f'attachment; filename="ghostwire-data-{user.pk}.json"'
        
        # Log
        AuditLog.objects.create(
            user=user,
            action=AuditLog.Action.DATA_REQUEST,
            description='Exportação de dados (portabilidade)',
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
        )
        
        return response
