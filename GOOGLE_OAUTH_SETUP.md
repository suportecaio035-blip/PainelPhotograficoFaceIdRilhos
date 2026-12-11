# GhostWire Photo - Google OAuth Setup Guide

## 📋 Visão Geral
O site usa **apenas Google OAuth** para cadastro/login de clientes (sem email/senha). Fotógrafos usam login interno separado.

---

## 1️⃣ Criar Projeto no Google Cloud Console

1. Acesse: https://console.cloud.google.com/
2. Crie novo projeto ou selecione existente: **GhostWire Photo**
3. Ative a API: **Google Identity** → **OAuth 2.0**

---

## 2️⃣ Configurar Tela de Consentimento (OAuth Consent Screen)

1. Menu lateral → **APIs e serviços** → **Tela de consentimento OAuth**
2. Tipo de usuário: **Externo** (qualquer conta Google)
3. Preencha obrigatórios:
   - **Nome do app**: `GhostWire Photo`
   - **E-mail de suporte**: `seu-email@gmail.com`
   - **Domínio autorizado**: `rilhos-web.onrender.com` (produção)
   - **Domínio de desenvolvedor**: `rilhos-web.onrender.com`
4. **Escopos** → Adicionar:
   - `.../auth/userinfo.email`
   - `.../auth/userinfo.profile`
   - `openid`
5. **Usuários de teste** → Adicione seu email para testar enquanto não publicar
6. Salvar e continuar até finalizar

---

## 3️⃣ Criar Credenciais OAuth 2.0

1. Menu lateral → **APIs e serviços** → **Credenciais**
2. **+ Criar credenciais** → **ID do cliente OAuth**
3. Tipo: **Aplicativo da Web**
4. Nome: `GhostWire Photo - Web`
5. **Origens JavaScript autorizadas**:
   ```
   http://localhost:8000
   https://rilhos-web.onrender.com
   ```
6. **URIs de redirecionamento autorizados**:
   ```
   http://localhost:8000/accounts/google/login/callback/
   https://rilhos-web.onrender.com/accounts/google/login/callback/
   ```
7. **Criar** → Copie **Client ID** e **Client Secret**

---

## 4️⃣ Configurar no Django (Variáveis de Ambiente)

### Local (.env)
```bash
# /home/caio/Desktop/Projects/rilhos/.env
GOOGLE_OAUTH_CLIENT_ID=seu-client-id.apps.googleusercontent.com
GOOGLE_OAUTH_CLIENT_SECRET=GOCSPX-seu-secret-aqui
```

### Produção (Render Dashboard)
No painel do Render → **Environment** → Add:
| Key | Value |
|-----|-------|
| `GOOGLE_OAUTH_CLIENT_ID` | `seu-client-id.apps.googleusercontent.com` |
| `GOOGLE_OAUTH_CLIENT_SECRET` | `GOCSPX-seu-secret-aqui` |

---

## 5️⃣ Configurar SocialApp no Django Admin

Após deploy e migrações rodarem:

1. Acesse: `https://rilhos-web.onrender.com/admin/`
2. Login: superuser + senha **1263**
3. Menu → **Social Accounts** → **Social Applications** → **Add**
4. Preencha:
   - **Provider**: `Google`
   - **Name**: `GhostWire Photo Google`
   - **Client ID**: (cole o Client ID)
   - **Secret**: (cole o Client Secret)
   - **Sites**: Selecione `example.com` (ou seu site configurado)
5. **Save**

---

## 6️⃣ Testar Localmente

```bash
cd /home/caio/Desktop/Projects/rilhos
# Certifique-se que .env tem as credenciais
DJANGO_SETTINGS_MODULE=config.settings .venv/bin/python manage.py runserver
```

Acesse: `http://localhost:8000/accounts/login/` → deve aparecer botão **"Continuar com o Google"**

---

## 7️⃣ Testar em Produção (Render)

1. Push para main → Render faz deploy automático
2. Acesse: `https://rilhos-web.onrender.com/accounts/login/`
3. Clique em "Continuar com o Google"
4. Deve redirecionar para consentimento Google → voltar logado

---

## 🔧 Troubleshooting

| Problema | Solução |
|----------|---------|
| `redirect_uri_mismatch` | Verifique URIs no Google Console (exato, com trailing slash) |
| `access_denied` | Adicione seu email em "Usuários de teste" na tela de consentimento |
| `invalid_client` | Confira Client ID/Secret no .env e no SocialApp do Django |
| Página 500 no callback | Verifique logs: `heroku logs --tail` ou Render logs |

---

## 📝 Notas Importantes

- **Não use** `http://localhost` sem porta - use `http://localhost:8000`
- **Produção**: O site deve ser HTTPS (Render já fornece)
- **Allauth** usa namespace `socialaccount` - URLs: `/accounts/google/login/`, `/accounts/google/login/callback/`
- **Rate limiting** está ativo em produção (5 tentativas/hora por IP)

---

## ✅ Checklist Final

- [ ] Projeto Google Cloud criado
- [ ] Tela de consentimento configurada (externo + escopos)
- [ ] Credenciais OAuth criadas (Web app)
- [ ] URIs de redirect corretas (local + produção)
- [ ] Variáveis no .env local
- [ ] Variáveis no Render Dashboard
- [ ] SocialApp criado no Django Admin produção
- [ ] Testado localmente
- [ ] Testado em produção

---

*Última atualização: 2026-12-10*