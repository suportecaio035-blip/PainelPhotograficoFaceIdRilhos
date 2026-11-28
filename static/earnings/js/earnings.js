/**
 * GhostWire Earnings - JavaScript Specifico
 * Funcionalidades interativas do dashboard de ganhos
 */

(function() {
    'use strict';

    // ==========================================================================
    // Utilitários
    // ==========================================================================
    const $ = (selector, context = document) => context.querySelector(selector);
    const $$ = (selector, context = document) => [...context.querySelectorAll(selector)];

    const formatCurrency = (value) => {
        return new Intl.NumberFormat('pt-BR', {
            style: 'currency',
            currency: 'BRL'
        }).format(value);
    };

    const formatNumber = (value, decimals = 2) => {
        return new Intl.NumberFormat('pt-BR', {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals
        }).format(value);
    };

    // ==========================================================================
    // Inicialização
    // ==========================================================================
    document.addEventListener('DOMContentLoaded', () => {
        initAlertDismiss();
        initFormEnhancements();
        initTableSortable();
        initFilterForm();
        initCostBreakdownColors();
        initThemeToggle();
    });

    // ==========================================================================
    // Alert Dismiss
    // ==========================================================================
    function initAlertDismiss() {
        $$('.alert-dismissible .alert-close').forEach(btn => {
            btn.addEventListener('click', () => {
                const alert = btn.closest('.alert');
                if (alert) {
                    alert.style.opacity = '0';
                    alert.style.transform = 'translateX(20px)';
                    setTimeout(() => alert.remove(), 200);
                }
            });
        });

        // Auto-dismiss após 5 segundos
        $$('.alert:not(.alert-permanent)').forEach(alert => {
            setTimeout(() => {
                if (alert.parentNode) {
                    alert.style.opacity = '0';
                    alert.style.transform = 'translateX(20px)';
                    setTimeout(() => alert.remove(), 200);
                }
            }, 5000);
        });
    }

    // ==========================================================================
    // Form Enhancements
    // ==========================================================================
    function initFormEnhancements() {
        // Auto-focus primeiro campo com erro
        const firstError = $('.form-error');
        if (firstError) {
            const input = firstError.previousElementSibling;
            if (input && (input.tagName === 'INPUT' || input.tagName === 'SELECT' || input.tagName === 'TEXTAREA')) {
                input.focus();
            }
        }

        // Number inputs - permitir apenas números
        $$('input[type="number"]').forEach(input => {
            input.addEventListener('keydown', (e) => {
                const allowedKeys = ['Backspace', 'Delete', 'Tab', 'ArrowLeft', 'ArrowRight', 'Home', 'End'];
                const isNumber = (e.key >= '0' && e.key <= '9');
                const isDecimal = (e.key === '.' || e.key === ',') && !input.value.includes(',') && !input.value.includes('.');

                if (!isNumber && !isDecimal && !allowedKeys.includes(e.key) && !(e.ctrlKey || e.metaKey)) {
                    e.preventDefault();
                }

                if (e.key === ',') {
                    e.preventDefault();
                    input.value += '.';
                }
            });
        });

        // Formatação de moeda em inputs
        $$('input[data-currency]').forEach(input => {
            input.addEventListener('blur', () => {
                const value = parseFloat(input.value.replace(',', '.'));
                if (!isNaN(value)) {
                    input.value = formatNumber(value);
                }
            });
        });

        // Confirmação para botões perigosos
        $$('.btn-danger[type="submit"], .btn-danger[href]').forEach(btn => {
            btn.addEventListener('click', (e) => {
                if (!confirm('Tem certeza que deseja excluir? Esta ação não pode ser desfeita.')) {
                    e.preventDefault();
                }
            });
        });
    }

    // ==========================================================================
    // Table Sortable (simples)
    // ==========================================================================
    function initTableSortable() {
        $$('.table th[data-sort]').forEach(th => {
            th.style.cursor = 'pointer';
            th.addEventListener('click', () => {
                const table = th.closest('table');
                const tbody = table.querySelector('tbody');
                const rows = [...tbody.querySelectorAll('tr')];
                const colIndex = [...th.parentNode.children].indexOf(th);
                const isAsc = th.classList.contains('sort-asc');

                // Reset outros headers
                $$('th[data-sort]', table).forEach(h => {
                    h.classList.remove('sort-asc', 'sort-desc');
                });

                th.classList.add(isAsc ? 'sort-desc' : 'sort-asc');

                rows.sort((a, b) => {
                    const aText = a.children[colIndex]?.textContent.trim() || '';
                    const bText = b.children[colIndex]?.textContent.trim() || '';

                    // Tentar parsear como número
                    const aNum = parseFloat(aText.replace(/[^\d.,-]/g, '').replace(',', '.'));
                    const bNum = parseFloat(bText.replace(/[^\d.,-]/g, '').replace(',', '.'));

                    let result = 0;
                    if (!isNaN(aNum) && !isNaN(bNum)) {
                        result = aNum - bNum;
                    } else {
                        result = aText.localeCompare(bText, 'pt-BR', { numeric: true });
                    }

                    return isAsc ? -result : result;
                });

                rows.forEach(row => tbody.appendChild(row));
            });
        });
    }

    // ==========================================================================
    // Filter Form - Manter filtros na paginação
    // ==========================================================================
    function initFilterForm() {
        const filterForm = $('#filterForm');
        if (!filterForm) return;

        // Preservar filtros atuais nos links de paginação
        $$('.pagination a[href]').forEach(link => {
            const url = new URL(link.href, window.location.origin);
            const formData = new FormData(filterForm);

            for (const [key, value] of formData.entries()) {
                if (value) {
                    url.searchParams.set(key, value);
                }
            }

            link.href = url.toString();
        });
    }

    // ==========================================================================
    // Cost Breakdown - Cores cíclicas
    // ==========================================================================
    function initCostBreakdownColors() {
        const colors = [
            'var(--green-500)',
            'var(--blue-500)',
            'var(--amber-500)',
            'var(--red-500)',
            'var(--purple-500)',
            'var(--pink-500)'
        ];

        // Cost breakdown items
        $$('.cost-breakdown-item').forEach((item, index) => {
            const colorEl = item.querySelector('.cost-color');
            if (colorEl) {
                colorEl.style.background = colors[index % colors.length];
            }
        });

        // Cost name cells
        $$('.cost-name-cell .cost-color-dot').forEach((dot, index) => {
            dot.style.background = colors[index % colors.length];
        });
    }

    // ==========================================================================
    // Theme Toggle (delegado para motion.js mas mantemos sync)
    // ==========================================================================
    function initThemeToggle() {
        const toggleBtn = $('#themeToggle');
        if (!toggleBtn) return;

        const html = document.documentElement;

        // Aplicar tema salvo
        const savedTheme = localStorage.getItem('theme') || 'light';
        html.setAttribute('data-theme', savedTheme);
        updateToggleIcon(savedTheme);

        toggleBtn.addEventListener('click', () => {
            const current = html.getAttribute('data-theme');
            const next = current === 'dark' ? 'light' : 'dark';
            html.setAttribute('data-theme', next);
            localStorage.setItem('theme', next);
            updateToggleIcon(next);
        });

        function updateToggleIcon(theme) {
            const icon = toggleBtn.querySelector('svg');
            if (icon) {
                icon.innerHTML = theme === 'dark'
                    ? '<circle cx="12" cy="12" r="5"/><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
                    : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>';
            }
        }
    }

    // ==========================================================================
    // Exportar funções globais se necessário
    // ==========================================================================
    window.GhostWireEarnings = {
        formatCurrency,
        formatNumber,
        initAlertDismiss,
        initFormEnhancements
    };

})();

// ==========================================================================
// Chart.js Defaults (se usado)
// ==========================================================================
if (typeof Chart !== 'undefined') {
    Chart.defaults.font.family = getComputedStyle(document.documentElement).getPropertyValue('--font-sans').trim() || 'system-ui, sans-serif';
    Chart.defaults.color = getComputedStyle(document.documentElement).getPropertyValue('--muted').trim() || '#6b7280';
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.padding = 16;
    Chart.defaults.plugins.tooltip.backgroundColor = 'rgba(17, 24, 39, 0.9)';
    Chart.defaults.plugins.tooltip.padding = 12;
    Chart.defaults.plugins.tooltip.titleFont.size = 13;
    Chart.defaults.plugins.tooltip.bodyFont.size = 12;
    Chart.defaults.scales.x.grid.color = 'rgba(0,0,0,0.05)';
    Chart.defaults.scales.y.grid.color = 'rgba(0,0,0,0.05)';
}