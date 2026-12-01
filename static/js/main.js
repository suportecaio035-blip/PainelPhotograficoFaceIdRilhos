/**
 * GhostWire Photo - Main JavaScript
 * =================================
 * Funcionalidades globais, utilitários e integração HTMX.
 */

// ============================================================================
// CONFIGURAÇÃO GLOBAL
// ============================================================================
const GW = {
    config: {
        csrfToken: document.querySelector('[name=csrfmiddlewaretoken]')?.value || '',
        siteUrl: '{{ SITE_URL }}' || window.location.origin,
    },
    
    // Utilitários
    utils: {
        // Formatar moeda BRL
        formatCurrency: (value) => {
            return new Intl.NumberFormat('pt-BR', {
                style: 'currency',
                currency: 'BRL',
            }).format(value / 100); // Assumindo centavos
        },
        
        // Formatar data
        formatDate: (dateString, options = {}) => {
            const defaultOptions = {
                day: '2-digit',
                month: '2-digit',
                year: 'numeric',
                ...options,
            };
            return new Date(dateString).toLocaleDateString('pt-BR', defaultOptions);
        },
        
        // Debounce
        debounce: (fn, delay) => {
            let timeoutId;
            return (...args) => {
                clearTimeout(timeoutId);
                timeoutId = setTimeout(() => fn(...args), delay);
            };
        },
        
        // Throttle
        throttle: (fn, limit) => {
            let inThrottle;
            return (...args) => {
                if (!inThrottle) {
                    fn(...args);
                    inThrottle = true;
                    setTimeout(() => inThrottle = false, limit);
                }
            };
        },
        
        // Gerar ID único simples
        generateId: () => Math.random().toString(36).substring(2, 15),
        
        // Validar arquivo de imagem
        validateImageFile: (file) => {
            const allowedTypes = ['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif'];
            const maxSize = 50 * 1024 * 1024; // 50MB
            
            if (!allowedTypes.includes(file.type)) {
                return { valid: false, error: 'Formato não suportado. Use JPG, PNG, WebP ou HEIC.' };
            }
            if (file.size > maxSize) {
                return { valid: false, error: 'Arquivo muito grande. Máximo 50MB.' };
            }
            return { valid: true };
        },
    },
    
    // Notificações Toast
    toast: {
        container: null,
        
        init() {
            if (!this.container) {
                this.container = document.createElement('div');
                this.container.className = 'toast-container position-fixed bottom-0 end-0 p-3';
                this.container.style.zIndex = '9999';
                document.body.appendChild(this.container);
            }
        },
        
        show(message, type = 'info', title = null) {
            this.init();
            
            const icons = {
                success: 'bi-check-circle-fill',
                danger: 'bi-x-circle-fill',
                warning: 'bi-exclamation-triangle-fill',
                info: 'bi-info-circle-fill',
            };
            
            const bgClass = {
                success: 'bg-success',
                danger: 'bg-danger',
                warning: 'bg-warning',
                info: 'bg-info',
            };
            
            const toastEl = document.createElement('div');
            toastEl.className = `toast ${bgClass[type]} text-white`;
            toastEl.setAttribute('role', 'alert');
            toastEl.setAttribute('aria-live', 'assertive');
            toastEl.setAttribute('aria-atomic', 'true');
            
            toastEl.innerHTML = `
                <div class="toast-header ${bgClass[type]} text-white border-0">
                    ${title ? `<strong class="me-auto">${title}</strong>` : ''}
                    <button type="button" class="btn-close btn-close-white me-2" data-bs-dismiss="toast"></button>
                </div>
                <div class="toast-body">${message}</div>
            `;
            
            this.container.appendChild(toastEl);
            const toast = new bootstrap.Toast(toastEl, { delay: 5000 });
            toast.show();
            
            toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
        },
        
        success(msg, title) { this.show(msg, 'success', title || 'Sucesso'); },
        error(msg, title) { this.show(msg, 'danger', title || 'Erro'); },
        warning(msg, title) { this.show(msg, 'warning', title || 'Atenção'); },
        info(msg, title) { this.show(msg, 'info', title || 'Informação'); },
    },
    
    // Loading states
    loading: {
        show(element) {
            if (typeof element === 'string') element = document.querySelector(element);
            if (!element) return;

            // Preserva altura original
            const originalHeight = element.offsetHeight;
            element.style.minHeight = originalHeight + 'px';

            element.dataset.originalContent = element.innerHTML;
            element.innerHTML = `
                <span class="d-flex justify-content-center align-items-center">
                    <span class="spinner-border spinner-border-sm text-warning me-2" role="status" aria-hidden="true"></span>
                    <span>Entrando...</span>
                </span>
            `;
            element.disabled = true;
        },

        hide(element) {
            if (typeof element === 'string') element = document.querySelector(element);
            if (!element) return;

            if (element.dataset.originalContent) {
                element.innerHTML = element.dataset.originalContent;
                delete element.dataset.originalContent;
            }
            element.disabled = false;
            element.style.minHeight = '';
        },
    },
    
    // Confirmações
    confirm: {
        show(message, title = 'Confirmar', confirmText = 'Confirmar', cancelText = 'Cancelar', variant = 'warning') {
            return new Promise((resolve) => {
                // Remove modal anterior se existir
                const existing = document.getElementById('gw-confirm-modal');
                if (existing) existing.remove();
                
                const modalEl = document.createElement('div');
                modalEl.id = 'gw-confirm-modal';
                modalEl.className = 'modal fade';
                modalEl.innerHTML = `
                    <div class="modal-dialog modal-dialog-centered">
                        <div class="modal-content">
                            <div class="modal-header">
                                <h5 class="modal-title">${title}</h5>
                                <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal"></button>
                            </div>
                            <div class="modal-body">${message}</div>
                            <div class="modal-footer">
                                <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">${cancelText}</button>
                                <button type="button" class="btn btn-${variant}" id="gw-confirm-btn">${confirmText}</button>
                            </div>
                        </div>
                    </div>
                `;
                
                document.body.appendChild(modalEl);
                const modal = new bootstrap.Modal(modalEl);
                
                modalEl.querySelector('#gw-confirm-btn').addEventListener('click', () => {
                    modal.hide();
                    resolve(true);
                });
                
                modalEl.addEventListener('hidden.bs.modal', () => {
                    modalEl.remove();
                    resolve(false);
                });
                
                modal.show();
            });
        },
    },
    
    // API helpers
    api: {
        async request(url, options = {}) {
            const defaultOptions = {
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': GW.config.csrfToken,
                    'X-Requested-With': 'XMLHttpRequest',
                },
                credentials: 'same-origin',
            };
            
            const mergedOptions = {
                ...defaultOptions,
                ...options,
                headers: {
                    ...defaultOptions.headers,
                    ...options.headers,
                },
            };
            
            try {
                const response = await fetch(url, mergedOptions);
                
                if (response.status === 403) {
                    // Token CSRF pode ter expirado, recarregar página
                    window.location.reload();
                    return;
                }
                
                const contentType = response.headers.get('content-type');
                if (contentType && contentType.includes('application/json')) {
                    return await response.json();
                }
                
                return await response.text();
            } catch (error) {
                console.error('API Error:', error);
                throw error;
            }
        },
        
        get(url) { return this.request(url, { method: 'GET' }); },
        post(url, data) { return this.request(url, { method: 'POST', body: JSON.stringify(data) }); },
        put(url, data) { return this.request(url, { method: 'PUT', body: JSON.stringify(data) }); },
        patch(url, data) { return this.request(url, { method: 'PATCH', body: JSON.stringify(data) }); },
        delete(url) { return this.request(url, { method: 'DELETE' }); },
    },
    
    // File upload com progress
    upload: {
        async uploadFiles(files, url, onProgress) {
            const formData = new FormData();
            files.forEach(file => formData.append('files', file));
            
            return new Promise((resolve, reject) => {
                const xhr = new XMLHttpRequest();
                
                xhr.upload.addEventListener('progress', (e) => {
                    if (e.lengthComputable && onProgress) {
                        onProgress((e.loaded / e.total) * 100);
                    }
                });
                
                xhr.addEventListener('load', () => {
                    if (xhr.status >= 200 && xhr.status < 300) {
                        try {
                            resolve(JSON.parse(xhr.responseText));
                        } catch {
                            resolve(xhr.responseText);
                        }
                    } else {
                        reject(new Error(`Upload falhou: ${xhr.status}`));
                    }
                });
                
                xhr.addEventListener('error', () => reject(new Error('Erro de rede no upload')));
                xhr.addEventListener('abort', () => reject(new Error('Upload cancelado')));
                
                xhr.open('POST', url);
                xhr.setRequestHeader('X-CSRFToken', GW.config.csrfToken);
                xhr.send(formData);
            });
        },
    },
};

// ============================================================================
// INICIALIZAÇÃO
// ============================================================================
document.addEventListener('DOMContentLoaded', () => {
    // Inicializar tooltips
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(el => new bootstrap.Tooltip(el));
    
    // Inicializar popovers
    const popoverTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="popover"]'));
    popoverTriggerList.map(el => new bootstrap.Popover(el));
    
    // Auto-dismiss alerts após 5 segundos
    document.querySelectorAll('.alert:not(.alert-permanent)').forEach(alert => {
        setTimeout(() => {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
            bsAlert.close();
        }, 5000);
    });
    
    // Confirmação para links/data-confirm
    document.addEventListener('click', async (e) => {
        const link = e.target.closest('[data-confirm]');
        if (!link) return;
        
        e.preventDefault();
        const message = link.dataset.confirm;
        const title = link.dataset.confirmTitle || 'Confirmar';
        const confirmed = await GW.confirm.show(message, title);
        
        if (confirmed) {
            if (link.tagName === 'A') {
                window.location.href = link.href;
            } else if (link.tagName === 'BUTTON' && link.form) {
                link.form.submit();
            }
        }
    });
    
    // HTMX event listeners globais
    document.body.addEventListener('htmx:beforeRequest', (e) => {
        const target = e.detail.target;
        if (target.classList.contains('btn')) {
            GW.loading.show(target);
        }
    });
    
    document.body.addEventListener('htmx:afterRequest', (e) => {
        const target = e.detail.target;
        if (target.classList.contains('btn')) {
            GW.loading.hide(target);
        }
    });
    
    document.body.addEventListener('htmx:responseError', (e) => {
        GW.toast.error('Ocorreu um erro. Tente novamente.');
    });
    
    // Prevenção de duplo submit
    document.addEventListener('submit', (e) => {
        const form = e.target;
        if (form.dataset.submitted) {
            e.preventDefault();
            return false;
        }
        form.dataset.submitted = 'true';
        const submitBtn = form.querySelector('[type="submit"]');
        if (submitBtn) GW.loading.show(submitBtn);
    });
    
    console.log('GhostWire Photo initialized');
});

// ============================================================================
// EXPORTS GLOBAIS
// ============================================================================
window.GW = GW;
