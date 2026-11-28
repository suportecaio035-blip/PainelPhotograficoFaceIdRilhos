"""
GhostWire Photo - Privacy Celery Tasks
======================================
Tarefas assíncronas para privacidade e LGPD.
"""
import logging
from celery import shared_task
from django.utils import timezone
from datetime import timedelta

logger = logging.getLogger(__name__)


@shared_task
def delete_user_data(user_id: int):
    """Exclui todos os dados do usuário (LGPD Art. 18, VI)."""
    from django.contrib.auth import get_user_model
    from apps.events.models import Event
    from apps.photos.models import Photo
    from apps.orders.models import Order, Cart
    from apps.payments.models import Payment, DownloadToken
    from apps.recognition.models import BiometricConsent, FaceSearch, FaceMatch, FaceReference
    
    User = get_user_model()
    
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        logger.warning(f'Usuário {user_id} não encontrado para exclusão')
        return
    
    logger.info(f'Iniciando exclusão de dados do usuário {user_id}')
    
    # 1. Excluir consentimentos biométricos e dados associados
    BiometricConsent.objects.filter(user=user).delete()
    FaceSearch.objects.filter(user=user).delete()
    FaceMatch.objects.filter(search__user=user).delete()
    
    # 2. Excluir carrinhos
    Cart.objects.filter(user=user).delete()
    
    # 3. Para pedidos: manter por obrigação legal, mas anonimizar referência
    # Order e Payment mantidos (obrigação fiscal 5 anos)
    # Apenas remover referência direta ao usuário se possível
    # Na prática, mantemos mas marcamos como anonimizado
    
    # 4. Excluir tokens de download
    DownloadToken.objects.filter(order_item__order__customer=user).delete()
    
    # 5. Excluir FaceReferences de fotos do usuário (se fotógrafo)
    # FaceReferences de eventos do fotógrafo
    photographer_events = Event.objects.filter(photographer=user)
    FaceReference.objects.filter(event__in=photographer_events).delete()
    
    # 6. Excluir fotos do fotógrafo (e arquivos)
    from apps.photos.storage import delete_photo_files
    for photo in Photo.objects.filter(event__photographer=user):
        delete_photo_files(photo.original_storage_key, photo.preview_storage_key)
    Photo.objects.filter(event__photographer=user).delete()
    
    # 7. Excluir eventos do fotógrafo
    Event.objects.filter(photographer=user).delete()
    
    # 8. Anonimizar usuário (manter PK para integridade referencial)
    user.name = f'Usuário Excluído {user.pk}'
    user.email = f'deleted_{user.pk}@ghostwire.local'
    user.is_active = False
    user.role = 'customer'
    user.set_unusable_password()
    user.save(update_fields=['name', 'email', 'is_active', 'role', 'password', 'updated_at'])
    
    logger.info(f'Exclusão de dados do usuário {user_id} concluída')


@shared_task
def cleanup_old_selfies():
    """Remove selfies antigas (roda diariamente via beat)."""
    from apps.recognition.models import FaceSearch
    from django.conf import settings
    from django.utils import timezone
    
    retention_days = getattr(settings, 'SELFIE_RETENTION_DAYS', 7)
    cutoff = timezone.now() - timedelta(days=retention_days)
    
    # Marcar selfies antigas como deletadas (o arquivo real já não é salvo permanentemente)
    old_searches = FaceSearch.objects.filter(
        selfie_deleted=False,
        created_at__lt=cutoff,
    )
    
    count = old_searches.update(selfie_deleted=True)
    
    if count:
        logger.info(f'Limpeza: {count} selfies antigas marcadas como deletadas')


@shared_task
def cleanup_expired_biometric_data():
    """Remove dados biométricos expirados (roda semanalmente via beat)."""
    from apps.recognition.models import BiometricConsent, FaceSearch
    from django.conf import settings
    from django.utils import timezone
    
    retention_days = getattr(settings, 'BIOMETRIC_RETENTION_DAYS', 365)
    cutoff = timezone.now() - timedelta(days=retention_days)
    
    # Consentimentos retirados há muito tempo
    expired_consents = BiometricConsent.objects.filter(
        consent_status=BiometricConsent.ConsentStatus.WITHDRAWN,
        withdrawn_at__lt=cutoff,
    )
    
    for consent in expired_consents:
        # Deletar buscas associadas
        FaceSearch.objects.filter(consent=consent).delete()
        # Deletar consentimento
        consent.delete()
    
    logger.info(f'Limpeza biométrica: {expired_consents.count()} consentimentos expirados removidos')


@shared_task
def process_data_request(request_id: int):
    """Processa solicitação de direitos do titular (LGPD)."""
    from apps.privacy.models import DataRequest
    
    try:
        request = DataRequest.objects.get(pk=request_id)
    except DataRequest.DoesNotExist:
        return
    
    request.status = DataRequest.Status.IN_PROGRESS
    request.save(update_fields=['status', 'updated_at'])
    
    user = request.user
    response_parts = []
    
    if request.request_type == DataRequest.RequestType.ACCESS:
        # Confirmar e listar dados
        response_parts.append('Confirmamos que tratamos seus dados pessoais.')
        response_parts.append(f'Categoria: Cadastrais (nome, e-mail, role)')
        if hasattr(user, 'biometric_consents'):
            response_parts.append('Categoria: Biométricos (selfies, vetores faciais) - para busca facial')
        response_parts.append('Finalidades: Execução de contrato, consentimento (biométricos)')
        response_parts.append('Compartilhamento: AWS (Rekognition, S3), Mercado Pago')
    
    elif request.request_type == DataRequest.RequestType.DELETION:
        # Agendar exclusão
        from apps.privacy.tasks import delete_user_data
        delete_user_data.delay(user.pk)
        response_parts.append('Sua solicitação de exclusão foi aceita e será processada.')
    
    elif request.request_type == DataRequest.RequestType.PORTABILITY:
        response_parts.append('Use o botão "Exportar Meus Dados" para baixar seus dados em JSON.')
    
    elif request.request_type == DataRequest.RequestType.REVOKE_CONSENT:
        from apps.recognition.services import ConsentService
        for consent in user.biometric_consents.filter(consent_status='given'):
            ConsentService.withdraw_consent(user, consent.event)
        response_parts.append('Consentimentos biométricos revogados. Dados serão excluídos conforme retenção.')
    
    request.complete(response='\n\n'.join(response_parts))
    logger.info(f'Solicitação {request_id} processada: {request.request_type}')
