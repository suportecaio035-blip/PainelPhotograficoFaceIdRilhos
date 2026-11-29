# GhostWire Photo (Rilhos)

> Plataforma de vendas de fotos de eventos com busca por reconhecimento facial — LGPD-compliant, Django + HTMX + Bootstrap 5

[![Python](https://img.shields.io/badge/Python-3.12+-blue?logo=python&logoColor=white)](https://python.org)
[![Django](https://img.shields.io/badge/Django-5.0-green?logo=django&logoColor=white)](https://djangoproject.com)
[![HTMX](https://img.shields.io/badge/HTMX-2.0-333?logo=htmx&logoColor=white)](https://htmx.org)
[![Tests](https://img.shields.io/badge/Tests-88%20passing-brightgreen)](https://github.com)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

---

## Visão Geral

**GhostWire Photo** (nome interno: **Rilhos**) é uma plataforma completa para fotógrafos de eventos venderem fotos online. O diferencial: **busca por reconhecimento facial** — o cliente faz upload de uma selfie e encontra todas as fotos em que aparece, sem precisar navegar por centenas de imagens.

### Para quem é
- Fotógrafos de eventos (casamentos, formaturas, corporativos, esportes)
- Estúdios que querem automatizar a entrega e venda de fotos
- Qualquer um que precise de galeria privada com busca facial

---

## Funcionalidades Principais

| Área | Funcionalidades |
|------|----------------|
| **Autenticação** | Google OAuth apenas (sem senha), perfis fotógrafo/cliente, LGPD consent |
| **Eventos** | CRUD completo, publicação, capa, galeria, status de processamento |
| **Fotos** | Upload em lote, preview com watermark, preço individual, exclusão |
| **Reconhecimento Facial** | Amazon Rekognition + engine local (Rilios Face Engine), isolamento por evento |
| **Busca do Cliente** | Selfie upload → match facial → galeria pessoal de resultados |
| **Pedidos/Pagamentos** | Carrinho, PIX/Stripe, webhook, status, download pós-pagamento |
| **Painel do Fotógrafo** | Stats, eventos, pedidos recentes, toggle facial recognition |
| **Privacidade/LGPD** | Exportação de dados, exclusão biométrica, consentimento, anonimização |

---

## Stack Tecnológica

### Backend
- **Django 5.0** — framework principal
- **PostgreSQL** — banco de dados produção
- **Redis** — cache + Celery broker
- **Celery** — tasks assíncronas (preview, indexação facial, emails)
- **Amazon Rekognition** — provider cloud de reconhecimento facial
- **Rilios Face Engine** — adapter local (ONNX/ArcFace) para privacidade total

### Frontend
- **HTMX 2.0** — interatividade server-driven (sem SPA)
- **Bootstrap 5.3** — componentes base + design system customizado
- **CSS Custom Properties** — tokens de design (`--gw-*`)
- **Vanilla JS (motion.js)** — scroll animations, view transitions, micro-interactions

### Qualidade & Segurança
- **pytest** — 72 testes unitários/integração (security remediation P0-P5)
- **Playwright** — 16 testes funcionais/segurança (CSP, XSS, clickjacking, OAuth)
- **CSP rigoroso** — nonces, hashes, relatórios
- **Rate limiting** — django-ratelimit em auth/sensíveis
- **Headers seguros** — HSTS, X-Frame-Options, Permissions-Policy

### Motion/UX (Fases 1-3 implementadas)
- IntersectionObserver scroll animations (fade, slide, scale, parallax)
- View Transitions API para navegação SPA-like
- Staggered entrance grids (event cards, photo cards)
- Magnetic hover, image/text reveal, counter animations
- HTMX swap animations, toast notifications, skeleton loading
- `prefers-reduced-motion` total compliance

---

## Estrutura do Projeto

```
rilhos/
├── config/                 # Settings Django (base, test, prod)
├── accounts/               # Users, roles, OAuth, privacy
├── events/                 # Eventos, publicação, cover images
├── photos/                 # Upload, preview, watermark, price, delete
├── recognition/            # Facial recognition (adapter pattern)
│   ├── providers/          # AWS Rekognition + Local engine
│   └── core/               # Tipos, embeddings, vector store
├── orders/                 # Carrinho, checkout, pagamentos
├── payments/               # PIX, Stripe, webhooks
├── earnings/               # Repasse fotógrafo, relatórios
├── privacy/                # LGPD: export, delete, consent
├── templates/              # Base + app templates (blocks: breadcrumb, content)
├── static/
│   ├── css/                # variables.css, main.css (design system)
│   └── js/                 # motion.js (toda lógica de animação)
├── tests/                  # pytest + security fixtures
├── test_security.py        # Playwright security/functional tests
└── manage.py
```

---

## Início Rápido (Desenvolvimento)

### Pré-requisitos
- Python 3.12+
- Node.js 18+ (para ferramentas de build se necessário)
- Redis (opcional em dev — usa DummyCache)
- PostgreSQL (opcional em dev — usa SQLite)

### Setup

```bash
# Clone
git clone <repo-url>
cd rilhos

# Virtualenv
python -m venv .venv
source .venv/bin/activate

# Dependências
pip install -r requirements.txt
pip install -r requirements-dev.txt  # pytest, playwright, etc

# Variáveis de ambiente (dev)
cp .env.example .env
# Edite .env com suas chaves (Google OAuth, etc)

# Banco de dados (SQLite para dev)
DJANGO_SETTINGS_MODULE=config.settings_test python manage.py migrate

# Superuser (admin Django)
DJANGO_SETTINGS_MODULE=config.settings_test python manage.py createsuperuser

# Static files
DJANGO_SETTINGS_MODULE=config.settings_test python manage.py collectstatic --noinput

# Rodar servidor
DJANGO_SETTINGS_MODULE=config.settings_test python manage.py runserver
```

Acesse: `http://localhost:8000`

### Credenciais de Teste (seed)
```
Email: test@saude.local
Senha: test1234
```
> Nota: autenticação real é apenas Google OAuth. O usuário acima existe apenas para testes locais com `settings_test`.

---

## Testes

### Pytest (Unitários + Integração)
```bash
# Todos os testes (72)
DJANGO_SETTINGS_MODULE=config.settings_test python -m pytest tests/ -v

# Por app
DJANGO_SETTINGS_MODULE=config.settings_test python -m pytest tests/test_accounts.py -v
DJANGO_SETTINGS_MODULE=config.settings_test python -m pytest tests/test_recognition_security.py -v
```

### Playwright (Funcionais + Segurança)
```bash
# Instalar browsers (uma vez)
playwright install chromium

# Rodar testes (16)
python3 test_security.py
```

### Resultados Esperados
```
✅ pytest: 72/72 passing (~5.6s)
✅ Playwright: 16/16 passing
```

---

## Variáveis de Ambiente

| Variável | Obrigatória | Descrição |
|----------|-------------|-----------|
| `SECRET_KEY` | Sim | Chave secreta Django (50+ chars) |
| `DEBUG` | Não | `True`/`False` (default: False) |
| `ALLOWED_HOSTS` | Sim (prod) | Lista separada por vírgula |
| `DATABASE_URL` | Sim (prod) | `postgres://user:pass@host:5432/db` |
| `REDIS_URL` | Sim (prod) | `redis://localhost:6379/0` |
| `GOOGLE_OAUTH_CLIENT_ID` | Sim | Google Cloud Console |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Sim | Google Cloud Console |
| `GOOGLE_OAUTH_REDIRECT_URI` | Sim | `https://dominio.com/accounts/google/login/callback/` |
| `AWS_ACCESS_KEY_ID` | Não | Para Rekognition (se usar) |
| `AWS_SECRET_ACCESS_KEY` | Não | Para Rekognition |
| `AWS_REGION` | Não | `us-east-1` |
| `EMAIL_HOST` | Não | SMTP para emails |
| `DEFAULT_FROM_EMAIL` | Não | Remetente padrão |

---

## Deploy em Produção

Veja [DEPLOY.md](DEPLOY.md) para guia completo com:
- Systemd services (Gunicorn + Celery + Beat)
- Nginx reverse proxy + SSL (Let's Encrypt)
- PostgreSQL + Redis
- Variáveis de produção
- Checklist de segurança (`manage.py check --deploy`)

**Resumo rápido:**
```bash
# 1. Configure .env.production
# 2. PostgreSQL + Redis
# 3. Migrate + collectstatic
# 4. Systemd: gunicorn, celery, celery-beat
# 5. Nginx + Certbot
# 6. Google OAuth redirect URI de produção
```

---

## Arquitetura de Reconhecimento Facial

### Adapter Pattern (Provider Agnostic)
```python
# recognition/providers/base.py
class FaceRecognitionProvider(ABC):
    @abstractmethod
    def index_faces(self, event_id, photos): ...
    @abstractmethod
    def search_faces(self, event_id, selfie_image): ...
    @abstractmethod
    def delete_faces(self, event_id, face_ids): ...
```

### Providers Implementados
| Provider | Uso | Privacidade |
|----------|-----|-------------|
| `AWSRekognitionProvider` | Produção (escala) | Dados saem do servidor |
| `LocalFaceEngineProvider` | Dev / Alta privacidade | 100% local (ONNX/ArcFace) |

### Isolamento por Evento (Segurança)
- Collection ID = `event_{event_id}` → **impossível vazar faces entre eventos**
- Testes de segurança (P0-P5): ownership verification, cascade delete, provider consistency

---

## Design System (CSS Tokens)

```css
/* static/css/variables.css -- exemplos */
:root {
  /* Cores */
  --gw-bg: #0d1117;
  --gw-bg-card: #161b22;
  --gw-border: #30363d;
  --gw-text: #e6edf3;
  --gw-text-muted: #8b949e;
  --gw-accent-amber: #d4a843;
  --gw-accent-amber-dim: rgba(212, 168, 67, 0.15);
  --gw-military-green: #3a5440;
  --gw-military-green-dark: #2d4236;

  /* Espaçamento */
  --gw-space-1: 0.25rem;  --gw-space-8: 2rem;  --gw-space-20: 5rem;

  /* Tipografia */
  --gw-text-sm: 0.875rem;  --gw-text-xl: 1.25rem;  --gw-text-5xl: 3rem;

  /* Transições */
  --gw-transition-fast: 120ms var(--gw-easing-ease-out);
  --gw-transition-base: 200ms var(--gw-easing-ease-out);
  --gw-transition-spring: 400ms var(--gw-easing-spring);

  /* Easings */
  --gw-easing-spring: cubic-bezier(0.34, 1.56, 0.64, 1);
  --gw-easing-material: cubic-bezier(0.2, 0, 0.38, 0.9);
}
```

---

## Scripts Úteis

```bash
# Formatação
black . && isort .

# Lint
ruff check .

# Type check
mypy .

# Security check
DJANGO_SETTINGS_MODULE=config.settings_prod python manage.py check --deploy

# Backup database
pg_dump -U rilhos_user rilhos_prod > backup_$(date +%F).sql
```

---

## Roadmap

- [ ] Multi-idioma (i18n PT/EN/ES)
- [ ] App mobile (React Native / Capacitor)
- [ ] API pública para integrações
- [ ] Assinatura fotógrafo (SaaS)
- [ ] IA: auto-culling, grouping similar, enhance

---

## Licença

MIT License — veja [LICENSE](LICENSE)

---

## Créditos

Desenvolvido com **GhostWire AI Workstation** — engenharia assistida por IA, foco em qualidade, autonomia e aprendizado contínuo.

**Stack escolha:** Python/Django + HTMX + Bootstrap + CSS custom properties — sem SPA, sem build step complexo, deploy simples, manutenível.

---

> **Nota:** O nome "Rilhos" é o codinome interno do projeto. A marca voltada para cliente é **GhostWire Photo**.