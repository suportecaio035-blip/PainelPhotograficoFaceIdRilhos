"""
GhostWire Photo - Celery Configuration
======================================
Para tarefas assíncronas (processamento de imagens, reconhecimento facial, etc.)
"""
import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('ghostwire')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

# Configuração de beat schedule (tarefas periódicas)
app.conf.beat_schedule = {
    # Limpeza de selfies antigas (roda diariamente às 3h)
    'cleanup-old-selfies': {
        'task': 'apps.privacy.tasks.cleanup_old_selfies',
        'schedule': crontab(hour=3, minute=0),
    },
    # Limpeza de dados biométricos expirados (roda semanalmente)
    'cleanup-expired-biometric-data': {
        'task': 'apps.privacy.tasks.cleanup_expired_biometric_data',
        'schedule': crontab(hour=4, minute=0, day_of_week=0),
    },
    # Verificação de pagamentos pendentes (roda a cada 15 min)
    'check-pending-payments': {
        'task': 'apps.payments.tasks.check_pending_payments',
        'schedule': crontab(minute='*/15'),
    },
}

@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
