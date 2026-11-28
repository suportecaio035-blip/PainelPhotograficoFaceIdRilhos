# Arquitetura do GhostWire Photo

## Visão Geral

O GhostWire Photo segue uma arquitetura modular baseada em **Django Apps**, cada um responsável por um domínio específico do negócio. A separação clara de responsabilidades facilita manutenção, testes e evolução futura.

## Princípios Arquiteturais

### 1. Separação de Responsabilidades por App

```
apps/
├── accounts/      # Identidade e acesso
├── events/        # Domínio de eventos fotográficos
├── photos/        # Arquivos, storage, processamento de imagem
├── recognition/   # Reconhecimento facial (provider adapter)
├── orders/        # Comercial: carrinho, pedidos
├── payments/      # Integração pagamentos, downloads seguros
└── privacy/       # LGPD, consentimento, auditoria
```

### 2. Camada de Serviços (Services)

**Views são finas** - apenas HTTP request/response. Regras de negócio ficam em `services.py`:

```python
# Exemplo: apps/photos/services.py
class PhotoUploadService:
    def process_uploaded_files(self, files):
        # Validação, storage, prévia, queue facial
        pass
```

**Benefícios:**
- Reutilizável em views, tasks, management commands
- Testável isoladamente (unit tests sem HTTP)
- Separação clara: HTTP vs Business Logic

### 3. Adapter Pattern para Integrações Externas

```python
# apps/recognition/providers/base.py
class BaseFaceProvider(ABC):
    @abstractmethod
    def index_faces(self, collection_id, image_bytes, external_image_id):
        pass
    
    @abstractmethod
    def search_faces_by_image(self, collection_id, image_bytes, ...):
        pass

# apps/recognition/providers/aws_rekognition.py
class AWSRekognitionProvider(BaseFaceProvider):
    # Implementação específica
    pass

# Factory
def get_face_provider() -> BaseFaceProvider:
    return AWSRekognitionProvider()  # Futuro: Azure, Google, etc.
```

**Vantagens:**
- Troca de provedor sem tocar em business logic
- Testável com mock/fake provider
- Isola complexidade da API externa

### 4. Configuração Externa (12-Factor App)

Toda configuração via variáveis de ambiente (`.env`):

```python
# config/settings.py
import environ
env = environ.Env(...)
SECRET_KEY = env('SECRET_KEY')
DATABASES = {'default': env.db('DATABASE_URL')}
AWS_STORAGE_BUCKET_NAME = env('AWS_STORAGE_BUCKET_NAME')
```

**Nunca** commitar `.env` real. Usar `.env.example` como template.

### 5. Tasks Assíncronas (Celery)

Operações lentas/externas vão para background:

```python
# apps/photos/tasks.py
@shared_task
def generate_photo_preview(photo_id):
    # Gera prévia com marca-d'água
    pass

# apps/recognition/tasks.py
@shared_task
def process_photo_faces(photo_id):
    # Indexa faces no Rekognition
    pass
```

**Beat Schedule** (config/celery.py):
- Limpeza de selfies antigas (diário 3h)
- Limpeza dados biométricos expirados (semanal)
- Verificação pagamentos pendentes (15 min)

## Fluxos Principais

### Upload de Fotos (Fotógrafo)
```
POST /photos/evento/<pk>/upload/
    → PhotoUploadView
    → PhotoUploadService.process_uploaded_files()
        → validate_image_file() [MIME, magic bytes, tamanho]
        → save_original_file() [S3 privado]
        → generate_preview_with_watermark() [Pillow]
        → save_preview_file() [S3 público/CDN]
        → Photo.objects.create(processing_status=QUEUED)
    → Celery: generate_photo_preview.delay(photo_id)
    → Celery: process_photo_faces.delay(photo_id)
```

### Reconhecimento Facial
```
Celery: process_photo_faces(photo_id)
    → FaceIndexingService(photo.event)
    → provider.index_faces(collection_id, image_bytes, photo_id)
    → FaceReference.objects.create(provider_face_id, ...)

POST /recognition/evento/<pk>/buscar/ (Participante)
    → FaceSearchView
    → ConsentService.get_or_create_consent()
    → FaceSearchService.search(selfie_bytes, consent)
        → provider.search_faces_by_image(collection_id, selfie_bytes)
        → FaceMatch.objects.create(similarity, photo, ...)
    → Retorna JSON com matches (preview_url, similarity, price)
```

### Pagamento e Download
```
POST /orders/evento/<pk>/checkout/
    → CheckoutView
    → Order.objects.create(status=PENDING_PAYMENT)
    → Celery: create_payment_preference.delay(order_id)
        → MercadoPagoService.create_preference()
        → Payment.objects.create(preference_id=...)

GET /payments/checkout/<order_pk>/
    → CheckoutView → Redirect Mercado Pago

POST /payments/webhook/ (Mercado Pago)
    → WebhookView
    → PaymentService.process_webhook()
        → Valida assinatura HMAC-SHA256
        → Idempotência via PaymentWebhook log
        → Atualiza Payment + Order status

GET /payments/download/<item_pk>/
    → DownloadPhotoView
    → DownloadService.generate_download_token()
        → Verifica: order.paid, item.download_count < max
        → DownloadToken(token, expires=1h)
    → Redirect /payments/download/token/<token>/
        → DownloadService.validate_and_consume_token()
        → photo.get_signed_download_url() [S3 signed URL 1h]
        → Redirect para URL assinada
```

## Padrões de Código

### Models
- `BigAutoField` para PKs
- `TextChoices` para enums (status, roles)
- `ForeignKey` com `PROTECT`/`CASCADE` apropriado
- `Indexes` em campos de consulta frequente
- `unique_together` onde necessário
- `__str__` legível
- Properties para lógica derivada (`can_download`, `preview_url`)

### Views
- Class-Based Views (ListView, DetailView, CreateView, etc.)
- Mixins para permissões (`PhotographerOwnershipMixin`)
- `LoginRequiredMixin` + `UserPassesTestMixin`
- HTMX para interatividade parcial (preço, delete, add to cart)

### Services
- Uma classe por domínio/aggregate
- Métodos atômicos com `@transaction.atomic`
- Exceções customizadas para erros de negócio
- Logging estruturado

### Templates
- `base.html` com design system (CSS variables)
- Bootstrap 5 + Bootstrap Icons
- HTMX para UX dinâmica sem SPA
- Componentes reutilizáveis (cards, grids, forms)

### JavaScript
- Namespace global `GW` (utils, toast, loading, api, upload)
- Event listeners delegados (HTMX, data-confirm)
- Fetch API para endpoints JSON
- Progress callbacks para upload

## Escalabilidade Futura

### Horizontal Scaling
- **Web**: Múltiplos containers Gunicorn behind Nginx
- **Workers**: Celery workers dedicados por fila (photos, recognition, payments)
- **Beat**: Single beat scheduler (redis lock)

### Storage
- **CDN** para prévias (CloudFront, Cloudflare)
- **Multipart upload** para arquivos grandes (>100MB)
- **Lifecycle policies** no S3 para arquivar originais antigos

### Database
- **Read replicas** para queries de listagem
- **Partitioning** por data em tables grandes (AuditLog, FaceMatch)
- **Connection pooling** (PgBouncer)

### Facial Recognition
- **Cache** de resultados frequentes (Redis)
- **Batch processing** otimizado (IndexFaces em lote)
- **Fallback provider** para alta disponibilidade

---

*Documentação viva - atualizar conforme evolução do código*
