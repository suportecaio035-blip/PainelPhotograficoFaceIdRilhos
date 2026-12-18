"""
GhostWire Photo - Payments Views
================================
Views para checkout, webhook, sucesso/falha, download.
"""
import json
import logging
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _

from apps.orders.models import Order, OrderItem
from apps.payments.models import Payment, DownloadToken
from apps.payments.services import PaymentService, DownloadService

logger = logging.getLogger(__name__)


class CheckoutView(LoginRequiredMixin, View):
    """Redireciona para o Mercado Pago."""
    
    def get(self, request, order_pk):
        order = get_object_or_404(Order, pk=order_pk, customer=request.user)
        
        if order.status != Order.Status.PENDING_PAYMENT:
            messages.error(request, _('Este pedido não está aguardando pagamento.'))
            return redirect('orders:order_detail', pk=order.pk)
        
        # Criar/obter pagamento
        service = PaymentService()
        payment = order.payments.filter(status=Payment.Status.PENDING).first()
        
        if not payment:
            payment = service.create_payment_for_order(order)
        
        if not payment or not payment.preference_id:
            messages.error(request, _('Erro ao iniciar pagamento. Tente novamente.'))
            return redirect('orders:order_detail', pk=order.pk)
        
        # Redirecionar para Mercado Pago
        mp_service = service.mp
        init_point = mp_service.sdk.preference().get(payment.preference_id)['response'].get('init_point')
        
        if settings.MERCADO_PAGO_SANDBOX:
            init_point = mp_service.sdk.preference().get(payment.preference_id)['response'].get('sandbox_init_point', init_point)
        
        return redirect(init_point)


@method_decorator(csrf_exempt, name='dispatch')
class WebhookView(View):
    """Webhook do Mercado Pago."""
    
    def post(self, request):
        # Obter payload bruto para validação de assinatura
        payload = json.loads(request.body.decode('utf-8'))
        signature = request.headers.get('x-signature', '')
        ip = request.META.get('REMOTE_ADDR', '')
        
        service = PaymentService()
        service.process_webhook(payload, signature, ip)
        
        return HttpResponse('OK', status=200)


class PaymentSuccessView(LoginRequiredMixin, View):
    """Página de sucesso após pagamento."""
    
    def get(self, request):
        order_id = request.GET.get('order')
        payment_id = request.GET.get('payment_id')
        status = request.GET.get('status')
        
        if order_id:
            order = get_object_or_404(Order, pk=order_id, customer=request.user)
        else:
            # Tentar encontrar pedido recente
            order = Order.objects.filter(customer=request.user, status=Order.Status.PAID).first()
        
        return render(request, 'payments/success.html', {
            'order': order,
            'payment_id': payment_id,
            'status': status,
        })


class PaymentFailureView(LoginRequiredMixin, View):
    """Página de falha no pagamento."""
    
    def get(self, request):
        order_id = request.GET.get('order')
        
        if order_id:
            order = get_object_or_404(Order, pk=order_id, customer=request.user)
        else:
            order = Order.objects.filter(customer=request.user, status=Order.Status.PENDING_PAYMENT).first()
        
        return render(request, 'payments/failure.html', {
            'order': order,
        })


class PaymentPendingView(LoginRequiredMixin, View):
    """Página de pagamento pendente."""
    
    def get(self, request):
        order_id = request.GET.get('order')
        
        if order_id:
            order = get_object_or_404(Order, pk=order_id, customer=request.user)
        else:
            order = Order.objects.filter(customer=request.user, status=Order.Status.PENDING_PAYMENT).first()
        
        return render(request, 'payments/pending.html', {
            'order': order,
        })


class DownloadPhotoView(LoginRequiredMixin, View):
    """Gera token e redireciona para download do arquivo original."""
    
    def get(self, request, item_pk):
        order_item = get_object_or_404(
            OrderItem.objects.select_related('order', 'photo'),
            pk=item_pk,
            order__customer=request.user
        )
        
        # Verificar se pode baixar
        if not order_item.order.can_download:
            messages.error(request, _('Pedido não está pago ou foi cancelado.'))
            return redirect('orders:order_detail', pk=order_item.order.pk)
        
        if not order_item.can_download():
            messages.error(request, _('Limite de downloads atingido para esta foto.'))
            return redirect('orders:order_detail', pk=order_item.order.pk)
        
        # Gerar token
        download_token = DownloadService.generate_download_token(order_item, request)
        
        if not download_token:
            messages.error(request, _('Erro ao gerar link de download.'))
            return redirect('orders:order_detail', pk=order_item.order.pk)
        
        # Redirecionar para URL de download com token
        download_url = reverse('payments:download_execute', kwargs={'token': download_token.token})
        return redirect(download_url)


class DownloadExecuteView(View):
    """Executa download usando token single-use (token + autenticação opcional para segurança extra)."""

    def get(self, request, token):
        order_item = DownloadService.validate_and_consume_token(token, request)

        if not order_item:
            return render(request, 'payments/download_error.html', {
                'error': 'Link de download inválido, expirado ou já utilizado.',
            }, status=403)

        # Security: Se usuário logado, verificar que é dono do pedido
        if request.user.is_authenticated and order_item.order.customer_id != request.user.pk:
            return render(request, 'payments/download_error.html', {
                'error': 'Você não tem permissão para acessar este download.',
            }, status=403)

        # Security: Se usuário não logado, verificar token na sessão (guest order)
        if not request.user.is_authenticated:
            guest_token = request.session.get('guest_order_token')
            if not guest_token or order_item.order.guest_token != guest_token:
                return render(request, 'payments/download_error.html', {
                    'error': 'Sessão inválida. Acesse o download através do seu pedido.',
                }, status=403)

        # Obter URL assinada do arquivo original
        photo = order_item.photo
        if not photo.original_file:
            return render(request, 'payments/download_error.html', {
                'error': 'Arquivo original não encontrado.',
            }, status=404)

        # URL assinada do S3 (válida por 1 hora)
        signed_url = photo.get_signed_download_url(expiry=3600)

        if not signed_url:
            return render(request, 'payments/download_error.html', {
                'error': 'Erro ao gerar link de download.',
            }, status=500)

        # Registrar log de download
        from apps.privacy.models import DownloadLog
        DownloadLog.objects.create(
            user=request.user if request.user.is_authenticated else None,
            order_item=order_item,
            token=token,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
        )

        # Redirecionar para URL assinada
        return redirect(signed_url)
