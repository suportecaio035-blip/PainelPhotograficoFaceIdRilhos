/**
 * GhostWire Photo - Motion Layer v2
 * Micro-animations, scroll-triggered, view transitions, staggered grids
 * Following taste-skill 2.5 rules: one system, spring physics, reduced-motion respect
 */
(function() {
    'use strict';

    // Reduced motion check
    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // --- Design Tokens (synced with variables.css) ---
    const TIMING = {
        fast: 120,
        base: 200,
        slow: 300,
        spring: 400
    };
    const EASING = {
        spring: 'cubic-bezier(0.34, 1.56, 0.64, 1)',
        easeOut: 'cubic-bezier(0.4, 0, 0.2, 1)',
        easeInOut: 'cubic-bezier(0.4, 0, 0.2, 1)',
        material: 'cubic-bezier(0.2, 0, 0.38, 0.9)'
    };

    // --- IntersectionObserver for Scroll Animations ---
    function initScrollAnimations() {
        if (prefersReducedMotion) return;

        const observerOptions = {
            root: null,
            rootMargin: '0px 0px -10% 0px',
            threshold: 0.1
        };

        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('in-view');
                    // Stagger children if parent has data-stagger
                    const stagger = entry.target.dataset.stagger;
                    if (stagger) {
                        const children = entry.target.querySelectorAll('[data-stagger-item]');
                        children.forEach((child, i) => {
                            child.style.transitionDelay = `${i * parseInt(stagger)}ms`;
                            child.classList.add('in-view');
                        });
                    }
                    observer.unobserve(entry.target);
                }
            });
        }, observerOptions);

        // Observe all elements with data-scroll-animate
        document.querySelectorAll('[data-scroll-animate]').forEach(el => observer.observe(el));

        // Also observe stagger containers
        document.querySelectorAll('[data-stagger]').forEach(el => observer.observe(el));
    }

    // --- Hero Parallax ---
    function initHeroParallax() {
        if (prefersReducedMotion) return;

        const hero = document.querySelector('[data-parallax]');
        if (!hero) return;

        const bg = hero.querySelector('[data-parallax-bg]') || hero;
        let ticking = false;

        function updateParallax() {
            const scrollY = window.scrollY;
            const heroRect = hero.getBoundingClientRect();
            const heroHeight = heroRect.height;

            if (heroRect.bottom >= 0 && heroRect.top <= window.innerHeight) {
                const progress = Math.max(0, Math.min(1, (window.innerHeight - heroRect.top) / (window.innerHeight + heroHeight)));
                const translateY = progress * 100; // Max 100px movement
                bg.style.transform = `translateY(${translateY}px)`;
            }
            ticking = false;
        }

        window.addEventListener('scroll', () => {
            if (!ticking) {
                requestAnimationFrame(updateParallax);
                ticking = true;
            }
        }, { passive: true });
    }

    // --- Scroll Progress Indicator ---
    function initScrollProgress() {
        if (prefersReducedMotion) return;

        const progressBar = document.createElement('div');
        progressBar.className = 'scroll-progress';
        progressBar.setAttribute('role', 'progressbar');
        progressBar.setAttribute('aria-valuenow', '0');
        progressBar.setAttribute('aria-valuemin', '0');
        progressBar.setAttribute('aria-valuemax', '100');
        document.body.appendChild(progressBar);

        let ticking = false;
        function updateProgress() {
            const scrollTop = window.scrollY;
            const docHeight = document.documentElement.scrollHeight - window.innerHeight;
            const progress = Math.min(100, Math.max(0, (scrollTop / docHeight) * 100));
            progressBar.style.transform = `scaleX(${progress / 100})`;
            progressBar.setAttribute('aria-valuenow', Math.round(progress));
            ticking = false;
        }

        window.addEventListener('scroll', () => {
            if (!ticking) {
                requestAnimationFrame(updateProgress);
                ticking = true;
            }
        }, { passive: true });
    }

    // --- Navbar Scroll Hide/Show ---
    function initNavbarScroll() {
        if (prefersReducedMotion) return;

        const navbar = document.querySelector('.navbar');
        if (!navbar) return;

        let lastScrollY = window.scrollY;
        let ticking = false;
        const threshold = 100; // Start hiding after 100px scroll

        function updateNavbar() {
            const currentScrollY = window.scrollY;

            if (currentScrollY > threshold) {
                if (currentScrollY > lastScrollY) {
                    // Scrolling down - hide navbar
                    navbar.style.transform = 'translateY(-100%)';
                } else {
                    // Scrolling up - show navbar
                    navbar.style.transform = 'translateY(0)';
                }
            } else {
                // Near top - always show
                navbar.style.transform = 'translateY(0)';
            }

            lastScrollY = currentScrollY;
            ticking = false;
        }

        window.addEventListener('scroll', () => {
            if (!ticking) {
                requestAnimationFrame(updateNavbar);
                ticking = true;
            }
        }, { passive: true });
    }

    // --- View Transitions API Support ---
    function initViewTransitions() {
        if (!document.startViewTransition || prefersReducedMotion) return;

        // Handle navigation with view transitions
        document.addEventListener('click', (e) => {
            const link = e.target.closest('a[href]');
            if (!link) return;

            const href = link.getAttribute('href');
            if (!href || href.startsWith('#') || href.startsWith('javascript:') || link.target === '_blank') return;

            // Skip HTMX links
            if (link.hasAttribute('hx-get') || link.hasAttribute('hx-post') ||
                link.closest('[hx-get], [hx-post], [hx-put], [hx-delete]')) return;

            // Skip external links
            if (href.startsWith('http') && !href.startsWith(window.location.origin)) return;

            e.preventDefault();

            document.startViewTransition(() => {
                window.location.href = href;
            });
        });

        // Add view-transition-name to key elements for smooth transitions
        function addTransitionNames() {
            // Logo/brand
            const brand = document.querySelector('.navbar-brand');
            if (brand) brand.style.viewTransitionName = 'gw-brand';

            // Navbar
            const navbar = document.querySelector('.navbar');
            if (navbar) navbar.style.viewTransitionName = 'gw-navbar';

            // Main content
            const main = document.querySelector('main');
            if (main) main.style.viewTransitionName = 'gw-main';

            // Hero sections
            document.querySelectorAll('section[aria-labelledby]').forEach((section, i) => {
                section.style.viewTransitionName = `gw-section-${i}`;
            });
        }

        addTransitionNames();

        // Re-add on HTMX swaps
        document.body.addEventListener('htmx:afterSwap', addTransitionNames);
    }

    // --- Hero Entrance (data-enter) ---
    function initHeroEntrance() {
        const hero = document.querySelector('[data-enter]');
        if (!hero || prefersReducedMotion) return;

        hero.style.opacity = '0';
        hero.style.transform = 'translateY(20px)';
        hero.style.transition = `opacity ${TIMING.spring}ms ${EASING.spring}, transform ${TIMING.spring}ms ${EASING.spring}`;

        requestAnimationFrame(() => {
            hero.style.opacity = '1';
            hero.style.transform = 'translateY(0)';
        });
    }

    // --- Button Press & Hover ---
    function initButtonInteractions() {
        const buttons = document.querySelectorAll('.btn, .nav-link, .dropdown-item, .pagination .page-link, .btn-close');

        buttons.forEach(btn => {
            // Hover lift (already in CSS, but ensure it works)
            btn.addEventListener('mouseenter', () => {
                if (!prefersReducedMotion) {
                    btn.style.transform = 'translateY(-1px)';
                }
            });

            btn.addEventListener('mouseleave', () => {
                btn.style.transform = '';
            });

            // Press on click
            btn.addEventListener('mousedown', () => {
                if (!prefersReducedMotion) {
                    btn.style.transform = 'translateY(0) scale(0.98)';
                    btn.style.transition = 'transform 60ms ease';
                }
            });

            btn.addEventListener('mouseup', () => {
                btn.style.transform = '';
                btn.style.transition = '';
            });

            btn.addEventListener('mouseleave', () => {
                btn.style.transform = '';
                btn.style.transition = '';
            });
        });
    }

    // --- Linked Card Hover ---
    function initCardHover() {
        const cards = document.querySelectorAll('.photo-card, .card:not(.modal-content):not(.dropdown-menu)');

        cards.forEach(card => {
            // Check if card is a link wrapper
            const link = card.querySelector('a') || card.closest('a');
            if (!link) return;

            card.style.transition = 'transform 200ms ease, box-shadow 200ms ease, border-color 200ms ease';

            card.addEventListener('mouseenter', () => {
                if (!prefersReducedMotion) {
                    card.style.transform = 'translateY(-2px)';
                    card.style.boxShadow = 'var(--gw-shadow-xl)';
                    card.style.borderColor = 'var(--gw-accent-amber)';
                }
            });

            card.addEventListener('mouseleave', () => {
                card.style.transform = '';
                card.style.boxShadow = '';
                card.style.borderColor = '';
            });
        });
    }

    // --- Photo Card Image Zoom ---
    function initPhotoZoom() {
        const photoCards = document.querySelectorAll('.photo-card');

        photoCards.forEach(card => {
            const img = card.querySelector('img');
            if (!img) return;

            img.style.transition = 'transform 400ms cubic-bezier(0.34, 1.56, 0.64, 1)';

            card.addEventListener('mouseenter', () => {
                if (!prefersReducedMotion) {
                    img.style.transform = 'scale(1.02)';
                }
            });

            card.addEventListener('mouseleave', () => {
                img.style.transform = 'scale(1)';
            });
        });
    }

    // --- Card Loops (2.5-4s cycle) ---
    function initCardLoops() {
        if (prefersReducedMotion) return;

        const loopCards = document.querySelectorAll('[data-loop]');
        loopCards.forEach(card => {
            const duration = parseFloat(card.dataset.loop) || 3000;
            const items = card.querySelectorAll('[data-loop-item]');
            if (items.length === 0) return;

            let current = 0;
            items.forEach((item, i) => {
                item.style.opacity = i === 0 ? '1' : '0';
                item.style.position = 'absolute';
                item.style.inset = '0';
                item.style.transition = 'opacity 500ms ease';
            });

            setInterval(() => {
                items[current].style.opacity = '0';
                current = (current + 1) % items.length;
                items[current].style.opacity = '1';
            }, duration);

            // Restart on hover
            card.addEventListener('mouseenter', () => {
                items.forEach(item => item.style.opacity = '0');
                items[0].style.opacity = '1';
                current = 0;
            });
        });
    }

    // --- Nav & Dropdown ---
    function initNav() {
        const toggler = document.querySelector('.navbar-toggler');
        const collapse = document.querySelector('.navbar-collapse');

        if (toggler && collapse) {
            toggler.addEventListener('click', () => {
                const expanded = toggler.getAttribute('aria-expanded') === 'true';
                toggler.setAttribute('aria-expanded', !expanded);
            });
        }

        // Dropdown keyboard navigation
        document.querySelectorAll('.dropdown-toggle').forEach(toggle => {
            toggle.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    toggle.click();
                }
            });
        });
    }

    // --- Focus Ring ---
    function initFocusRing() {
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Tab') {
                document.body.classList.add('keyboard-nav');
            }
        });

        document.addEventListener('mousedown', () => {
            document.body.classList.remove('keyboard-nav');
        });
    }

    // --- Form Field Focus ---
    function initFormFocus() {
        const inputs = document.querySelectorAll('.form-control, .form-select, .form-check-input');

        inputs.forEach(input => {
            const wrapper = input.closest('.form-floating, .input-group, .mb-3');

            input.addEventListener('focus', () => {
                if (wrapper) wrapper.classList.add('focused');
            });

            input.addEventListener('blur', () => {
                if (wrapper) wrapper.classList.remove('focused');
            });
        });
    }

    // --- Smooth Scroll for Anchor Links ---
    function initSmoothScroll() {
        if (prefersReducedMotion) return;

        document.querySelectorAll('a[href^="#"]').forEach(anchor => {
            anchor.addEventListener('click', (e) => {
                const targetId = anchor.getAttribute('href');
                if (targetId === '#') return;

                const target = document.querySelector(targetId);
                if (target) {
                    e.preventDefault();
                    target.scrollIntoView({ behavior: 'smooth', block: 'start' });
                    target.focus({ preventScroll: true });
                }
            });
        });
    }

    // --- Theme Toggle ---
    function initThemeToggle() {
        const toggle = document.getElementById('theme-toggle');
        if (!toggle) return;

        // Get saved theme or system preference
        const savedTheme = localStorage.getItem('gw-theme');
        const systemDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
        const initialTheme = savedTheme || (systemDark ? 'dark' : 'light');

        document.documentElement.setAttribute('data-theme', initialTheme);

        toggle.addEventListener('click', () => {
            const current = document.documentElement.getAttribute('data-theme');
            const next = current === 'dark' ? 'light' : 'dark';
            document.documentElement.setAttribute('data-theme', next);
            localStorage.setItem('gw-theme', next);

            // Add a small animation
            toggle.style.transform = 'scale(0.9) rotate(180deg)';
            setTimeout(() => {
                toggle.style.transform = '';
            }, 300);
        });

        // Listen for system preference changes
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
            if (!localStorage.getItem('gw-theme')) {
                document.documentElement.setAttribute('data-theme', e.matches ? 'dark' : 'light');
            }
        });
    }

    // --- Lightbox / Photo Modal ---
    function initLightbox() {
        if (prefersReducedMotion) return;

        const lightbox = document.createElement('div');
        lightbox.className = 'lightbox';
        lightbox.innerHTML = `
            <div class="lightbox-backdrop" aria-hidden="true"></div>
            <button class="lightbox-close" aria-label="Fechar">
                <i class="bi bi-x-lg" style="font-size: 1.5rem;"></i>
            </button>
            <button class="lightbox-nav prev" aria-label="Foto anterior" disabled>
                <i class="bi bi-chevron-left"></i>
            </button>
            <div class="lightbox-content">
                <div class="lightbox-image-wrapper">
                    <img class="lightbox-image" src="" alt="" loading="lazy">
                </div>
                <div class="lightbox-info">
                    <div class="lightbox-counter"></div>
                    <div class="lightbox-caption"></div>
                </div>
            </div>
            <button class="lightbox-nav next" aria-label="Próxima foto" disabled>
                <i class="bi bi-chevron-right"></i>
            </button>
        `;
        document.body.appendChild(lightbox);

        const backdrop = lightbox.querySelector('.lightbox-backdrop');
        const closeBtn = lightbox.querySelector('.lightbox-close');
        const prevBtn = lightbox.querySelector('.lightbox-nav.prev');
        const nextBtn = lightbox.querySelector('.lightbox-nav.next');
        const image = lightbox.querySelector('.lightbox-image');
        const counter = lightbox.querySelector('.lightbox-counter');
        const caption = lightbox.querySelector('.lightbox-caption');

        let currentPhotos = [];
        let currentIndex = 0;

        function openLightbox(photos, index) {
            currentPhotos = photos;
            currentIndex = index;
            updateLightbox();
            lightbox.classList.add('active');
            document.body.style.overflow = 'hidden';

            // Focus trap
            closeBtn.focus();
        }

        function closeLightbox() {
            lightbox.classList.remove('active');
            document.body.style.overflow = '';
        }

        function updateLightbox() {
            const photo = currentPhotos[currentIndex];
            if (!photo) return;

            image.src = photo.src;
            image.alt = photo.alt || `Foto ${currentIndex + 1} de ${currentPhotos.length}`;
            counter.textContent = `${currentIndex + 1} / ${currentPhotos.length}`;
            caption.textContent = photo.caption || '';

            prevBtn.disabled = currentIndex === 0;
            nextBtn.disabled = currentIndex === currentPhotos.length - 1;
        }

        function navigate(direction) {
            const newIndex = currentIndex + direction;
            if (newIndex >= 0 && newIndex < currentPhotos.length) {
                currentIndex = newIndex;
                updateLightbox();
            }
        }

        // Event listeners
        closeBtn.addEventListener('click', closeLightbox);
        backdrop.addEventListener('click', closeLightbox);
        prevBtn.addEventListener('click', () => navigate(-1));
        nextBtn.addEventListener('click', () => navigate(1));

        // Keyboard navigation
        document.addEventListener('keydown', (e) => {
            if (!lightbox.classList.contains('active')) return;

            if (e.key === 'Escape') closeLightbox();
            if (e.key === 'ArrowLeft') navigate(-1);
            if (e.key === 'ArrowRight') navigate(1);
        });

        // Make available globally
        window.GWLightbox = { open: openLightbox };

        // Initialize photo cards to use lightbox
        function initPhotoCards() {
            document.querySelectorAll('.photo-card').forEach(card => {
                const img = card.querySelector('img');
                if (!img) return;

                // Make card clickable for lightbox
                card.style.cursor = 'zoom-in';

                // Find all photos in the same gallery/grid for navigation
                const grid = card.closest('.row, .grid, .photo-grid');
                if (!grid) return;

                card.addEventListener('click', (e) => {
                    e.preventDefault();

                    // Collect all photos in this grid
                    const photos = Array.from(grid.querySelectorAll('.photo-card img')).map((el, i) => ({
                        src: el.src,
                        alt: el.alt || `Foto ${i + 1}`,
                        caption: el.closest('.photo-card')?.querySelector('.badge')?.textContent || ''
                    }));

                    const index = photos.findIndex(p => p.src === img.src);
                    if (index >= 0) {
                        window.GWLightbox.open(photos, index);
                    }
                });
            });
        }

        // Init on DOM ready and after HTMX swaps
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', initPhotoCards);
        } else {
            initPhotoCards();
        }

        document.body.addEventListener('htmx:afterSwap', (e) => {
            if (e.detail.target) {
                e.detail.target.querySelectorAll('.photo-card').forEach(initPhotoCards);
            }
        });
    }

    // --- Page Loader ---
    function initPageLoader() {
        const loader = document.createElement('div');
        loader.className = 'page-loader';
        loader.innerHTML = '<div class="spinner"></div>';
        document.body.appendChild(loader);

        // Hide loader when page is fully loaded
        window.addEventListener('load', () => {
            setTimeout(() => {
                loader.classList.add('hidden');
                setTimeout(() => loader.remove(), 300);
            }, 100);
        });

        // Show loader on navigation (for non-HTMX links)
        document.addEventListener('click', (e) => {
            const link = e.target.closest('a[href]');
            if (!link) return;

            const href = link.getAttribute('href');
            if (!href || href.startsWith('#') || href.startsWith('javascript:') || link.target === '_blank') return;

            // Don't show for HTMX requests
            if (link.hasAttribute('hx-get') || link.hasAttribute('hx-post') ||
                link.closest('[hx-get], [hx-post], [hx-put], [hx-delete]')) return;

            loader.classList.remove('hidden');
        });
    }

    // --- Toast Notification System ---
    function initToasts() {
        if (prefersReducedMotion) return;

        // Create toast container if not exists
        let container = document.querySelector('.toast-container');
        if (!container) {
            container = document.createElement('div');
            container.className = 'toast-container';
            container.setAttribute('role', 'region');
            container.setAttribute('aria-label', 'Notificações');
            container.setAttribute('aria-live', 'polite');
            document.body.appendChild(container);
        }

        // Global toast API
        window.GWToast = {
            show: function(message, type = 'info', title = '', duration = 5000) {
                const toast = document.createElement('div');
                toast.className = `toast toast-${type}`;
                toast.setAttribute('role', 'alert');
                toast.setAttribute('aria-live', 'polite');

                const icons = {
                    success: '<i class="bi bi-check-circle-fill" style="font-size: 1.25rem;"></i>',
                    error: '<i class="bi bi-x-circle-fill" style="font-size: 1.25rem;"></i>',
                    warning: '<i class="bi bi-exclamation-triangle-fill" style="font-size: 1.25rem;"></i>',
                    info: '<i class="bi bi-info-circle-fill" style="font-size: 1.25rem;"></i>'
                };

                toast.innerHTML = `
                    <div class="toast-icon">${icons[type] || icons.info}</div>
                    <div class="toast-content">
                        ${title ? `<div class="toast-title">${title}</div>` : ''}
                        <div class="toast-message">${message}</div>
                    </div>
                    <button class="toast-close" aria-label="Fechar">
                        <i class="bi bi-x" style="font-size: 1rem;"></i>
                    </button>
                `;

                const closeBtn = toast.querySelector('.toast-close');
                closeBtn.addEventListener('click', () => removeToast(toast));

                container.appendChild(toast);

                // Auto-remove
                if (duration > 0) {
                    setTimeout(() => removeToast(toast), duration);
                }

                return toast;
            },
            success: (msg, title, dur) => window.GWToast.show(msg, 'success', title, dur),
            error: (msg, title, dur) => window.GWToast.show(msg, 'error', title, dur),
            warning: (msg, title, dur) => window.GWToast.show(msg, 'warning', title, dur),
            info: (msg, title, dur) => window.GWToast.show(msg, 'info', title, dur)
        };

        function removeToast(toast) {
            toast.classList.add('removing');
            toast.addEventListener('animationend', () => toast.remove());
        }
    }

    // --- Dropdown Enhancements ---
    function initDropdownEnhancements() {
        // Add backdrop for mobile dropdowns
        document.querySelectorAll('.dropdown-toggle').forEach(toggle => {
            const dropdown = toggle.closest('.dropdown');
            if (!dropdown) return;

            const menu = dropdown.querySelector('.dropdown-menu');
            if (!menu) return;

            toggle.addEventListener('click', (e) => {
                if (window.innerWidth > 991.98) return; // Only mobile

                const isExpanded = toggle.getAttribute('aria-expanded') === 'true';
                toggle.setAttribute('aria-expanded', !isExpanded);

                // Toggle menu
                if (!isExpanded) {
                    menu.classList.add('show');
                } else {
                    menu.classList.remove('show');
                }
            });
        });

        // Close dropdowns on outside click
        document.addEventListener('click', (e) => {
            if (!e.target.closest('.dropdown')) {
                document.querySelectorAll('.dropdown-menu.show').forEach(menu => {
                    menu.classList.remove('show');
                    const toggle = menu.closest('.dropdown')?.querySelector('.dropdown-toggle');
                    if (toggle) toggle.setAttribute('aria-expanded', 'false');
                });
            }
        });

        // Close on Escape
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') {
                document.querySelectorAll('.dropdown-menu.show').forEach(menu => {
                    menu.classList.remove('show');
                    const toggle = menu.closest('.dropdown')?.querySelector('.dropdown-toggle');
                    if (toggle) {
                        toggle.setAttribute('aria-expanded', 'false');
                        toggle.focus();
                    }
                });
            }
        });
    }

    // --- Form Validation Feedback ---
    function initFormValidation() {
        // Real-time validation on blur
        document.querySelectorAll('form').forEach(form => {
            const inputs = form.querySelectorAll('.form-control, .form-select, .form-check-input');

            inputs.forEach(input => {
                input.addEventListener('blur', () => validateField(input));
                input.addEventListener('input', () => {
                    if (input.classList.contains('is-invalid')) {
                        validateField(input);
                    }
                });
            });

            // Submit handling
            form.addEventListener('submit', (e) => {
                let hasErrors = false;
                inputs.forEach(input => {
                    if (!validateField(input)) {
                        hasErrors = true;
                    }
                });

                if (hasErrors) {
                    e.preventDefault();
                    // Focus first invalid field
                    const firstInvalid = form.querySelector('.is-invalid');
                    if (firstInvalid) {
                        firstInvalid.focus();
                        firstInvalid.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    }
                }
            });
        });
    }

    function validateField(input) {
        let isValid = true;
        const value = input.value.trim();

        // Required check
        if (input.hasAttribute('required') && !value) {
            isValid = false;
        }

        // Email validation
        if (input.type === 'email' && value) {
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailRegex.test(value)) isValid = false;
        }

        // Min length
        if (input.hasAttribute('minlength') && value.length < parseInt(input.getAttribute('minlength'))) {
            isValid = false;
        }

        // Pattern validation
        if (input.hasAttribute('pattern') && value) {
            const pattern = new RegExp(input.getAttribute('pattern'));
            if (!pattern.test(value)) isValid = false;
        }

        // Update classes
        input.classList.toggle('is-invalid', !isValid);
        input.classList.toggle('is-valid', isValid && value);

        // Update feedback
        const feedback = input.parentNode.querySelector('.invalid-feedback, .valid-feedback');
        if (feedback) {
            feedback.style.display = isValid ? 'block' : 'block';
        }

        return isValid;
    }

    // --- Submit Button States ---
    function initSubmitButtons() {
        document.querySelectorAll('form').forEach(form => {
            form.addEventListener('submit', (e) => {
                const submitBtn = form.querySelector('button[type="submit"], input[type="submit"]');
                if (!submitBtn || submitBtn.classList.contains('btn-loading')) return;

                // Check if form is valid
                const invalidFields = form.querySelectorAll('.is-invalid');
                if (invalidFields.length > 0) return; // Let validation handle it

                // Show loading state
                submitBtn.classList.add('btn-loading');
                const originalContent = submitBtn.innerHTML;
                submitBtn.dataset.originalContent = originalContent;
                submitBtn.innerHTML = `<span class="btn-text">${originalContent}</span>`;
                submitBtn.disabled = true;

                // If HTMX, handle success/error
                if (form.hasAttribute('hx-post') || form.hasAttribute('hx-put') || form.hasAttribute('hx-patch')) {
                    form.addEventListener('htmx:afterRequest', function handler(evt) {
                        submitBtn.classList.remove('btn-loading');
                        submitBtn.disabled = false;

                        if (evt.detail.successful) {
                            submitBtn.classList.add('success');
                            submitBtn.innerHTML = `<i class="bi bi-check-lg btn-icon" style="font-size: 1.25rem;"></i>`;

                            setTimeout(() => {
                                submitBtn.classList.remove('success');
                                submitBtn.innerHTML = originalContent;
                            }, 2000);
                        } else {
                            submitBtn.innerHTML = originalContent;
                            // Shake on error
                            submitBtn.style.animation = 'input-shake 300ms var(--gw-easing-material)';
                            setTimeout(() => submitBtn.style.animation = '', 300);
                        }
                        form.removeEventListener('htmx:afterRequest', handler);
                    }, { once: true });
                }
            });

            // Reset loading state on reset
            form.addEventListener('reset', () => {
                const submitBtn = form.querySelector('button[type="submit"], input[type="submit"]');
                if (submitBtn && submitBtn.dataset.originalContent) {
                    submitBtn.classList.remove('btn-loading', 'success');
                    submitBtn.disabled = false;
                    submitBtn.innerHTML = submitBtn.dataset.originalContent;
                }
            });
        });
    }

    // --- Mobile Menu Slide Panel ---
    function initMobileMenu() {
        const toggler = document.querySelector('.navbar-toggler');
        const collapse = document.querySelector('.navbar-collapse');
        if (!toggler || !collapse) return;

        // Create backdrop
        let backdrop = document.querySelector('.navbar-backdrop');
        if (!backdrop) {
            backdrop = document.createElement('div');
            backdrop.className = 'navbar-backdrop';
            document.body.appendChild(backdrop);
        }

        function openMenu() {
            collapse.classList.add('show');
            backdrop.classList.add('show');
            document.body.style.overflow = 'hidden';
            toggler.setAttribute('aria-expanded', 'true');

            // Focus trap
            const firstLink = collapse.querySelector('.nav-link, .dropdown-toggle');
            if (firstLink) firstLink.focus();
        }

        function closeMenu() {
            collapse.classList.remove('show');
            backdrop.classList.remove('show');
            document.body.style.overflow = '';
            toggler.setAttribute('aria-expanded', 'false');
        }

        toggler.addEventListener('click', () => {
            const isOpen = collapse.classList.contains('show');
            if (isOpen) closeMenu();
            else openMenu();
        });

        backdrop.addEventListener('click', closeMenu);

        // Close on nav link click
        collapse.querySelectorAll('.nav-link:not(.dropdown-toggle)').forEach(link => {
            link.addEventListener('click', closeMenu);
        });

        // Close on Escape
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && collapse.classList.contains('show')) {
                closeMenu();
                toggler.focus();
            }
        });

        // Handle resize
        window.addEventListener('resize', () => {
            if (window.innerWidth > 991.98 && collapse.classList.contains('show')) {
                closeMenu();
            }
        });
    }

    // --- File Upload Drag & Drop + Progress ---
    function initFileUpload() {
        document.querySelectorAll('.drop-zone').forEach(zone => {
            const input = zone.querySelector('input[type="file"]');
            if (!input) return;

            ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
                zone.addEventListener(eventName, (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                });
            });

            ['dragenter', 'dragover'].forEach(eventName => {
                zone.addEventListener(eventName, () => zone.classList.add('drag-active'));
            });

            ['dragleave', 'drop'].forEach(eventName => {
                zone.addEventListener(eventName, () => zone.classList.remove('drag-active'));
            });

            zone.addEventListener('drop', (e) => {
                const files = e.dataTransfer.files;
                if (files.length) {
                    input.files = files;
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                }
            });

            // Click to open file dialog
            zone.addEventListener('click', (e) => {
                if (e.target === zone || zone.contains(e.target) && e.target.tagName !== 'INPUT') {
                    input.click();
                }
            });
        });

        // Progress handling for HTMX file uploads
        document.body.addEventListener('htmx:xhr:progress', (e) => {
            const progress = e.detail;
            const form = progress.target.closest('form');
            if (!form) return;

            let progressEl = form.querySelector('.upload-progress');
            if (!progressEl) {
                progressEl = document.createElement('div');
                progressEl.className = 'upload-progress';
                progressEl.innerHTML = `
                    <svg viewBox="0 0 48 48">
                        <circle class="bg" cx="24" cy="24" r="20" />
                        <circle class="fg" cx="24" cy="24" r="20" />
                    </svg>
                    <span class="percent">0%</span>
                `;
                const submitBtn = form.querySelector('button[type="submit"]');
                if (submitBtn) {
                    submitBtn.parentNode.insertBefore(progressEl, submitBtn.nextSibling);
                }
            }

            const percent = Math.round((progress.loaded / progress.total) * 100);
            progressEl.querySelector('.fg').style.strokeDashoffset = 138 - (138 * percent / 100);
            progressEl.querySelector('.percent').textContent = `${percent}%`;

            if (percent === 100) {
                setTimeout(() => progressEl.remove(), 500);
            }
        });
    }

    // --- Active Link Indicator Enhancement ---
    function initActiveLinkIndicator() {
        // CSS handles the sliding underline, but we can add current page detection
        const currentPath = window.location.pathname;
        document.querySelectorAll('.nav-link[href]').forEach(link => {
            const href = link.getAttribute('href');
            if (href && currentPath.startsWith(href) && href !== '/') {
                link.classList.add('active');
            }
        });
    }

    // --- Password Strength Meter ---
    function initPasswordStrength() {
        document.querySelectorAll('input[type="password"][data-strength]').forEach(input => {
            const strengthContainer = document.createElement('div');
            strengthContainer.className = 'password-strength';
            strengthContainer.innerHTML = `
                <div class="password-strength-bar">
                    <div class="password-strength-fill" data-strength="0"></div>
                </div>
                <div class="password-strength-labels">
                    <span>Muito Fraco</span>
                    <span>Fraco</span>
                    <span>Médio</span>
                    <span>Forte</span>
                    <span>Muito Forte</span>
                </div>
            `;
            input.parentNode.insertBefore(strengthContainer, input.nextSibling);

            const fill = strengthContainer.querySelector('.password-strength-fill');
            const labels = strengthContainer.querySelectorAll('.password-strength-labels span');

            input.addEventListener('input', () => {
                const strength = calculatePasswordStrength(input.value);
                fill.dataset.strength = strength;
                labels.forEach((label, i) => {
                    label.classList.toggle('active', i < strength);
                });
            });
        });
    }

    function calculatePasswordStrength(password) {
        if (!password) return 0;
        let score = 0;
        if (password.length >= 8) score++;
        if (password.length >= 12) score++;
        if (/[A-Z]/.test(password)) score++;
        if (/[a-z]/.test(password)) score++;
        if (/[0-9]/.test(password)) score++;
        if (/[^A-Za-z0-9]/.test(password)) score++;
        return Math.min(5, score);
    }

    // --- Magnetic Hover Effect ---
    function initMagneticHover() {
        if (prefersReducedMotion) return;

        document.querySelectorAll('.magnetic').forEach(el => {
            const strength = parseFloat(el.dataset.magneticStrength) || 0.3;

            el.addEventListener('mousemove', (e) => {
                const rect = el.getBoundingClientRect();
                const x = e.clientX - rect.left - rect.width / 2;
                const y = e.clientY - rect.top - rect.height / 2;
                el.style.transform = `translate(${x * strength}px, ${y * strength}px)`;
            });

            el.addEventListener('mouseleave', () => {
                el.style.transform = 'translate(0, 0)';
            });
        });
    }

    // --- Image Reveal Animation ---
    function initImageReveal() {
        if (prefersReducedMotion) return;

        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('loaded');
                    observer.unobserve(entry.target);
                }
            });
        }, { rootMargin: '50px', threshold: 0.1 });

        document.querySelectorAll('.image-reveal').forEach(el => observer.observe(el));
    }

    // --- Number Counter Animation ---
    function initCounters() {
        if (prefersReducedMotion) return;

        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    const counter = entry.target;
                    const target = parseFloat(counter.dataset.count);
                    const duration = parseInt(counter.dataset.duration) || 2000;
                    const decimals = counter.dataset.decimals ? parseInt(counter.dataset.decimals) : 0;
                    const prefix = counter.dataset.prefix || '';
                    const suffix = counter.dataset.suffix || '';

                    animateCounter(counter, target, duration, decimals, prefix, suffix);
                    observer.unobserve(counter);
                }
            });
        }, { threshold: 0.5 });

        document.querySelectorAll('.counter[data-count]').forEach(el => observer.observe(el));
    }

    function animateCounter(el, target, duration, decimals, prefix, suffix) {
        const startTime = performance.now();
        const startValue = 0;

        function update(currentTime) {
            const elapsed = currentTime - startTime;
            const progress = Math.min(elapsed / duration, 1);
            // Ease out cubic
            const eased = 1 - Math.pow(1 - progress, 3);
            const current = startValue + (target - startValue) * eased;
            el.textContent = prefix + current.toFixed(decimals) + suffix;

            if (progress < 1) {
                requestAnimationFrame(update);
            } else {
                el.textContent = prefix + target.toFixed(decimals) + suffix;
            }
        }

        requestAnimationFrame(update);
    }

    // --- Text Reveal Animation ---
    function initTextReveal() {
        if (prefersReducedMotion) return;

        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('revealed');
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.2 });

        document.querySelectorAll('.text-reveal').forEach(el => observer.observe(el));
    }

    // --- Segmented Control Indicator ---
    function initSegmentedControls() {
        document.querySelectorAll('.segmented-control').forEach(control => {
            const indicator = control.querySelector('.indicator');
            const inputs = control.querySelectorAll('input[type="radio"]');

            function updateIndicator() {
                const checked = control.querySelector('input[type="radio"]:checked');
                if (!checked || !indicator) return;

                const label = control.querySelector(`label[for="${checked.id}"]`);
                if (!label) return;

                const rect = label.getBoundingClientRect();
                const controlRect = control.getBoundingClientRect();
                indicator.style.transform = `translateX(${rect.left - controlRect.left}px)`;
                indicator.style.width = `${rect.width}px`;
            }

            inputs.forEach(input => {
                input.addEventListener('change', updateIndicator);
            });

            // Initial
            updateIndicator();

            // Update on resize
            window.addEventListener('resize', updateIndicator);
        });
    }

    // --- Tooltip Initialization ---
    function initTooltips() {
        // CSS-only tooltips via [data-tooltip] attribute
        // No JS needed, but we can add focus support
        document.querySelectorAll('[data-tooltip]').forEach(el => {
            el.setAttribute('tabindex', '0');
        });
    }

    // --- Skeleton Loading Auto-removal ---
    function initSkeletonRemoval() {
        // Listen for HTMX swaps to remove skeletons
        document.body.addEventListener('htmx:afterSwap', (e) => {
            if (e.detail.target) {
                const skeletons = e.detail.target.querySelectorAll('.skeleton, .skeleton-card, .skeleton-grid');
                skeletons.forEach(el => {
                    // Add a small delay for smooth transition
                    setTimeout(() => {
                        el.style.opacity = '0';
                        el.style.transform = 'translateY(-10px)';
                        setTimeout(() => el.remove(), 300);
                    }, 100);
                });
            }
        });
    }

    // --- Initialize All ---
    function init() {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', init);
            return;
        }

        initHeroEntrance();
        initButtonInteractions();
        initCardHover();
        initPhotoZoom();
        initCardLoops();
        initNav();
        initFocusRing();
        initFormFocus();
        initSmoothScroll();
        initThemeToggle();
        initLightbox();
        initPageLoader();

        // Phase 2
        initToasts();
        initDropdownEnhancements();
        initFormValidation();
        initSubmitButtons();
        initMobileMenu();
        initFileUpload();
        initActiveLinkIndicator();
        initScrollAnimations();
        initHeroParallax();
        initScrollProgress();
        initNavbarScroll();
        initViewTransitions();

        // Phase 3
        initPasswordStrength();
        initMagneticHover();
        initImageReveal();
        initCounters();
        initTextReveal();
        initSegmentedControls();
        initTooltips();
        initSkeletonRemoval();

        // Re-init on HTMX swaps
        document.body.addEventListener('htmx:afterSwap', (e) => {
            if (e.detail.target) {
                const target = e.detail.target;
                target.querySelectorAll('[data-enter]').forEach(initHeroEntrance);
                target.querySelectorAll('.btn, .nav-link').forEach(initButtonInteractions);
                target.querySelectorAll('.photo-card').forEach(initPhotoZoom);
                target.querySelectorAll('.form-control, .form-select').forEach(initFormFocus);
                target.querySelectorAll('.photo-card').forEach(el => initPhotoCards.call({ target: el }));
                target.querySelectorAll('[data-scroll-animate]').forEach(el => {
                    // Re-observe for scroll animations
                    const observer = new IntersectionObserver((entries) => {
                        entries.forEach(entry => {
                            if (entry.isIntersecting) {
                                entry.target.classList.add('in-view');
                                const stagger = entry.target.dataset.stagger;
                                if (stagger) {
                                    const children = entry.target.querySelectorAll('[data-stagger-item]');
                                    children.forEach((child, i) => {
                                        child.style.transitionDelay = `${i * parseInt(stagger)}ms`;
                                        child.classList.add('in-view');
                                    });
                                }
                                observer.unobserve(entry.target);
                            }
                        });
                    }, { rootMargin: '0px 0px -10% 0px', threshold: 0.1 });
                    observer.observe(el);
                });
                target.querySelectorAll('[data-stagger]').forEach(el => {
                    const observer = new IntersectionObserver((entries) => {
                        entries.forEach(entry => {
                            if (entry.isIntersecting) {
                                entry.target.classList.add('in-view');
                                const stagger = entry.target.dataset.stagger;
                                if (stagger) {
                                    const children = entry.target.querySelectorAll('[data-stagger-item]');
                                    children.forEach((child, i) => {
                                        child.style.transitionDelay = `${i * parseInt(stagger)}ms`;
                                        child.classList.add('in-view');
                                    });
                                }
                                observer.unobserve(entry.target);
                            }
                        });
                    }, { rootMargin: '0px 0px -10% 0px', threshold: 0.1 });
                    observer.observe(el);
                });
            }
        });
    }

    init();
})();