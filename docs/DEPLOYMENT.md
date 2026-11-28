# Deploy - GhostWire Photo

## Visão Geral

Este documento descreve o processo de deploy em produção usando Docker, Gunicorn, Nginx e PostgreSQL gerenciado.

## Arquitetura de Produção

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Client    │────▶│   Nginx     │────▶│  Gunicorn   │
│  (Browser)  │     │  (SSL,      │     │  (Django    │
└─────────────┘     │  Static,    │     │   Workers)  │
                    │  Proxy)     │     └──────┬──────┘
                    └─────────────┘            │
                           │                   │
                    ┌──────▼──────┐     ┌──────▼──────┐
                    │  PostgreSQL │     │    Redis    │
                    │  (Managed)  │     │  (Managed)  │
                    └─────────────┘     └─────────────┘
                           │                   │
                    ┌──────▼──────┐     ┌──────▼──────┐
                    │   S3/R2     │     │  Celery     │
                    │  (Storage)  │     │  Workers    │
                    └─────────────┘     └─────────────┘
```

## Pré-requisitos

- Servidor Linux (Ubuntu 22.04+ ou Amazon Linux 2023)
- Docker 24+ e Docker Compose 2+
- Domínio configurado com DNS A/AAAA
- Acesso a serviços gerenciados:
  - PostgreSQL (RDS, CloudSQL, Azure DB, etc.)
  - Redis (ElastiCache, Memorystore, etc.)
  - S3/R2 (AWS S3, Cloudflare R2, MinIO)
  - Amazon Rekognition (us-east-1 recomendado)

---

## 1. Preparação do Servidor

```bash
# Atualizar sistema
sudo apt update && sudo apt upgrade -y

# Instalar Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker

# Instalar Docker Compose (plugin)
sudo apt install docker-compose-plugin

# Verificar
docker --version
docker compose version
```

---

## 2. Configuração de Variáveis

```bash
# No diretório do projeto
cp .env.example .env.production

# Editar com valores de PRODUÇÃO
vim .env.production
```

### Variáveis Críticas (Produção)

```bash
# Django
DEBUG=False
SECRET_KEY=django-insecure-XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX  # gerar com: python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
ALLOWED_HOSTS=seudominio.com,www.seudominio.com

# Database (PostgreSQL gerenciado)
DATABASE_URL=postgres://usuario:senha-forte@host.rds.amazonaws.com:5432/ghostwire

# Storage (S3/R2)
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
AWS_STORAGE_BUCKET_NAME=ghostwire-photos-prod
AWS_S3_REGION_NAME=us-east-1
AWS_S3_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com  # se R2
AWS_DEFAULT_ACL=private
AWS_QUERYSTRING_AUTH=True
AWS_QUERYSTRING_EXPIRE=3600

# Rekognition
AWS_REKOGNITION_REGION=us-east-1
FACE_SIMILARITY_THRESHOLD=90

# Mercado Pago (PRODUÇÃO)
MERCADO_PAGO_ACCESS_TOKEN=APP_USR-XXXXXXXXXXXXXXXXXXXXXXXX
MERCADO_PAGO_PUBLIC_KEY=APP_USR-XXXXXXXXXXXXXXXXXXXXXXXX
MERCADO_PAGO_WEBHOOK_SECRET=whsec_XXXXXXXXXXXXXXXXXXXXXXXX
MERCADO_PAGO_SANDBOX=False

# Email (SendGrid, SES, etc.)
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.sendgrid.net
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=apikey
EMAIL_HOST_PASSWORD=SG.XXXXXXXXXXXXXXXXXXXXXXXX
DEFAULT_FROM_EMAIL=GhostWire Photo <noreply@seudominio.com>

# Celery/Redis (Gerenciado)
CELERY_BROKER_URL=rediss://usuario:senha@host.redis.amazonaws.com:6379/0
CELERY_RESULT_BACKEND=rediss://usuario:senha@host.redis.amazonaws.com:6379/1

# Security
CSRF_TRUSTED_ORIGINS=https://seudominio.com,https://www.seudominio.com
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True

# Site
SITE_NAME=GhostWire Photo
SITE_URL=https://seudominio.com
PRIVACY_NOTICE_VERSION=1.0
```

---

## 3. Docker Compose de Produção

```yaml
# docker-compose.prod.yml
version: '3.8'

services:
  web:
    build:
      context: .
      dockerfile: Dockerfile.prod
    container_name: ghostwire-web
    restart: unless-stopped
    env_file: .env.production
    expose:
      - "8000"
    volumes:
      - staticfiles:/app/staticfiles
      - media:/app/media
    depends_on:
      - redis
    command: >
      sh -c "python manage.py migrate --noinput &&
             python manage.py collectstatic --noinput &&
             gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 4 --threads 2 --timeout 120 --access-logfile - --error-logfile -"

  celery-worker:
    build:
      context: .
      dockerfile: Dockerfile.prod
    container_name: ghostwire-celery-worker
    restart: unless-stopped
    env_file: .env.production
    command: celery -A config worker -l info --concurrency=4 -Q default,photos,recognition,payments
    depends_on:
      - redis

  celery-beat:
    build:
      context: .
      dockerfile: Dockerfile.prod
    container_name: ghostwire-celery-beat
    restart: unless-stopped
    env_file: .env.production
    command: celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
    depends_on:
      - redis

  nginx:
    image: nginx:alpine
    container_name: ghostwire-nginx
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/prod.conf:/etc/nginx/nginx.conf:ro
      - ./nginx/conf.d:/etc/nginx/conf.d:ro
      - staticfiles:/var/www/static:ro
      - media:/var/www/media:ro
      - ./certbot/conf:/etc/letsencrypt:ro
      - ./certbot/www:/var/www/certbot:ro
    depends_on:
      - web

volumes:
  staticfiles:
  media:
```

---

## 4. Dockerfile de Produção

```dockerfile
# Dockerfile.prod
FROM python:3.11-slim

# Dependências do sistema
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    libjpeg-dev \
    zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

# Diretório de trabalho
WORKDIR /app

# Usuário não-root
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Código
COPY . .
RUN chown -R appuser:appuser /app

USER appuser

# Coletar estáticos (build time para cache)
RUN python manage.py collectstatic --noinput || true

EXPOSE 8000

# Comando padrão (sobrescrito no compose)
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]
```

---

## 5. Configuração Nginx

```nginx
# nginx/prod.conf
user nginx;
worker_processes auto;
error_log /var/log/nginx/error.log warn;
pid /var/run/nginx.pid;

events {
    worker_connections 1024;
    use epoll;
    multi_accept on;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;

    # Logging
    log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                    '$status $body_bytes_sent "$http_referer" '
                    '"$http_user_agent" "$http_x_forwarded_for"';
    access_log /var/log/nginx/access.log main;

    # Performance
    sendfile on;
    tcp_nopush on;
    tcp_nodelay on;
    keepalive_timeout 65;
    types_hash_max_size 2048;
    client_max_body_size 50M;

    # Gzip
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types text/plain text/css text/xml text/javascript application/javascript application/json application/xml;

    # Upstream
    upstream django {
        server web:8000;
        keepalive 32;
    }

    # HTTP → HTTPS redirect
    server {
        listen 80;
        server_name seudominio.com www.seudominio.com;

        location /.well-known/acme-challenge/ {
            root /var/www/certbot;
        }

        location / {
            return 301 https://$host$request_uri;
        }
    }

    # HTTPS
    server {
        listen 443 ssl http2;
        server_name seudominio.com www.seudominio.com;

        # SSL (Let's Encrypt)
        ssl_certificate /etc/letsencrypt/live/seudominio.com/fullchain.pem;
        ssl_certificate_key /etc/letsencrypt/live/seudominio.com/privkey.pem;
        include /etc/letsencrypt/options-ssl-nginx.conf;
        ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;

        # Security headers
        add_header X-Frame-Options "DENY" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header X-XSS-Protection "1; mode=block" always;
        add_header Referrer-Policy "strict-origin-when-cross-origin" always;
        add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline' cdn.jsdelivr.net unpkg.com; style-src 'self' 'unsafe-inline' cdn.jsdelivr.net; img-src 'self' data: blob: *.r2.cloudflarestorage.com; font-src 'self' cdn.jsdelivr.net; connect-src 'self' api.mercadopago.com;" always;

        # Static files
        location /static/ {
            alias /var/www/static/;
            expires 1y;
            add_header Cache-Control "public, immutable";
            access_log off;
        }

        location /media/ {
            alias /var/www/media/;
            expires 1y;
            add_header Cache-Control "public";
            access_log off;
        }

        # Django app
        location / {
            proxy_pass http://django;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_redirect off;
            
            proxy_buffering off;
            proxy_request_buffering off;
            proxy_http_version 1.1;
            proxy_set_header Connection "";
            
            # Timeouts
            proxy_connect_timeout 30s;
            proxy_send_timeout 60s;
            proxy_read_timeout 60s;
        }

        # Webhook Mercado Pago (sem buffer para receber body raw)
        location /payments/webhook/ {
            proxy_pass http://django;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_request_buffering off;
        }
    }
}
```

---

## 6. SSL com Let's Encrypt

```bash
# Criar diretórios
mkdir -p certbot/conf certbot/www

# Obter certificado inicial (staging para testar)
docker run --rm -it \
  -v $(pwd)/certbot/conf:/etc/letsencrypt \
  -v $(pwd)/certbot/www:/var/www/certbot \
  certbot/certbot certonly \
  --webroot -w /var/www/certbot \
  --staging \
  -d seudominio.com -d www.seudominio.com \
  --email admin@seudominio.com \
  --agree-tos --no-eff-email

# Produção (remover --staging)
docker run --rm -it \
  -v $(pwd)/certbot/conf:/etc/letsencrypt \
  -v $(pwd)/certbot/www:/var/www/certbot \
  certbot/certbot certonly \
  --webroot -w /var/www/certbot \
  -d seudominio.com -d www.seudominio.com \
  --email admin@seudominio.com \
  --agree-tos --no-eff-email

# Auto-renovação (cron)
echo "0 3 * * * docker run --rm -v $(pwd)/certbot/conf:/etc/letsencrypt -v $(pwd)/certbot/www:/var/www/certbot certbot/certbot renew --quiet && docker compose -f docker-compose.prod.yml restart nginx" | sudo crontab -
```

---

## 7. Deploy Inicial

```bash
# 1. Subir containers
docker compose -f docker-compose.prod.yml up -d

# 2. Verificar logs
docker compose -f docker-compose.prod.yml logs -f web

# 3. Criar superusuário
docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser

# 4. Verificar migrações
docker compose -f docker-compose.prod.yml exec web python manage.py showmigrations

# 5. Testar saúde
curl -f https://seudominio.com/ || echo "Falha"
```

---

## 8. Atualizações (Zero Downtime)

```bash
# 1. Pull nova imagem
docker compose -f docker-compose.prod.yml pull

# 2. Build se mudou código
docker compose -f docker-compose.prod.yml build

# 3. Deploy rolling (web)
docker compose -f docker-compose.prod.yml up -d --no-deps web

# 4. Migrações (se houver)
docker compose -f docker-compose.prod.yml exec web python manage.py migrate --noinput

# 5. Collectstatic (se houver)
docker compose -f docker-compose.prod.yml exec web python manage.py collectstatic --noinput

# 6. Restart workers
docker compose -f docker-compose.prod.yml restart celery-worker celery-beat
```

---

## 9. Backup Automatizado

```bash
#!/bin/bash
# backup.sh - Executar via cron diário

DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/backups/ghostwire"
S3_BUCKET="s3://ghostwire-backups"

mkdir -p $BACKUP_DIR

# PostgreSQL dump
docker exec ghostwire-db pg_dump -U ghostwire ghostwire | gzip > $BACKUP_DIR/db_$DATE.sql.gz

# Upload para S3
aws s3 cp $BACKUP_DIR/db_$DATE.sql.gz $S3_BUCKET/db/

# Limpar locais > 30 dias
find $BACKUP_DIR -name "db_*.sql.gz" -mtime +30 -delete

# Log
echo "Backup completed: $DATE" >> /var/log/ghostwire-backup.log
```

```bash
# Cron
0 2 * * * /path/to/backup.sh
```

---

## 10. Monitoramento

### Health Checks
```bash
# Django
curl -f https://seudominio.com/health/ || alert

# Database
docker exec ghostwire-db pg_isready -U ghostwire -d ghostwire

# Redis
docker exec ghostwire-redis redis-cli ping

# Celery
docker compose -f docker-compose.prod.yml exec celery-worker celery -A config inspect ping
```

### Logs Centralizados (Opcional)
```yaml
# docker-compose.prod.yml - adicionar ao serviço web
logging:
  driver: "json-file"
  options:
    max-size: "10m"
    max-file: "5"
# Ou usar Loki, Datadog, CloudWatch, etc.
```

### Métricas (Prometheus/Grafana)
```python
# requirements.txt adicionar
django-prometheus>=2.3.0

# settings.py
INSTALLED_APPS += ['django_prometheus']
MIDDLEWARE = ['django_prometheus.middleware.PrometheusBeforeMiddleware'] + MIDDLEWARE + ['django_prometheus.middleware.PrometheusAfterMiddleware']

# urls.py
path('', include('django_prometheus.urls')),
```

---

## 11. Troubleshooting

### Container não sobe
```bash
docker compose -f docker-compose.prod.yml logs web
# Verificar: SECRET_KEY, DATABASE_URL, migrações pendentes
```

### Erro 502 Bad Gateway
```bash
# Nginx não consegue conectar no web
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs web
# Verificar se gunicorn está rodando na porta 8000
```

### Static files 404
```bash
docker compose -f docker-compose.prod.yml exec web python manage.py collectstatic --noinput
# Verificar volumes staticfiles montado no nginx
```

### Celery tasks não executam
```bash
docker compose -f docker-compose.prod.yml logs celery-worker
# Verificar: CELERY_BROKER_URL, Redis acessível, tasks registradas
```

### Webhook Mercado Pago falha
```bash
# Verificar logs do webhook
docker compose -f docker-compose.prod.yml logs web | grep webhook
# Verificar: MERCADO_PAGO_WEBHOOK_SECRET, URL pública acessível, firewall
```

---

## 12. Checklist Pós-Deploy

- [ ] Site carrega em HTTPS
- [ ] Certificado SSL válido (não staging)
- [ ] Headers de segurança presentes (HSTS, CSP, etc.)
- [ ] Login/cadastro funcionando
- [ ] Email de verificação chega
- [ ] Upload de foto (fotógrafo) funciona
- [ ] Prévia com marca-d'água gerada
- [ ] Reconhecimento facial processa (Rekognition acessível)
- [ ] Busca por selfie retorna resultados
- [ ] Checkout cria pedido
- [ ] Redirect Mercado Pago funciona
- [ ] Webhook recebe e valida pagamento
- [ ] Download libera arquivo original
- [ ] Rate limiting ativo
- [ ] Backup rodando
- [ ] Logs centralizados
- [ ] Alertas configurados

---

## Rollback

```bash
# Voltar imagem anterior
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d --no-deps web

# Se migração problemática
docker compose -f docker-compose.prod.yml exec web python manage.py migrate apps.photos 000X_previous
```

---

*Deploy guide - manter atualizado com mudanças de infraestrutura*
