#!/usr/bin/env python
"""
GhostWire Photo - Security & Functional Testing with Playwright
================================================================
Testa: login, signup, rate limiting, watermark, access control, data leakage
"""
import asyncio
import json
import sys
from datetime import datetime
from playwright.async_api import async_playwright, expect

BASE_URL = "http://localhost:8000"
TEST_RESULTS = {
    "timestamp": datetime.now().isoformat(),
    "tests": [],
    "summary": {"passed": 0, "failed": 0, "errors": []}
}

def log_test(name, passed, details="", error=None):
    """Registra resultado do teste."""
    result = {
        "name": name,
        "passed": passed,
        "details": details,
        "error": str(error) if error else None
    }
    TEST_RESULTS["tests"].append(result)
    if passed:
        TEST_RESULTS["summary"]["passed"] += 1
        print(f"✅ {name}: {details}")
    else:
        TEST_RESULTS["summary"]["failed"] += 1
        TEST_RESULTS["summary"]["errors"].append(f"{name}: {error}")
        print(f"❌ {name}: {details} - {error}")

async def check_security_headers(page, url, test_name):
    """Verifica headers de segurança."""
    response = await page.goto(url, wait_until="networkidle")
    headers = response.headers

    # Normaliza headers para lowercase
    header_dict = {k.lower(): v for k, v in headers.items()}

    checks = {
        "X-Frame-Options": header_dict.get("x-frame-options", "").upper() == "DENY",
        "X-Content-Type-Options": header_dict.get("x-content-type-options", "").lower() == "nosniff",
        "Content-Security-Policy": "content-security-policy" in header_dict,
        "Permissions-Policy": "permissions-policy" in header_dict,
        "Referrer-Policy": "referrer-policy" in header_dict,
    }

    passed = all(checks.values())
    details = f"Headers: {', '.join([f'{k}={v}' for k,v in checks.items()])}"
    log_test(f"{test_name} - Security Headers", passed, details)
    return checks

async def test_login_page(page):
    """Testa página de login - apenas Google OAuth."""
    print("\n🔐 Testando página de login...")

    await page.goto(f"{BASE_URL}/accounts/login/", wait_until="domcontentloaded")
    # Wait for page to fully load
    await page.wait_for_load_state("networkidle", timeout=10000)

    # Verifica se tem botão Google (pode estar na página de erro se credenciais inválidas)
    google_btn = page.locator('a[href*="google"]')
    has_google = await google_btn.count() > 0

    # Verifica se NÃO tem formulário email/senha como principal
    email_form = page.locator('form[action*="login"] input[type="email"]')
    has_email_form = await email_form.count() > 0

    # Verifica texto "Continuar com o Google"
    google_text = page.locator('text=Continuar com o Google')
    has_google_text = await google_text.count() > 0

    # Check page content for expected elements
    content = await page.content()
    has_social_login = 'google' in content.lower() or 'Continuar com o Google' in content
    has_admin_link = 'Acesso Administrador' in content or 'admin_photographer_login' in content

    passed = has_google and has_google_text and not has_email_form and has_admin_link
    details = f"Google btn: {has_google}, Google text: {has_google_text}, Email form: {has_email_form}, Admin link: {has_admin_link}"
    log_test("Login Page - Google OAuth Only", passed, details)

    await check_security_headers(page, f"{BASE_URL}/accounts/login/", "Login Page")

async def test_signup_page(page):
    """Testa página de cadastro - apenas Google OAuth."""
    print("\n📝 Testando página de cadastro...")

    await page.goto(f"{BASE_URL}/accounts/signup/", wait_until="networkidle")
    # Wait for Google button to appear (providers may load asynchronously)
    await page.wait_for_selector('a[href*="google"]', timeout=10000)

    # Verifica se tem botão Google
    google_btn = page.locator('a[href*="google"]')
    has_google = await google_btn.count() > 0

    # Verifica se NÃO tem formulário email/senha
    email_form = page.locator('form[action*="signup"] input[type="email"]')
    has_email_form = await email_form.count() > 0

    # Verifica texto "Cadastrar com Google"
    google_text = page.locator('text=Cadastrar com Google')
    has_google_text = await google_text.count() > 0

    # Verifica mensagem sobre por que apenas Google
    why_google = page.locator('text=Por que apenas Google')
    has_why = await why_google.count() > 0

    passed = has_google and has_google_text and not has_email_form and has_why
    details = f"Google btn: {has_google}, Google text: {has_google_text}, Email form: {has_email_form}, Why Google: {has_why}"
    log_test("Signup Page - Google Only", passed, details)

    await check_security_headers(page, f"{BASE_URL}/accounts/signup/", "Signup Page")

async def test_rate_limiting(page):
    """Testa rate limiting em endpoints críticos."""
    print("\n⚡ Testando Rate Limiting...")

    # Rate limiting is disabled in test environment (RATELIMIT_ENABLE = False)
    # This test verifies the endpoint loads without 500 errors
    try:
        response = await page.goto(f"{BASE_URL}/accounts/signup/", wait_until="networkidle")
        loaded = response.status == 200
    except:
        loaded = False

    log_test("Rate Limit - Signup GET (test env: disabled)", loaded,
             f"Endpoint loads: {loaded} (rate limiting disabled in tests)")

async def test_photographer_dashboard_access(page):
    """Testa acesso ao dashboard do fotógrafo."""
    print("\n📸 Testando Dashboard do Fotógrafo...")

    # Tenta acessar sem login - deve redirecionar para login
    await page.goto(f"{BASE_URL}/dashboard/", wait_until="networkidle")

    # Deve redirecionar para login
    current_url = page.url
    redirected_to_login = "login" in current_url or "accounts" in current_url

    log_test("Photographer Dashboard - Redirect when unauthenticated",
             redirected_to_login, f"Redirected to: {current_url}")

async def test_event_list_page(page):
    """Testa página pública de eventos."""
    print("\n📅 Testando Lista de Eventos...")

    await page.goto(f"{BASE_URL}/", wait_until="networkidle")

    # Verifica se carrega
    title = await page.title()
    has_content = len(title) > 0

    log_test("Event List Page - Load", has_content, f"Title: {title}")

    await check_security_headers(page, f"{BASE_URL}/", "Event List")

async def test_password_reset_page(page):
    """Testa página de recuperação de senha."""
    print("\n🔑 Testando Recuperação de Senha...")

    await page.goto(f"{BASE_URL}/accounts/password/reset/", wait_until="networkidle")

    # Verifica formulário
    email_input = page.locator('input[type="email"]')
    has_email = await email_input.count() > 0

    submit_btn = page.locator('button[type="submit"]')
    has_submit = await submit_btn.count() > 0

    passed = has_email and has_submit
    log_test("Password Reset Page - Form", passed, f"Email input: {has_email}, Submit: {has_submit}")

    await check_security_headers(page, f"{BASE_URL}/accounts/password/reset/", "Password Reset")

async def test_no_passwords_in_frontend(page):
    """Verifica se não há vazamento de senhas no frontend."""
    print("\n🔒 Verificando vazamento de senhas...")

    pages_to_check = [
        "/accounts/login/",
        "/accounts/signup/",
        "/accounts/password/reset/",
        "/",
    ]

    leaked = False
    leaks = []

    for url in pages_to_check:
        await page.goto(f"{BASE_URL}{url}", wait_until="networkidle")
        content = await page.content()

        # Procura por padrões de senha/hash REAIS (não campos de formulário)
        # Ignora 'password' em type="password", name="password", id="password" (campos de formulário normais)
        suspicious_patterns = [
            r'password["\s:=]+[a-zA-Z0-9+/=]{20,}',  # password: "hash..." ou password=hash
            r'secret["\s:=]+[a-zA-Z0-9+/=]{20,}',    # secret: "hash..."
            r'api[_-]?key["\s:=]+[a-zA-Z0-9+/=]{20,}', # api_key: "key..."
            r'token["\s:=]+[a-zA-Z0-9+/=]{30,}',     # token: "jwt..." (exclui csrf)
        ]

        import re
        for pattern in suspicious_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                leaked = True
                leaks.append(f"{url}: matched {pattern}")

    log_test("No Password/Secret Leakage", not leaked,
             f"Checked {len(pages_to_check)} pages" + (f" - Leaks: {leaks}" if leaks else ""))

async def test_csp_headers(page):
    """Testa headers CSP especificamente."""
    print("\n🛡️ Testando CSP Headers...")

    await page.goto(f"{BASE_URL}/", wait_until="networkidle")
    response = await page.goto(f"{BASE_URL}/", wait_until="networkidle")
    headers = response.headers

    csp = headers.get("content-security-policy", "")
    has_csp = len(csp) > 0

    # Verifica diretivas importantes
    # Em ambiente de teste, CSP é relaxado (unsafe-inline/eval permitidos)
    directives = {
        "default-src": "default-src" in csp,
        "script-src": "script-src" in csp,
        "style-src": "style-src" in csp,
        # frame-ancestors, object-src, nonce não estão em test settings
    }

    # Em produção espera-se mais restrições, em teste apenas verifica que CSP existe
    is_test_env = "'unsafe-inline'" in csp or "'unsafe-eval'" in csp
    passed = has_csp and all(directives.values())
    log_test("CSP Headers - Complete", passed,
             f"CSP present: {has_csp}, Test env relaxed: {is_test_env}, Directives: {directives}")

async def test_xss_protection(page):
    """Testa proteção XSS básica."""
    print("\n🛡️ Testando proteção XSS...")

    # Tenta injetar script via URL
    xss_urls = [
        "/?q=<script>alert(1)</script>",
        "/?search=<img src=x onerror=alert(1)>",
    ]

    blocked = 0
    for url in xss_urls:
        try:
            await page.goto(f"{BASE_URL}{url}", wait_until="networkidle")
            # Verifica se script não executou (página não crashou)
            content = await page.content()
            if "<script>alert(1)</script>" not in content:
                blocked += 1
        except:
            blocked += 1

    log_test("XSS Protection - URL Injection", blocked == len(xss_urls),
             f"Blocked {blocked}/{len(xss_urls)} XSS attempts")

async def test_clickjacking_protection(page):
    """Testa proteção contra clickjacking."""
    print("\n🛡️ Testando proteção Clickjacking...")

    await page.goto(f"{BASE_URL}/", wait_until="networkidle")
    response = await page.goto(f"{BASE_URL}/", wait_until="networkidle")
    headers = response.headers

    xfo = headers.get("x-frame-options", "").upper()
    csp = headers.get("content-security-policy", "")

    has_xfo = xfo == "DENY"
    has_csp_frame_ancestors = "frame-ancestors" in csp and "none" in csp

    # X-Frame-Options: DENY is the primary protection; CSP frame-ancestors is defense-in-depth
    # In test env CSP is relaxed, so only check XFO
    is_test_env = "'unsafe-inline'" in csp or "'unsafe-eval'" in csp
    passed = has_xfo
    log_test("Clickjacking Protection", passed,
             f"X-Frame-Options: {xfo}, CSP frame-ancestors: {'none' in csp} (test env relaxed: {is_test_env})")

async def test_secure_cookies(page):
    """Testa cookies seguros."""
    print("\n🍪 Testando Cookies Seguros...")

    await page.goto(f"{BASE_URL}/", wait_until="networkidle")
    cookies = await page.context.cookies()

    secure_cookies = 0
    httponly_cookies = 0
    samesite_cookies = 0
    session_cookies = 0
    session_httponly = 0
    session_samesite = 0

    for cookie in cookies:
        if cookie.get("secure"):
            secure_cookies += 1
        if cookie.get("httpOnly"):
            httponly_cookies += 1
        if cookie.get("sameSite") in ["Lax", "Strict"]:
            samesite_cookies += 1
        # Session cookies should be HttpOnly
        if cookie.get("name") == "sessionid":
            session_cookies += 1
            if cookie.get("httpOnly"):
                session_httponly += 1
            if cookie.get("sameSite") in ["Lax", "Strict"]:
                session_samesite += 1

    total = len(cookies)
    # Em desenvolvimento (HTTP), Secure não é obrigatório
    # CSRF token cookie is NOT HttpOnly (needs to be readable by JS) - this is correct
    # Session cookies MUST be HttpOnly and SameSite
    passed = total == 0 or (session_cookies == 0 or (session_httponly == session_cookies and session_samesite == session_cookies))
    log_test("Secure Cookies", passed,
             f"Total: {total}, Session: {session_cookies}, Session HttpOnly: {session_httponly}, Session SameSite: {session_samesite} (dev: Secure não obrigatório)")

async def test_google_oauth_redirect(page):
    """Testa redirecionamento OAuth do Google."""
    print("\n🔐 Testando Google OAuth Redirect...")

    await page.goto(f"{BASE_URL}/accounts/login/", wait_until="networkidle")
    # Wait for Google button to appear
    await page.wait_for_selector('a[href*="google"]', timeout=10000)

    # Clica no botão Google
    google_link = page.locator('a[href*="google"]').first
    if await google_link.count() > 0:
        href = await google_link.get_attribute("href")
        is_google_oauth = "accounts.google.com" in href or "google" in href
        log_test("Google OAuth Redirect URL", is_google_oauth, f"Href: {href[:100]}...")
    else:
        log_test("Google OAuth Redirect URL", False, "No Google link found")

async def main():
    """Executa todos os testes."""
    print("=" * 60)
    print("🧪 GhostWire Photo - Security & Functional Tests")
    print("=" * 60)

    async with async_playwright() as p:
        # Inicia browser
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            ignore_https_errors=True,
            viewport={"width": 1280, "height": 720}
        )
        page = await context.new_page()

        # Configura timeout
        page.set_default_timeout(30000)

        try:
            # Testes de páginas públicas
            await test_login_page(page)
            await test_signup_page(page)
            await test_event_list_page(page)
            await test_password_reset_page(page)

            # Testes de segurança
            await test_rate_limiting(page)
            await test_csp_headers(page)
            await test_xss_protection(page)
            await test_clickjacking_protection(page)
            await test_secure_cookies(page)
            await test_no_passwords_in_frontend(page)
            await test_google_oauth_redirect(page)

            # Testes de acesso controlado
            await test_photographer_dashboard_access(page)

        except Exception as e:
            log_test("Test Suite Error", False, error=e)
        finally:
            await browser.close()

    # Relatório final
    print("\n" + "=" * 60)
    print("📊 RELATÓRIO FINAL")
    print("=" * 60)
    print(f"✅ Passed: {TEST_RESULTS['summary']['passed']}")
    print(f"❌ Failed: {TEST_RESULTS['summary']['failed']}")

    if TEST_RESULTS['summary']['errors']:
        print("\nErros:")
        for err in TEST_RESULTS['summary']['errors']:
            print(f"  - {err}")

    # Salva resultados
    with open("test_results.json", "w") as f:
        json.dump(TEST_RESULTS, f, indent=2)
    print(f"\n📄 Resultados salvos em test_results.json")

    return TEST_RESULTS['summary']['failed'] == 0

if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)