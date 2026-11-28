# Modelo de Dados - GhostWire Photo

## Diagrama Entidade-Relacionamento

```
┌─────────────┐       ┌─────────────┐       ┌─────────────┐
│    User     │       │   Event     │       │   Photo     │
├─────────────┤       ├─────────────┤       ├─────────────┤
│ id (PK)     │◄──────│ id (PK)     │◄──────│ id (PK)     │
│ name        │       │ photographer│       │ event_id    │
│ email (UK)  │       │ title       │       │ gallery_id  │
│ password    │       │ event_date  │       │ original_*  │
│ role        │       │ is_published│       │ preview_*   │
│ is_active   │       │ proc_status │       │ filename    │
│ created_at  │       │ created_at  │       │ mime_type   │
└─────────────┘       └─────────────┘       │ file_size   │
       ▲                   ▲                │ proc_status │
       │                   │                │ price       │
       │                   │                │ created_at  │
       │                   │                └──────┬──────┘
       │                   │                       │
       │            ┌──────┴──────┐                │
       │            │             │                │
┌──────┴──────┐ ┌────▼────┐ ┌─────▼─────┐  ┌───────▼────────┐
│Biometric    │ │ Gallery │ │FaceRef    │  │   Order        │
│Consent      │ ├─────────┤ │           │  ├────────────────┤
├─────────────┤ │ name    │ │ id (PK)   │  │ id (PK)        │
│ id (PK)     │ │ order   │ │ photo_id  │  │ customer_id    │
│ user_id     │ │ is_pub  │ │ event_id  │  │ event_id       │
│ event_id    │ └─────────┘ │ provider_ │  │ total_amount   │
│ purpose     │             │ face_id   │  │ status         │
│ status      │             │ bbox      │  │ created_at     │
│ consented_at│             │ confidence│  └───────┬────────┘
└─────────────┘             │ proc_status         │
       ▲                    │ indexed_at          │
       │                    └─────────────────────┘
       │                              │
       │                    ┌─────────▼─────────┐
       │                    │    OrderItem      │
       └────────────────────┤ id (PK)           │
                            │ order_id          │
                            │ photo_id          │
                            │ unit_price        │
                            │ download_count    │
                            └───────────────────┘
```

## Tabelas Principais

### 1. accounts_user (Usuários)
```sql
-- Herda de AbstractUser, email como USERNAME_FIELD
id              BIGSERIAL PRIMARY KEY
name            VARCHAR(150) NOT NULL
email           VARCHAR(254) UNIQUE NOT NULL  -- login
password        VARCHAR(128) NOT NULL         -- hash Argon2
role            VARCHAR(20) NOT NULL          -- customer, photographer, admin
is_active       BOOLEAN DEFAULT TRUE
is_staff        BOOLEAN DEFAULT FALSE
is_superuser    BOOLEAN DEFAULT FALSE
last_privacy_acceptance  TIMESTAMPTZ NULL
privacy_notice_version   VARCHAR(20) DEFAULT ''
created_at      TIMESTAMPTZ DEFAULT NOW()
updated_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_user_email (email)
  - idx_user_role (role)
  - idx_user_active (is_active)
```

### 2. events_event (Eventos)
```sql
id              BIGSERIAL PRIMARY KEY
photographer_id BIGINT REFERENCES accounts_user(id) ON DELETE PROTECT
title           VARCHAR(200) NOT NULL
description     TEXT DEFAULT ''
event_date      DATE NOT NULL
cover_image_id  BIGINT REFERENCES photos_photo(id) ON DELETE SET NULL
is_published    BOOLEAN DEFAULT FALSE
published_at    TIMESTAMPTZ NULL
processing_status VARCHAR(20) DEFAULT 'pending'
processing_started_at  TIMESTAMPTZ NULL
processing_completed_at TIMESTAMPTZ NULL
processing_error  TEXT DEFAULT ''
created_at      TIMESTAMPTZ DEFAULT NOW()
updated_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_event_photographer_published (photographer_id, is_published)
  - idx_event_date (event_date)
  - idx_event_published_status (is_published, processing_status)
```

### 3. events_gallery (Galerias)
```sql
id              BIGSERIAL PRIMARY KEY
event_id        BIGINT REFERENCES events_event(id) ON DELETE CASCADE
name            VARCHAR(100) NOT NULL
description     TEXT DEFAULT ''
order           INTEGER DEFAULT 0
is_public       BOOLEAN DEFAULT TRUE
created_at      TIMESTAMPTZ DEFAULT NOW()

Constraints:
  - UNIQUE (event_id, name)
```

### 4. photos_photo (Fotografias)
```sql
id              BIGSERIAL PRIMARY KEY
event_id        BIGINT REFERENCES events_event(id) ON DELETE CASCADE
gallery_id      BIGINT REFERENCES events_gallery(id) ON DELETE SET NULL
original_file   VARCHAR(500) NOT NULL          -- storage key (privado)
original_storage_key VARCHAR(500) NOT NULL
preview_file    VARCHAR(500) NULL              -- storage key (público/CDN)
preview_storage_key VARCHAR(500) DEFAULT ''
filename        VARCHAR(255) NOT NULL
mime_type       VARCHAR(50) NOT NULL           -- image/jpeg, png, webp, heic
file_size       BIGINT NOT NULL                -- bytes
width           INTEGER NULL
height          INTEGER NULL
processing_status VARCHAR(30) DEFAULT 'uploaded'
processing_error TEXT DEFAULT ''
processing_started_at  TIMESTAMPTZ NULL
processing_completed_at TIMESTAMPTZ NULL
price           DECIMAL(10,2) DEFAULT 0
is_available    BOOLEAN DEFAULT TRUE
created_at      TIMESTAMPTZ DEFAULT NOW()
updated_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_photo_event_status (event_id, processing_status)
  - idx_photo_event_available (event_id, is_available)
  - idx_photo_status (processing_status)
```

### 5. photos_photobatch (Lotes de Upload)
```sql
id              BIGSERIAL PRIMARY KEY
event_id        BIGINT REFERENCES events_event(id) ON DELETE CASCADE
uploaded_by_id  BIGINT REFERENCES accounts_user(id) ON DELETE PROTECT
total_files     INTEGER DEFAULT 0
processed_files INTEGER DEFAULT 0
failed_files    INTEGER DEFAULT 0
status          VARCHAR(20) DEFAULT 'pending'
created_at      TIMESTAMPTZ DEFAULT NOW()
completed_at    TIMESTAMPTZ NULL
```

### 6. recognition_facereference (Referências Faciais)
```sql
id              BIGSERIAL PRIMARY KEY
photo_id        BIGINT REFERENCES photos_photo(id) ON DELETE CASCADE
event_id        BIGINT REFERENCES events_event(id) ON DELETE CASCADE
provider_face_id VARCHAR(100) UNIQUE NOT NULL    -- Rekognition FaceId
provider        VARCHAR(50) DEFAULT 'aws_rekognition'
bounding_box    JSONB DEFAULT '{}'               -- {left, top, width, height}
confidence      DECIMAL(5,2) NULL
processing_status VARCHAR(20) DEFAULT 'pending'
processing_error TEXT DEFAULT ''
indexed_at      TIMESTAMPTZ NULL
created_at      TIMESTAMPTZ DEFAULT NOW()
updated_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_faceref_event_status (event_id, processing_status)
  - idx_faceref_provider_id (provider_face_id)
  - idx_faceref_photo (photo_id)
```

### 7. recognition_biometricconsent (Consentimentos)
```sql
id              BIGSERIAL PRIMARY KEY
user_id         BIGINT REFERENCES accounts_user(id) ON DELETE CASCADE
event_id        BIGINT REFERENCES events_event(id) ON DELETE CASCADE
purpose         TEXT DEFAULT 'Busca de fotografias...'
notice_version  VARCHAR(20) NOT NULL
consent_status  VARCHAR(20) DEFAULT 'pending'    -- pending, given, withdrawn, expired
consented_at    TIMESTAMPTZ NULL
withdrawn_at    TIMESTAMPTZ NULL
selfie_hash     VARCHAR(64) DEFAULT ''           -- SHA256
selfie_stored   BOOLEAN DEFAULT FALSE
selfie_deleted_at TIMESTAMPTZ NULL
ip_address      INET NULL
user_agent      TEXT DEFAULT ''
created_at      TIMESTAMPTZ DEFAULT NOW()
updated_at      TIMESTAMPTZ DEFAULT NOW()

Constraints:
  - UNIQUE (user_id, event_id)

Índices:
  - idx_consent_user_event (user_id, event_id)
  - idx_consent_status (consent_status)
```

### 8. recognition_facesearch (Buscas Faciais)
```sql
id              BIGSERIAL PRIMARY KEY
user_id         BIGINT REFERENCES accounts_user(id) ON DELETE CASCADE
event_id        BIGINT REFERENCES events_event(id) ON DELETE CASCADE
consent_id      BIGINT REFERENCES recognition_biometricconsent(id) ON DELETE PROTECT
selfie_hash     VARCHAR(64) NOT NULL
selfie_deleted  BOOLEAN DEFAULT FALSE
status          VARCHAR(20) DEFAULT 'pending'    -- pending, completed, failed, no_matches
matches_found   INTEGER DEFAULT 0
max_similarity  DECIMAL(5,2) NULL
similarity_threshold INTEGER DEFAULT 90
max_faces       INTEGER DEFAULT 50
error_message   TEXT DEFAULT ''
completed_at    TIMESTAMPTZ NULL
created_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_facesearch_user_event (user_id, event_id)
  - idx_facesearch_status (status)
```

### 9. recognition_facematch (Correspondências)
```sql
id              BIGSERIAL PRIMARY KEY
search_id       BIGINT REFERENCES recognition_facesearch(id) ON DELETE CASCADE
face_reference_id BIGINT REFERENCES recognition_facereference(id) ON DELETE CASCADE
photo_id        BIGINT REFERENCES photos_photo(id) ON DELETE CASCADE
similarity      DECIMAL(5,2) NOT NULL
confidence      DECIMAL(5,2) NULL
user_feedback   VARCHAR(20) DEFAULT 'pending'   -- pending, correct, incorrect
feedback_at     TIMESTAMPTZ NULL
created_at      TIMESTAMPTZ DEFAULT NOW()

Constraints:
  - UNIQUE (search_id, face_reference_id)

Índices:
  - (search_id, similarity DESC) para ordenação
```

### 10. orders_order (Pedidos)
```sql
id              BIGSERIAL PRIMARY KEY
customer_id     BIGINT REFERENCES accounts_user(id) ON DELETE PROTECT
event_id        BIGINT REFERENCES events_event(id) ON DELETE PROTECT
total_amount    DECIMAL(10,2) DEFAULT 0
status          VARCHAR(20) DEFAULT 'draft'     -- draft, pending_payment, paid, completed, cancelled, refunded
ip_address      INET NULL
user_agent      TEXT DEFAULT ''
paid_at         TIMESTAMPTZ NULL
completed_at    TIMESTAMPTZ NULL
cancelled_at    TIMESTAMPTZ NULL
created_at      TIMESTAMPTZ DEFAULT NOW()
updated_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_order_customer_status (customer_id, status)
  - idx_order_event_status (event_id, status)
  - idx_order_status_created (status, created_at)
```

### 11. orders_orderitem (Itens do Pedido)
```sql
id              BIGSERIAL PRIMARY KEY
order_id        BIGINT REFERENCES orders_order(id) ON DELETE CASCADE
photo_id        BIGINT REFERENCES photos_photo(id) ON DELETE PROTECT
unit_price      DECIMAL(10,2) NOT NULL
download_count  INTEGER DEFAULT 0
max_downloads   INTEGER DEFAULT 5
last_downloaded_at TIMESTAMPTZ NULL
created_at      TIMESTAMPTZ DEFAULT NOW()

Constraints:
  - UNIQUE (order_id, photo_id)
```

### 12. orders_cart / orders_cartitem (Carrinho)
```sql
-- Cart: OneToOne com User + FK Event
-- CartItem: FK Cart + FK Photo + UNIQUE (cart, photo)
```

### 13. payments_payment (Pagamentos)
```sql
id                      BIGSERIAL PRIMARY KEY
order_id                BIGINT REFERENCES orders_order(id) ON DELETE PROTECT
provider                VARCHAR(20) DEFAULT 'mercado_pago'
provider_transaction_id VARCHAR(100) UNIQUE NOT NULL
amount                  DECIMAL(10,2) NOT NULL
currency                CHAR(3) DEFAULT 'BRL'
status                  VARCHAR(20) DEFAULT 'pending'  -- pending, processing, approved, rejected, cancelled, refunded, charged_back
method                  VARCHAR(20) DEFAULT ''         -- pix, credit_card, etc.
preference_id           VARCHAR(100) DEFAULT ''
payment_method_id       VARCHAR(50) DEFAULT ''
payer_email             VARCHAR(254) DEFAULT ''
webhook_received_at     TIMESTAMPTZ NULL
webhook_payload         JSONB DEFAULT '{}'
webhook_signature_valid BOOLEAN DEFAULT FALSE
paid_at                 TIMESTAMPTZ NULL
created_at              TIMESTAMPTZ DEFAULT NOW()
updated_at              TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_payment_order_status (order_id, status)
  - idx_payment_provider_txn (provider_transaction_id)
  - idx_payment_preference (preference_id)
```

### 14. payments_paymentwebhook (Log de Webhooks)
```sql
id              BIGSERIAL PRIMARY KEY
provider        VARCHAR(20) NOT NULL
event_type      VARCHAR(100) NOT NULL
resource_id     VARCHAR(100) NOT NULL
payload         JSONB NOT NULL
headers         JSONB DEFAULT '{}'
signature_valid BOOLEAN DEFAULT FALSE
status          VARCHAR(20) DEFAULT 'received'  -- received, processed, failed, duplicate
error_message   TEXT DEFAULT ''
processed_at    TIMESTAMPTZ NULL
created_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_webhook_provider_resource (provider, resource_id)
  - idx_webhook_status (status)
```

### 15. payments_downloadtoken (Tokens de Download)
```sql
id              BIGSERIAL PRIMARY KEY
order_item_id   BIGINT REFERENCES orders_orderitem(id) ON DELETE CASCADE
token           VARCHAR(64) UNIQUE NOT NULL       -- URL-safe base64
expires_at      TIMESTAMPTZ NOT NULL              -- NOW() + 1 hora
used_at         TIMESTAMPTZ NULL
ip_address      INET NULL
created_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_downloadtoken_token (token)
  - idx_downloadtoken_orderitem (order_item_id)
```

### 16. privacy_datarequest (Solicitações LGPD)
```sql
id              BIGSERIAL PRIMARY KEY
user_id         BIGINT REFERENCES accounts_user(id) ON DELETE CASCADE
request_type    VARCHAR(20) NOT NULL              -- access, correction, deletion, portability, etc.
status          VARCHAR(20) DEFAULT 'pending'     -- pending, in_progress, completed, rejected
description     TEXT DEFAULT ''
response        TEXT DEFAULT ''
ip_address      INET NULL
user_agent      TEXT DEFAULT ''
completed_at    TIMESTAMPTZ NULL
created_at      TIMESTAMPTZ DEFAULT NOW()
updated_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_datarequest_user_status (user_id, status)
```

### 17. privacy_auditlog (Auditoria)
```sql
id              BIGSERIAL PRIMARY KEY
user_id         BIGINT REFERENCES accounts_user(id) ON DELETE SET NULL
action          VARCHAR(30) NOT NULL              -- login, face_search, payment_approved, etc.
description     TEXT DEFAULT ''
ip_address      INET NULL
user_agent      TEXT DEFAULT ''
metadata        JSONB DEFAULT '{}'
created_at      TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_auditlog_user_action (user_id, action)
  - idx_auditlog_action_created (action, created_at)
  - idx_auditlog_created (created_at)  -- para partição por tempo
```

### 18. privacy_downloadlog (Log de Downloads)
```sql
id              BIGSERIAL PRIMARY KEY
user_id         BIGINT REFERENCES accounts_user(id) ON DELETE SET NULL
order_item_id   BIGINT REFERENCES orders_orderitem(id) ON DELETE CASCADE
token           VARCHAR(64) NOT NULL
ip_address      INET NULL
user_agent      TEXT DEFAULT ''
downloaded_at   TIMESTAMPTZ DEFAULT NOW()

Índices:
  - idx_downloadlog_user_date (user_id, downloaded_at)
  - idx_downloadlog_orderitem (order_item_id)
```

## Migrações

```bash
# Criar migração
python manage.py makemigrations apps.accounts apps.events apps.photos apps.recognition apps.orders apps.payments apps.privacy

# Aplicar
python manage.py migrate

# Verificar
python manage.py showmigrations
```

## Convenções de Nomenclatura

| Elemento | Convenção | Exemplo |
|----------|-----------|---------|
| Tabelas | `app_model` | `photos_photo`, `orders_orderitem` |
| PK | `id` (BigAutoField) | |
| FK | `<model>_id` | `event_id`, `photographer_id` |
| M2M | `<model>_<model>` | `photos_photo_galleries` (auto) |
| Índices | `idx_<table>_<cols>` | `idx_photo_event_status` |
| Unique | `uniq_<table>_<cols>` | `uniq_orderitem_order_photo` |
| Boolean | `is_`, `has_`, `can_` | `is_published`, `can_download` |
| Timestamps | `created_at`, `updated_at` | auto_now_add, auto_now |
| Status | `status` + TextChoices | `processing_status` |
| JSON | `_data`, `_metadata` | `bounding_box`, `webhook_payload` |

## Particionamento (Futuro)

Para tabelas de alto volume:

```sql
-- AuditLog: particionar por mês
CREATE TABLE privacy_auditlog_2024_01 PARTITION OF privacy_auditlog
FOR VALUES FROM ('2024-01-01') TO ('2024-02-01');

-- FaceMatch: particionar por evento
CREATE TABLE recognition_facematch_event_123 PARTITION OF recognition_facematch
FOR VALUES IN (123);
```

---

*Última atualização: MVP 1.0*
