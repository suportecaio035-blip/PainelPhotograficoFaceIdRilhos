# Deploy em Produção — GhostWire Photo (Rilhos)

> Guia completo para subir em VPS (Ubuntu 22.04/24.04) com systemd + nginx + PostgreSQL + Redis + Let's Encrypt

---

## 1. Servidor (VPS)

**Recomendado:** Hetzner CX22 (€4.51/mês) / Contabo VPS S / DigitalOcean $6/mês
- 2 vCPU, 4 GB RAM, 40-80 GB SSD
- Ubuntu 24.04 LTS

```bash
# Acesso inicial
ssh root@seu-ip

# Atualizar
apt update && apt upgrade -y

# Usuário não-root
adduser caio
usermod -aG sudo caio
su - caio

# SSH key (no seu local)
ssh-copy-id caio@seu-ip
```

---

## 2. Dependências Base

```bash
# Pacotes sistema
sudo apt install -y \
    python3.12 python3.12-venv python3.12-dev \
    postgresql postgresql-contrib \
    redis-server \
    nginx \
    certbot python3-certbot-nginx \
    git curl build-essential libpq-dev \
    pkg-config libjpeg-dev zlib1g-dev

# Verificar versões
python3.12 --version  # 3.12.x
redis-cli ping        # PONG
psql --version        # 16.x
nginx -v              # 1.24+
```

---

## 3. PostgreSQL

```bash
sudo -u postgres psql <<EOF
CREATE DATABASE rilhos_prod;
CREATE USER rilhos_user WITH ENCRYPTED PASSWORD 'senha-forte-aqui';
GRANT ALL PRIVILEGES ON DATABASE rilhos_prod TO rilhos_user;
ALTER USER rilhos_user CREATEDB;  # para testes futuros
\q
EOF

# Testar conexão
psql -h localhost -U rilhos_user -d rilhos_prod -c "SELECT version();"
```

---

## 4. Redis

```bash
# Configurar para produção (opcional: senha, bind)
sudo sed -i 's/^# requirepass .*/requirepass "sua-senha-redis"/' /etc/redis/redis.conf
sudo sed -i 's/^bind 127.0.0.1 ::1/bind 127.0.0.1/' /etc/redis/redis.conf
sudo systemctl restart redis
sudo systemctl enable redis

# Testar
redis-cli -a "sua-senha-redis" ping
```

---

## 5. Código + Virtualenv

```bash
# Clonar repo
cd /home/caio
git clone <seu-repo-url> rilhos
cd rilhos

# Virtualenv
python3.12 -m venv .venv
source .venv/bin/activate

# Dependências
pip install --upgrade pip
pip install -r requirements.txt
pip install gunicorn  # se não estiver no requirements.txt
```

---

## 6. Variáveis de Produção

```bash
# Criar .env.production
cat > .env.production <<'EOF'
DEBUG=False
SECRET_KEY=gere-com: python -c "import secrets; print(secrets.token_urlsafe(50))"
ALLOWED_HOSTS=seudominio.com,www.seudominio.com

# Database
DATABASE_URL=postgres://rilhos_user:senha-forte-aqui@localhost:5432/rilhos_prod

# Redis
REDIS_URL=redis://:sua-senha-redis@localhost:6379/0

# Google OAuth (PRODUÇÃO - configure no Google Cloud Console)
GOOGLE_OAUTH_CLIENT_ID=seu-client-id.apps.googleusercontent.com
GOOGLE_OAUTH_CLIENT_SECRET=seu-client-secret
GOOGLE_OAUTH_REDIRECT_URI=https://seudominio.com/accounts/google/login/callback/

# Email (ex: Resend, Brevo, SendGrid)
EMAIL_HOST=smtp.resend.com
EMAIL_PORT=587
EMAIL_HOST_USER=resend
EMAIL_HOST_PASSWORD=re_XXXXXXXX
DEFAULT_FROM_EMAIL=Rilhos <noreply@seudominio.com>

# AWS Rekognition (opcional)
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
AWS_REKOGNITION_COLLECTION_ID=rilhos-faces-prod

# Static/Media paths
STATIC_ROOT=/home/caio/rilhos/staticfiles
MEDIA_ROOT=/home/caio/rilhos/media
EOF

chmod 600 .env.production
```

---

## 7. Settings de Produção

```bash
# Criar config/settings_prod.py
cat > config/settings_prod.py <<'EOF'
from .settings import *  # noqa
import os

# Security
DEBUG = False
SECRET_KEY = os.environ["SECRET_KEY"]
ALLOWED_HOSTS = os.environ["ALLOWED_HOSTS"].split(",")

# Database
import dj_database_url
DATABASES = {"default": dj_database_url.parse(os.environ["DATABASE_URL"], conn_max_age=60)}

# Redis Cache + Celery
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": os.environ["REDIS_URL"],
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
    }
}
CELERY_BROKER_URL = os.environ["REDIS_URL"]
CELERY_RESULT_BACKEND = os.environ["REDIS_URL"]

# Static/Media
STATIC_ROOT = os.environ.get("STATIC_ROOT", BASE_DIR / "staticfiles")
MEDIA_ROOT = os.environ.get("MEDIA_ROOT", BASE_DIR / "media")
STATIC_URL = "/static/"
MEDIA_URL = "/media/"

# Security headers
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# CSP (ajuste se needed)
CSP_DEFAULT_SRC = ("'self'",)
CSP_SCRIPT_SRC = ("'self'", "'unsafe-inline'")  # HTMX inline scripts
CSP_STYLE_SRC = ("'self'", "'unsafe-inline'", "fonts.googleapis.com")
CSP_FONT_SRC = ("'self'", "fonts.gstatic.com")
CSP_IMG_SRC = ("'self'", "data:", "blob:")
CSP_CONNECT_SRC = ("'self'",)

# Rate limiting
RATELIMIT_USE_CACHE = "default"

# Email
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ["EMAIL_HOST"]
EMAIL_PORT = int(os.environ["EMAIL_PORT"])
EMAIL_HOST_USER = os.environ["EMAIL_HOST_USER"]
EMAIL_HOST_PASSWORD = os.environ["EMAIL_HOST_PASSWORD"]
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = os.environ["DEFAULT_FROM_EMAIL"]

# Google OAuth
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": os.environ["GOOGLE_OAUTH_CLIENT_ID"],
            "secret": os.environ["GOOGLE_OAUTH_CLIENT_SECRET"],
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
    }
}

# Logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "{levelname} {asctime} {module} {message}", "style": "{"},
    },
    "handlers": {
        "file": {
            "level": "INFO",
            "class": "logging.handlers.RotatingFileHandler",
            "filename": "/var/log/rilhos/django.log",
            "maxBytes": 1024 * 1024 * 10,
            "backupCount": 5,
            "formatter": "verbose",
        },
        "console": {"level": "INFO", "class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "root": {"handlers": ["file", "console"], "level": "INFO"},
    "loggers": {"django": {"handlers": ["file", "console"], "level": "INFO", "propagate": False}},
}
EOF
```

---

## 8. Migrações + Static + Superuser

```bash
# Carregar env
export $(cat .env.production | xargs)

# Migrações
DJANGO_SETTINGS_MODULE=config.settings_prod python manage.py migrate

# Static files
DJANGO_SETTINGS_MODULE=config.settings_prod python manage.py collectstatic --noinput

# Superuser admin
DJANGO_SETTINGS_MODULE=config.settings_prod python manage.py createsuperuser

# Verificar deploy
DJANGO_SETTINGS_MODULE=config.settings_prod python manage.py check --deploy
```

---

## 9. Systemd Services

### Gunicorn

```bash
sudo mkdir -p /var/log/rilhos /run/rilhos
sudo chown caio:www-data /var/log/rilhos /run/rilhos
```

```ini
# /etc/systemd/system/rilhos-gunicorn.service
sudo tee /etc/systemd/system/rilhos-gunicorn.service > /dev/null <<'EOF'
[Unit]
Description=Rilhos Gunicorn
After=network.target

[Service]
User=caio
Group=www-data
WorkingDirectory=/home/caio/rilhos
EnvironmentFile=/home/caio/rilhos/.env.production
ExecStart=/home/caio/rilhos/.venv/bin/gunicorn \
    --workers 3 \
    --worker-class gthread \
    --threads 2 \
    --bind unix:/run/rilhos/rilhos.sock \
    --timeout 60 \
    --access-logfile /var/log/rilhos/gunicorn_access.log \
    --error-logfile /var/log/rilhos/gunicorn_error.log \
    --capture-output \
    --enable-stdio-inheritance \
    config.wsgi:application
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
```

### Celery Worker

```ini
# /etc/systemd/system/rilhos-celery.service
sudo tee /etc/systemd/system/rilhos-celery.service > /dev/null <<'EOF'
[Unit]
Description=Rilhos Celery Worker
After=network.target redis.service
Requires=redis.service

[Service]
User=caio
Group=www-data
WorkingDirectory=/home/caio/rilhos
EnvironmentFile=/home/caio/rilhos/.env.production
ExecStart=/home/caio/rilhos/.venv/bin/celery -A config worker -l info --concurrency=2
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF
```

### Celery Beat (tasks periódicas)

```ini
# /etc/systemd/system/rilhos-celery-beat.service
sudo tee /etc/systemd/system/rilhos-celery-beat.service > /dev/null <<'EOF'
[Unit]
Description=Rilhos Celery Beat
After=network.target redis.service
Requires=redis.service

[Service]
User=caio
Group=www-data
WorkingDirectory=/home/caio/rilhos
EnvironmentFile=/home/caio/rilhos/.env.production
ExecStart=/home/caio/rilhos/.venv/bin/celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF
```

### Ativar Services

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now rilhos-gunicorn rilhos-celery rilhos-celery-beat

# Verificar status
sudo systemctl status rilhos-gunicorn
sudo systemctl status rilhos-celery
sudo systemctl status rilhos-celery-beat

# Logs
sudo journalctl -u rilhos-gunicorn -f
sudo journalctl -u rilhos-celery -f
```

---

## 10. Nginx

```nginx
# /etc/nginx/sites-available/rilhos
sudo tee /etc/nginx/sites-available/rilhos > /dev/null <<'EOF'
# Rate limiting zones
limit_req_zone $binary_remote_addr zone=auth:10m rate=5r/s;
limit_req_zone $binary_remote_addr zone=api:10m rate=30r/s;
limit_req_zone $binary_remote_addr zone=upload:10m rate=2r/s;

upstream rilhos_backend {
    server unix:/run/rilhos/rilhos.sock fail_timeout=0;
}

server {
    listen 80;
    server_name seudominio.com www.seudominio.com;

    # Let's Encrypt challenge
    location /.well-known/acme-challenge/ {
        root /var/www/html;
    }

    # Redirect all to HTTPS
    location / {
        return 301 https://$server_name$request_uri;
    }
}

server {
    listen 443 ssl http2;
    server_name seudominio.com www.seudominio.com;

    # SSL (preenchido pelo certbot)
    ssl_certificate /etc/letsencrypt/live/seudominio.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/seudominio.com/privkey.pem;

    # SSL config moderna
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384;
    ssl_prefer_server_ciphers off;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;

    # Security headers
    add_header X-Frame-Options "DENY" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=()" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' fonts.googleapis.com; font-src 'self' fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self';" always;

    # Client max body size (uploads)
    client_max_body_size 50M;

    # Gzip
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types text/plain text/css text/xml text/javascript application/javascript application/json application/xml application/rss+xml image/svg+xml;

    # Static files
    location /static/ {
        alias /home/caio/rilhos/staticfiles/;
        expires 1y;
        add_header Cache-Control "public, immutable";
        access_log off;
    }

    # Media files
    location /media/ {
        alias /home/caio/rilhos/media/;
        expires 30d;
        add_header Cache-Control "public";
    }

    # Auth endpoints - rate limited
    location /accounts/ {
        limit_req zone=auth burst=10 nodelay;
        proxy_pass http://rilhos_backend;
        include proxy_params;
    }

    # Upload endpoints - stricter rate limit
    location /photos/upload/ {
        limit_req zone=upload burst=5 nodelay;
        proxy_pass http://rilhos_backend;
        include proxy_params;
        proxy_read_timeout 120s;
        proxy_send_timeout 120s;
    }

    # API/HTMX endpoints
    location / {
        limit_req zone=api burst=50 nodelay;
        proxy_pass http://rilhos_backend;
        include proxy_params;
        proxy_read_timeout 60s;
        proxy_send_timeout 60s;
    }
}
EOF

# Proxy params (padrão nginx)
sudo tee /etc/nginx/proxy_params > /dev/null <<'EOF'
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-Host $host;
proxy_set_header X-Forwarded-Port $server_port;
proxy_cache_bypass $http_upgrade;
proxy_http_version 1.1;
proxy_buffering off;
EOF

# Ativar site
sudo ln -sf /etc/nginx/sites-available/rilhos /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

---

## 11. SSL (Let's Encrypt)

```bash
# Certificado inicial
sudo certbot --nginx -d seudominio.com -d www.seudominio.com \
    --email seu@email.com --agree-tos --no-eff-email \
    --redirect --hsts --staple-ocsp

# Verificar renovação automática
sudo systemctl status certbot.timer
sudo certbot renew --dry-run
```

---

## 12. Google OAuth — Configuração de Produção

1. Acesse [Google Cloud Console](https://console.cloud.google.com/)
2. **APIs & Services → Credentials**
3. Edite seu **OAuth 2.0 Client ID** (ou crie novo: "Web application")
4. **Authorized redirect URIs**:
   ```
   https://seudominio.com/accounts/google/login/callback/
   ```
5. **Authorized JavaScript origins**:
   ```
   https://seudominio.com
   ```
6. Copie **Client ID** e **Client Secret** para `.env.production`
7. Reinicie gunicorn:
   ```bash
   sudo systemctl restart rilhos-gunicorn
   ```

---

## 13. Checklist Pós-Deploy

```bash
# 1. Health check
curl -I https://seudominio.com/
# Deve retornar 200 + security headers

# 2. Login Google OAuth
# Acesse https://seudominio.com/accounts/login/ → clique Google → deve funcionar

# 3. Static files
curl -I https://seudominio.com/static/css/main.css
# 200 + cache headers

# 4. Media upload test
# Login como fotógrafo → criar evento → upload foto

# 5. Celery tasks
# Verificar logs: sudo journalctl -u rilhos-celery -f
# Trigger uma task (ex: processar faces)

# 6. Security check
DJANGO_SETTINGS_MODULE=config.settings_prod python manage.py check --deploy
# Deve mostrar "System check identified no issues (0 silenced)."

# 7. Backup test
pg_dump -U rilhos_user rilhos_prod | gzip > /home/caio/backups/rilhos_$(date +%F).sql.gz
```

---

## 14. Manutenção

### Logs
```bash
# Django/Gunicorn
sudo journalctl -u rilhos-gunicorn -f
tail -f /var/log/rilhos/django.log

# Celery
sudo journalctl -u rilhos-celery -f
sudo journalctl -u rilhos-celery-beat -f

# Nginx
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log
```

### Deploy Atualização
```bash
cd /home/caio/rilhos
git pull
source .venv/bin/activate
pip install -r requirements.txt
export $(cat .env.production | xargs)
DJANGO_SETTINGS_MODULE=config.settings_prod python manage.py migrate
DJANGO_SETTINGS_MODULE=config.settings_prod python manage.py collectstatic --noinput
sudo systemctl restart rilhos-gunicorn rilhos-celery rilhos-celery-beat
```

### Backup Automático (cron)
```bash
# /etc/cron.daily/rilhos-backup
sudo tee /etc/cron.daily/rilhos-backup > /dev/null <<'EOF'
#!/bin/bash
BACKUP_DIR="/home/caio/backups"
mkdir -p "$BACKUP_DIR"
pg_dump -U rilhos_user rilhos_prod | gzip > "$BACKUP_DIR/rilhos_$(date +%F).sql.gz"
find "$BACKUP_DIR" -name "rilhos_*.sql.gz" -mtime +30 -delete
EOF
sudo chmod +x /etc/cron.daily/rilhos-backup
```

---

## 15. Troubleshooting

| Problema | Solução |
|----------|---------|
| `502 Bad Gateway` | `sudo systemctl status rilhos-gunicorn` → ver logs |
| `DisallowedHost` | Verificar `ALLOWED_HOSTS` no `.env.production` |
| `CSRF verification failed` | `SECURE_PROXY_SSL_HEADER` + nginx `X-Forwarded-Proto` |
| Google OAuth redirect mismatch | URI no Cloud Console deve ser **exata** (com `/` final) |
| Celery tasks não rodam | `sudo systemctl status redis` + `sudo journalctl -u rilhos-celery` |
| Upload falha > 10MB | `client_max_body_size 50M` no nginx + `DATA_UPLOAD_MAX_MEMORY_SIZE` no Django |
| Static 404 | `collectstatic` rodou? `STATIC_ROOT` correto? nginx alias aponta pra lá? |

---

## 16. Monitoramento Opcional

- **Uptime:** UptimeRobot (grátis 50 monitors)
- **Logs:** Loki + Grafana ou Papertrail
- **Erros:** Sentry (grátis 5k events/mês)
- **Performance:** Django Silk ou django-query-profiler

---

## Arquivos de Referência

- `config/settings_prod.py` — settings produção
- `.env.production` — variáveis (não commitar!)
- `/etc/systemd/system/rilhos-*.service` — services
- `/etc/nginx/sites-available/rilhos` — nginx config

---

*Última atualização: 2026-11-29 — Testado em Ubuntu 24.04 LTS*