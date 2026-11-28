# Segurança - GhostWire Photo

## Princípios Gerais

1. **Defense in Depth** - Múltiplas camadas de proteção
2. **Zero Trust** - Nunca confiar, sempre verificar
3. **Least Privilege** - Acesso mínimo necessário
4. **Security by Default** - Configurações seguras out-of-the-box
5. **Auditabilidade** - Log de todas as ações sensíveis

---

## Autenticação e Autorização

### Sistema de Autenticação
- **Django Auth + Allauth**: Base sólida, testada em produção
- **Email como username**: Único, case-insensitive
- **Senhas**: Argon2 (Django 5.0 default), nunca em texto plano
- **Verificação de email**: Obrigatória (`ACCOUNT_EMAIL_VERIFICATION = 'mandatory'`)
- **Rate limiting**: Login (5/min), Cadastro (3/min), Busca facial (10/min)

### Controle de Acesso (RBAC)

| Role | Permissões |
|------|------------|
| **Customer** | Próprio perfil, próprios pedidos, próprios downloads, solicitar exclusão, consentimento biométrico |
| **Photographer** | Tudo do Customer + CRUD eventos próprios, upload fotos, preços, dashboard vendas |
| **Admin** | Tudo + Django Admin, gestão usuários, métricas globais |

### Mixins de Permissão
```python
# apps/accounts/views.py
class PhotographerRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_photographer or self.request.user.is_admin

# apps/events/views.py  
class PhotographerOwnershipMixin(UserPassesTestMixin):
    def test_func(self):
        event = self.get_object()
        return self.request.user.is_admin or event.photographer == self.request.user
```

---

## Proteção de Dados Sensíveis

### Arquivos de Imagem

**Originais (PRIVADOS):**
- Armazenados em bucket S3 **privado** (`AWS_DEFAULT_ACL = private`)
- **Nunca** servidos diretamente
- Acesso apenas via **URL assinada** (1h expiração)
- Storage key aleatório (UUID), não nome original

**Prévias (PÚBLICAS/CDN):**
- Marca-d'água diagonal repetida ("GHOSTWIRE PHOTO")
- Resolução máxima 1920px
- Qualidade JPEG 85%
- Podem ser servidas via CDN para performance

### Validação de Upload
```python
# apps/photos/storage.py
def validate_image_file(file) -> Tuple[bool, str, Optional[str]]:
    # 1. Tamanho: máx 50MB
    # 2. MIME type declarado vs real (magic bytes)
    # 3. Assinaturas verificadas: JPEG, PNG, WebP, HEIC
    # 4. Extensão ignorada - confia no conteúdo
```

### Dados Biométricos (LGPD Art. 5º, II)
- **Classificação**: Dados pessoais sensíveis
- **Base legal**: Consentimento específico (Art. 7º, I)
- **Finalidade única**: Busca facial no evento consentido
- **Não reutilização**: Collection separada por evento
- **Retenção**: Selfie 7 dias, vetores 365 dias (configurável)
- **Exclusão**: Automática + sob demanda (LGPD Art. 18, VI)
- **Transparência**: Aviso claro antes da selfie

---

## Segurança de Pagamentos

### Mercado Pago Integration
- **Server-side only**: Criação de preferência, validação de webhook
- **Nunca confiar no frontend**: Valores calculados no backend
- **Webhook validation**: HMAC-SHA256 com `MERCADO_PAGO_WEBHOOK_SECRET`
- **Idempotência**: Log `PaymentWebhook` evita processamento duplicado

```python
# apps/payments/services.py
def validate_webhook_signature(self, payload: bytes, signature: str) -> bool:
    expected = hmac.new(
        self.webhook_secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature.replace('sha256=', ''))
```

### Fluxo Seguro
```
1. Checkout → Order(status=PENDING_PAYMENT) + Celery create_preference
2. Redirect Mercado Pago (sandbox/prod)
3. User paga → MP POST /webhook/
4. Validate signature → Idempotency check → Update Payment + Order
5. Order.status=PAID → Downloads liberados
6. Frontend NÃO libera download - apenas backend após webhook confirmado
```

---

## Downloads Seguros

### Token de Download
- **One-time use**: `DownloadToken` consumido no primeiro acesso
- **Expiração**: 1 hora (`TOKEN_EXPIRY_HOURS = 1`)
- **Vinculado a OrderItem**: Verifica `order.can_download` e `item.can_download()`
- **Ownership check**: `order.customer == request.user`

### URL Assinada (S3)
```python
# apps/photos/models.py
def get_signed_download_url(self, expiry=3600):
    # S3Boto3Storage.url() gera signed URL se AWS_QUERYSTRING_AUTH=True
    return self.original_file.url
```

**Fluxo:**
```
GET /payments/download/<item_pk>/
    → DownloadService.generate_download_token() → token único
    → Redirect /payments/download/token/<token>/
    → DownloadService.validate_and_consume_token()
    → photo.get_signed_download_url(3600) → S3 signed URL
    → Redirect 302 para S3 (browser baixa direto)
    → DownloadLog criado
```

---

## Headers de Segurança (Produção)

```python
# config/settings.py (when DEBUG=False)
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000        # 1 ano
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_BROWSER_XSS_FILTER = True
X_FRAME_OPTIONS = 'DENY'

CSP_DEFAULT_SRC = ("'self'",)
CSP_STYLE_SRC = ("'self'", "'unsafe-inline'", "cdn.jsdelivr.net")
CSP_SCRIPT_SRC = ("'self'", "cdn.jsdelivr.net", "unpkg.com")
CSP_IMG_SRC = ("'self'", "data:", "blob:", "*.r2.cloudflarestorage.com")
CSP_FONT_SRC = ("'self'", "cdn.jsdelivr.net")
CSP_CONNECT_SRC = ("'self'", "api.mercadopago.com")
```

---

## Rate Limiting

```python
# config/settings.py
RATELIMIT_LOGIN = '5/m'
RATELIMIT_REGISTER = '3/m'
RATELIMIT_FACE_SEARCH = '10/m'
RATELIMIT_UPLOAD = '20/m'

# Uso em views
@ratelimit(key='ip', rate='10/m', method='POST')
def face_search_view(request):
    ...
```

---

## Validação de Entrada

### Forms/Models
- `ModelForm` com validação automática
- `clean_<field>()` para regras customizadas
- `UniqueConstraint` no banco

### APIs/JSON
```python
# Validação manual para endpoints JSON
data = json.loads(request.body)
# Validar campos obrigatórios, tipos, ranges
```

### Upload
- Validação MIME real (magic bytes)
- Limite de tamanho (50MB)
- Sanitização de filename (UUID storage key)

---

## Auditoria e Logs

### AuditLog (privacy_auditlog)
Registra automaticamente:
- Login/Logout
- Consentimento biométrico (concedido/retirado)
- Busca facial realizada
- Feedback de correspondência
- Upload/Exclusão de fotos
- Criação de pedido
- Pagamento aprovado/recusado
- Download iniciado/concluído
- Solicitação LGPD
- Exclusão de dados

```python
# apps/privacy/models.py
class AuditLog(models.Model):
    action = models.CharField(choices=Action.choices)
    user = FK(User, SET_NULL)
    ip, user_agent, metadata(JSON)
```

### DownloadLog
Rastreia cada download de arquivo original:
- Usuário, OrderItem, Token, IP, User-Agent, Timestamp

---

## LGPD / Privacidade

### Base Legal por Finalidade

| Finalidade | Dados | Base Legal (LGPD Art. 7º) |
|------------|-------|---------------------------|
| Conta/Autenticação | Cadastrais | V - Execução de contrato |
| Segurança | Cadastrais, Logs | IX - Interesse legítimo |
| Indexação facial | Biométricos | **I - Consentimento específico** |
| Busca facial | Biométricos | **I - Consentimento específico** |
| Pagamentos | Financeiros | V - Execução de contrato |
| Entrega fotos | Fotos, Cadastrais | V - Execução de contrato |
| Obrigações legais | Conforme necessário | II - Obrigação legal |

### Direitos do Titular (Art. 18)
Implementados via `privacy:data_request`:
- ✅ Confirmação e acesso
- ✅ Correção
- ✅ Anonimização/Bloqueio/Eliminação
- ✅ Portabilidade (JSON export)
- ✅ Eliminação (exceto obrigação legal)
- ✅ Informação compartilhamento
- ✅ Revogação consentimento (biométricos)
- ✅ Oposição (interesse legítimo)

### Retenção

| Dado | Prazo | Ação |
|------|-------|------|
| Conta | Enquanto ativa | Exclusão sob solicitação |
| Selfie | 7 dias pós-processamento | Auto-delete (Celery beat) |
| Vetores faciais | 365 dias sem uso | Auto-delete (Celery beat) |
| Fotos originais | Conforme contrato fotógrafo | Gestão do fotógrafo |
| Pagamentos | 5 anos (fiscal) | Arquivamento |
| Auditoria | 1 ano | Auto-delete |

---

## Checklist de Segurança (Pré-Produção)

- [ ] `DEBUG=False`
- [ ] `SECRET_KEY` forte, única, rotacionada
- [ ] `ALLOWED_HOSTS` restrito
- [ ] HTTPS/TLS 1.3 (Nginx + Certbot)
- [ ] `SECURE_SSL_REDIRECT=True`
- [ ] HSTS configurado
- [ ] Cookies `Secure` + `HttpOnly`
- [ ] CSP configurado (report-only → enforce)
- [ ] Rate limiting ativo
- [ ] Webhook secrets configurados
- [ ] S3 bucket privado + versionamento
- [ ] PostgreSQL: SSL, backup, usuário restrito
- [ ] Redis: AUTH, TLS
- [ ] Email transacional (DKIM, SPF, DMARC)
- [ ] Monitoramento (Sentry, logs centralizados)
- [ ] Testes de penetração / OWASP ZAP
- [ ] Documentação de incidente (runbook)

---

## Resposta a Incidentes

1. **Detecção**: Alertas (Sentry, logs, monitoramento)
2. **Contenção**: Revogar tokens, desabilitar endpoints, rotação de secrets
3. **Investigação**: Logs de auditoria, timeline
4. **Notificação**: DPO, autoridades (se vazamento dados pessoais), usuários afetados
5. **Recuperação**: Restore backup, patch vulnerabilidade
6. **Lições aprendidas**: Post-mortem, melhorias

**Contato DPO**: `dpo@ghostwire.photo`

---

*Documentação de segurança - revisar a cada release*
