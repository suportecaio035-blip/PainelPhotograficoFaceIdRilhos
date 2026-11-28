# GhostWire Photo

> Plataforma web para comercialização de fotografias de eventos com reconhecimento facial.

## 📋 Sobre o Projeto

O **GhostWire Photo** é um MVP (Minimum Viable Product) para fotógrafos e pequenos negócios de fotografia de eventos. A plataforma permite que participantes encontrem suas fotos através de reconhecimento facial, visualizem prévias protegidas, realizem pagamentos e baixem os arquivos originais.

### ✨ Funcionalidades Principais

- **Autenticação completa**: Cadastro, login, recuperação de senha, perfis (cliente, fotógrafo, admin)
- **Gestão de eventos**: CRUD de eventos, publicação, galerias, capa
- **Upload de fotos**: Múltiplos arquivos, validação rigorosa, storage privado (S3/R2/MinIO)
- **Prévias com marca-d'água**: Geração automática, original nunca exposto publicamente
- **Reconhecimento facial**: Integração com Amazon Rekognition (adapter pattern), indexação por evento, busca por selfie
- **Consentimento LGPD**: Tratamento de dados biométricos sensíveis com consentimento explícito, retenção configurável
- **Carrinho e pedidos**: Seleção de fotos, cálculo de preço, criação de pedidos
- **Pagamentos**: Integração Mercado Pago (PIX), webhooks idempotentes, validação de assinatura
- **Downloads seguros**: URLs assinadas temporárias (1h), controle de downloads, logs de auditoria
- **Privacidade LGPD**: Exercício de direitos (acesso, correção, exclusão, portabilidade), exclusão de conta, exportação de dados

## 🏗️ Arquitetura

```
GhostWire Photo
├── config/                 # Configurações Django (settings, urls, wsgi, celery)
├── apps/
│   ├── accounts/           # Usuários, autenticação, perfis
│   ├── events/             # Eventos, galerias
│   ├── photos/             # Upload, storage, prévias, marca-d'água
│   ├── recognition/        # Reconhecimento facial (provider adapter)
│   ├── orders/             # Carrinho, pedidos, itens
│   ├── payments/           # Mercado Pago, webhooks, downloads
│   └── privacy/            # LGPD, consentimento, auditoria, exclusão
├── templates/              # Templates base + por app
├── static/                 # CSS, JS, assets
├── media/                  # Uploads temporários (dev)
├── tests/                  # Testes automatizados
└── docs/                   # Documentação técnica
```

### Princípios

- **Separação de responsabilidades**: Um app Django por domínio
- **Business logic em services**: Views finas, services com regras de negócio
- **Integrações desacopladas**: Adapter pattern para provedores externos
- **Configuração externa**: `.env` + `django-environ`
- **Segurança por padrão**: Storage privado, URLs assinadas, validação rigorosa

## 🛠️ Stack Tecnológica

| Camada | Tecnologia |
|--------|------------|
| Backend | Python 3.11+, Django 5.0 |
| Database | PostgreSQL 16 |
| Storage | S3-compatível (AWS S3, Cloudflare R2, MinIO) |
| Facial Recognition | Amazon Rekognition |
| Payments | Mercado Pago (PIX) |
| Task Queue | Celery + Redis |
| Frontend | Django Templates + Bootstrap 5 + HTMX |
| Deploy | Docker + Docker Compose, Gunicorn, Nginx |

## 🚀 Início Rápido

### Pré-requisitos

- Docker e Docker Compose
- Python 3.11+ (para desenvolvimento local sem Docker)

### Com Docker (Recomendado)

```bash
# Clonar repositório
cd ghostwire-photo

# Copiar variáveis de ambiente
cp .env.example .env
# Editar .env com suas credenciais

# Subir containers
docker-compose up -d

# Aplicar migrações
docker-compose exec web python manage.py migrate

# Criar superusuário
docker-compose exec web python manage.py createsuperuser

# Coletar arquivos estáticos
docker-compose exec web python manage.py collectstatic --noinput
```

A aplicação estará disponível em `http://localhost:8000`

### Desenvolvimento Local (sem Docker)

```bash
# Criar virtualenv
python -m venv .venv
source .venv/bin/activate

# Instalar dependências
pip install -r requirements.txt

# Configurar PostgreSQL local e Redis
# Editar .env com DATABASE_URL e CELERY_BROKER_URL

# Migrações
python manage.py migrate

# Servidor de desenvolvimento
python manage.py runserver

# Em outro terminal - Celery worker
celery -A config worker -l info

# Em outro terminal - Celery beat
celery -A config beat -l info
```

## ⚙️ Configuração

### Variáveis de Ambiente Principais

Copie `.env.example` para `.env` e configure:

```bash
# Django
DEBUG=True
SECRET_KEY=sua-chave-secreta-forte
ALLOWED_HOSTS=localhost,127.0.0.1

# Database
DATABASE_URL=postgres://user:pass@host:5432/db

# Storage (S3/R2/MinIO)
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_STORAGE_BUCKET_NAME=ghostwire-photos
AWS_S3_ENDPOINT_URL=  # Para R2: https://<account>.r2.cloudflarestorage.com
AWS_S3_REGION_NAME=us-east-1

# Amazon Rekognition
AWS_REKOGNITION_REGION=us-east-1
FACE_SIMILARITY_THRESHOLD=90

# Mercado Pago
MERCADO_PAGO_ACCESS_TOKEN=
MERCADO_PAGO_PUBLIC_KEY=
MERCADO_PAGO_WEBHOOK_SECRET=
MERCADO_PAGO_SANDBOX=True

# Email
EMAIL_HOST=
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=

# Celery/Redis
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1
```

### Serviços Externos Necessários

| Serviço | Uso | Custo Estimado (MVP) |
|---------|-----|---------------------|
| PostgreSQL | Banco principal | R$ 0 (local) / ~R$ 50-150/mês (gerenciado) |
| Amazon Rekognition | Reconhecimento facial | ~$1.00 por 1.000 imagens indexadas + $1.00 por 1.000 buscas |
| S3/R2/MinIO | Storage privado | ~R$ 10-30/mês (R2 mais barato) |
| Mercado Pago | Pagamentos PIX | 1.99% + R$ 0,39 por transação |
| Redis | Celery/Cache | R$ 0 (local) / ~R$ 30-80/mês (gerenciado) |

> ⚠️ **Importante**: Dados biométricos são **dados sensíveis (LGPD Art. 5º, II)**. Exige base legal clara, consentimento específico, retenção definida e procedimento de exclusão.

## 🧪 Testes

```bash
# Rodar todos os testes
pytest

# Com cobertura
pytest --cov=apps --cov-report=html

# Testes específicos
pytest apps/accounts/tests/
pytest apps/photos/tests/test_storage.py
```

## 📁 Estrutura de Pastas Detalhada

```
├── config/
│   ├── settings.py         # Configurações principais (django-environ)
│   ├── urls.py             # URLs raiz
│   ├── wsgi.py             # WSGI para Gunicorn
│   ├── asgi.py             # ASGI para Daphne
│   ├── celery.py           # Config Celery + beat schedule
│   ├── views.py            # Error handlers (400, 403, 404, 500)
│   └── context_processors.py
├── apps/
│   ├── accounts/
│   │   ├── models.py       # User (AbstractUser, email como username, roles)
│   │   ├── views.py        # Dashboard fotógrafo, perfil, privacidade
│   │   ├── adapters.py     # Allauth customização
│   │   └── urls.py
│   ├── events/
│   │   ├── models.py       # Event, Gallery, ProcessingStatus
│   │   ├── views.py        # ListView, DetailView, CRUD, publicação
│   │   └── urls.py
│   ├── photos/
│   │   ├── models.py       # Photo, PhotoBatch, ProcessingStatus
│   │   ├── storage.py      # Validação, prévia com marca-d'água, helpers S3
│   │   ├── services.py     # PhotoUploadService, PhotoProcessingService
│   │   ├── tasks.py        # Celery tasks (prévia, limpeza)
│   │   ├── views.py        # Upload múltiplo, listagem, detalhe, reprocessar
│   │   └── urls.py
│   ├── recognition/
│   │   ├── models.py       # FaceReference, BiometricConsent, FaceSearch, FaceMatch
│   │   ├── providers/      # Adapter pattern
│   │   │   ├── base.py     # Interface BaseFaceProvider
│   │   │   └── aws_rekognition.py
│   │   ├── services.py     # FaceIndexingService, FaceSearchService, ConsentService
│   │   ├── tasks.py        # Indexação facial, limpeza biométrica
│   │   ├── views.py        # Busca facial, consentimento, feedback
│   │   └── urls.py
│   ├── orders/
│   │   ├── models.py       # Order, OrderItem, Cart, CartItem
│   │   ├── views.py        # Carrinho, checkout, lista pedidos
│   │   └── urls.py
│   ├── payments/
│   │   ├── models.py       # Payment, PaymentWebhook, DownloadToken
│   │   ├── services.py     # MercadoPagoService, PaymentService, DownloadService
│   │   ├── tasks.py        # Criar preferência, verificar pendentes, limpeza tokens
│   │   ├── views.py        # Checkout, webhook, sucesso/falha, download
│   │   └── urls.py
│   └── privacy/
│       ├── models.py       # DataRequest, AuditLog, DownloadLog
│       ├── services.py     # (em views)
│       ├── tasks.py        # Exclusão LGPD, limpeza selfies, dados biométricos
│       ├── views.py        # Direitos titular, exclusão conta, exportação
│       └── urls.py
├── templates/
│   ├── base.html           # Layout principal (Bootstrap 5 dark theme)
│   ├── base/               # navbar, footer
│   ├── pages/              # about, privacy, terms
│   ├── errors/             # 400, 403, 404, 500
│   └── apps/...            # Templates por app
├── static/
│   ├── css/
│   │   ├── variables.css   # Design system (cores GhostWire)
│   │   └── main.css        # Estilos principais
│   └── js/
│       └── main.js         # Utilitários, GW namespace, HTMX helpers
├── docker-compose.yml      # PostgreSQL, Redis, MinIO (dev)
├── Dockerfile              # Imagem da aplicação
├── requirements.txt
├── .env.example
└── README.md
```

## 📚 Documentação

- [Arquitetura](docs/ARCHITECTURE.md)
- [Banco de Dados](docs/DATABASE.md)
- [Segurança](docs/SECURITY.md)
- [Deploy](docs/DEPLOYMENT.md)

## 🔒 Segurança e LGPD

- **Autenticação**: Django Auth + Allauth (email verification, rate limiting)
- **Armazenamento**: Arquivos originais em bucket privado, prévias separadas
- **Downloads**: URLs assinadas (S3) com expiração 1h, tokens de uso único
- **Pagamentos**: Validação de webhook (HMAC-SHA256), idempotência, não confia no frontend
- **Biometria**: Consentimento explícito, retenção automática, exclusão sob demanda
- **Headers**: CSP, HSTS, X-Frame-Options, CSRF protection
- **Auditoria**: Log de todas as ações sensíveis

## 🚢 Deploy em Produção

```bash
# Build da imagem
docker build -t ghostwire-photo .

# Variáveis de produção (exemplo)
export DEBUG=False
export SECRET_KEY=...
export DATABASE_URL=postgres://...
export AWS_ACCESS_KEY_ID=...
export AWS_SECRET_ACCESS_KEY=...
export MERCADO_PAGO_ACCESS_TOKEN=...
export MERCADO_PAGO_SANDBOX=False

# Docker Compose produção (com Nginx, Gunicorn)
docker-compose -f docker-compose.prod.yml up -d
```

### Checklist de Produção

- [ ] `DEBUG=False`
- [ ] `SECRET_KEY` forte e única
- [ ] `ALLOWED_HOSTS` configurado
- [ ] HTTPS/TLS 1.3 (Nginx + Let's Encrypt)
- [ ] PostgreSQL gerenciado com backup automático
- [ ] Redis gerenciado
- [ ] S3/R2 com bucket privado, versionamento
- [ ] Amazon Rekognition em região adequada
- [ ] Mercado Pago em modo produção
- [ ] Email transacional configurado (SendGrid, SES, etc.)
- [ ] Monitoramento (Sentry, Datadog, etc.)
- [ ] Backup automatizado do banco e storage

## 🤝 Contribuindo

1. Fork o projeto
2. Crie uma branch (`git checkout -b feature/nova-funcionalidade`)
3. Commit suas mudanças (`git commit -am 'Add: nova funcionalidade'`)
4. Push para a branch (`git push origin feature/nova-funcionalidade`)
5. Abra um Pull Request

## 📄 Licença

Este projeto está sob a licença MIT. Veja [LICENSE](LICENSE) para detalhes.

## 📞 Contato

- **Projeto**: GhostWire Photo
- **Email**: contato@ghostwire.photo
- **Privacidade**: privacidade@ghostwire.photo
- **DPO**: dpo@ghostwire.photo

---

**Desenvolvido com ❤️ para fotógrafos de eventos**
