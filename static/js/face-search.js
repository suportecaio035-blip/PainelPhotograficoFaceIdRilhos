/**
 * GhostWire Photo - Face Search Quality Overlay
 * =============================================
 * Client-side face detection preview for selfie quality feedback.
 * Uses simple canvas analysis (no external deps) for immediate feedback.
 */
(function() {
    'use strict';

    // ========================================================================
    // CONFIGURATION
    // ========================================================================
    const CONFIG = {
        // Quality thresholds
        minBrightness: 50,      // 0-255 average brightness
        maxBrightness: 200,     // avoid overexposure
        minSharpness: 30,       // Laplacian variance threshold
        minFaceSize: 0.15,      // face should be at least 15% of image
        maxFaceSize: 0.8,       // face shouldn't exceed 80%

        // UI
        overlayColor: '#d4a843',       // amber
        overlayColorGood: '#28a745',   // green
        overlayColorWarn: '#ffc107',   // yellow
        overlayColorBad: '#dc3545',    // red
        lineWidth: 2,

        // Performance
        debounceMs: 100,
    };

    // ========================================================================
    // STATE
    // ========================================================================
    let video = null;
    let canvas = null;
    let ctx = null;
    let animationId = null;
    let isAnalyzing = false;
    let lastResult = null;

    // ========================================================================
    // UTILITY FUNCTIONS
    // ========================================================================
    function debounce(fn, ms) {
        let timer;
        return (...args) => {
            clearTimeout(timer);
            timer = setTimeout(() => fn(...args), ms);
        };
    }

    function getLuminance(r, g, b) {
        return 0.299 * r + 0.587 * g + 0.114 * b;
    }

    function calculateBrightness(imageData) {
        const data = imageData.data;
        let sum = 0;
        for (let i = 0; i < data.length; i += 4) {
            sum += getLuminance(data[i], data[i + 1], data[i + 2]);
        }
        return sum / (data.length / 4);
    }

    function calculateSharpness(imageData) {
        // Simplified Laplacian variance for sharpness
        const data = imageData.data;
        const width = imageData.width;
        const height = imageData.height;
        const gray = new Float32Array(width * height);

        for (let i = 0, j = 0; i < data.length; i += 4, j++) {
            gray[j] = getLuminance(data[i], data[i + 1], data[i + 2]);
        }

        // Laplacian kernel: [[0,1,0],[1,-4,1],[0,1,0]]
        let sum = 0;
        let sumSq = 0;
        let count = 0;

        for (let y = 1; y < height - 1; y++) {
            for (let x = 1; x < width - 1; x++) {
                const idx = y * width + x;
                const laplacian =
                    gray[idx - width] +     // top
                    gray[idx + width] +     // bottom
                    gray[idx - 1] +         // left
                    gray[idx + 1] -         // right
                    4 * gray[idx];          // center

                sum += laplacian;
                sumSq += laplacian * laplacian;
                count++;
            }
        }

        const mean = sum / count;
        const variance = (sumSq / count) - (mean * mean);
        return Math.sqrt(Math.max(0, variance));
    }

    function simpleFaceDetect(imageData) {
        """
        Very simple skin-tone based face region detection.
        Not a real face detector, but gives rough feedback on framing.
        Returns { found: boolean, x, y, width, height, confidence }
        """
        const data = imageData.data;
        const width = imageData.width;
        const height = imageData.height;

        // Sample skin-tone pixels (simplified)
        let skinPixels = [];
        const stride = Math.max(1, Math.floor(Math.min(width, height) / 80));

        for (let y = 0; y < height; y += stride) {
            for (let x = 0; x < width; x += stride) {
                const idx = (y * width + x) * 4;
                const r = data[idx];
                const g = data[idx + 1];
                const b = data[idx + 2];

                // Simple skin tone heuristic (RGB space)
                // Skin tends to have R > G > B with certain ratios
                if (r > 95 && g > 40 && b > 20 &&
                    Math.max(r, g, b) - Math.min(r, g, b) > 15 &&
                    Math.abs(r - g) > 15 && r > g && r > b) {
                    skinPixels.push({ x, y });
                }
            }
        }

        if (skinPixels.length < 20) {
            return { found: false };
        }

        // Find bounding box of skin pixels
        let minX = width, minY = height, maxX = 0, maxY = 0;
        for (const p of skinPixels) {
            minX = Math.min(minX, p.x);
            minY = Math.min(minY, p.y);
            maxX = Math.max(maxX, p.x);
            maxY = Math.max(maxY, p.y);
        }

        const faceWidth = maxX - minX;
        const faceHeight = maxY - minY;
        const faceArea = faceWidth * faceHeight;
        const imageArea = width * height;
        const faceRatio = faceArea / imageArea;

        return {
            found: true,
            x: minX,
            y: minY,
            width: faceWidth,
            height: faceHeight,
            ratio: faceRatio,
            confidence: Math.min(1, skinPixels.length / 200)
        };
    }

    // ========================================================================
    // QUALITY ANALYSIS
    // ========================================================================
    function analyzeFrame() {
        if (!video || !canvas || !ctx || video.readyState < 2) return;

        // Draw current video frame to canvas
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        ctx.drawImage(video, 0, 0);

        const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);

        // Calculate metrics
        const brightness = calculateBrightness(imageData);
        const sharpness = calculateSharpness(imageData);
        const face = simpleFaceDetect(imageData);

        // Evaluate quality
        const checks = {
            brightness: {
                value: brightness,
                pass: brightness >= CONFIG.minBrightness && brightness <= CONFIG.maxBrightness,
                label: 'Iluminação',
                detail: brightness < CONFIG.minBrightness ? 'Muito escuro' :
                        brightness > CONFIG.maxBrightness ? 'Muito claro' : 'OK'
            },
            sharpness: {
                value: sharpness,
                pass: sharpness >= CONFIG.minSharpness,
                label: 'Nitidez',
                detail: sharpness < CONFIG.minSharpness ? 'Desfocada' : 'OK'
            },
            faceSize: {
                value: face.found ? face.ratio : 0,
                pass: face.found && face.ratio >= CONFIG.minFaceSize && face.ratio <= CONFIG.maxFaceSize,
                label: 'Enquadramento',
                detail: !face.found ? 'Rosto não detectado' :
                        face.ratio < CONFIG.minFaceSize ? 'Muito longe' :
                        face.ratio > CONFIG.maxFaceSize ? 'Muito perto' : 'OK'
            },
            faceDetected: {
                value: face.found ? 1 : 0,
                pass: face.found,
                label: 'Detecção facial',
                detail: face.found ? 'Rosto detectado' : 'Nenhum rosto'
            }
        };

        const allPass = Object.values(checks).every(c => c.pass);

        lastResult = { checks, face, allPass, brightness, sharpness };
        return lastResult;
    }

    // ========================================================================
    // UI RENDERING
    // ========================================================================
    function drawOverlay(result) {
        if (!canvas || !ctx || !result) return;

        const w = canvas.width;
        const h = canvas.height;

        // Clear previous overlay
        ctx.clearRect(0, 0, w, h);

        // Draw video frame again
        ctx.drawImage(video, 0, 0);

        if (!result.face.found) {
            // Draw center guide oval
            ctx.strokeStyle = CONFIG.overlayColorWarn;
            ctx.lineWidth = CONFIG.lineWidth;
            ctx.setLineDash([10, 5]);
            ctx.beginPath();
            ctx.ellipse(w / 2, h / 2, w * 0.3, h * 0.4, 0, 0, Math.PI * 2);
            ctx.stroke();
            ctx.setLineDash([]);

            // Center text
            ctx.fillStyle = CONFIG.overlayColorWarn;
            ctx.font = '14px system-ui';
            ctx.textAlign = 'center';
            ctx.fillText('Posicione seu rosto no oval', w / 2, h / 2 + h * 0.45);
            return;
        }

        // Draw face bounding box
        const fx = result.face.x;
        const fy = result.face.y;
        const fw = result.face.width;
        const fh = result.face.height;

        const color = result.allPass ? CONFIG.overlayColorGood : CONFIG.overlayColorWarn;
        ctx.strokeStyle = color;
        ctx.lineWidth = CONFIG.lineWidth + 1;
        ctx.strokeRect(fx, fy, fw, fh);

        // Corner indicators
        const cornerSize = 20;
        ctx.beginPath();
        // Top-left
        ctx.moveTo(fx, fy + cornerSize);
        ctx.lineTo(fx, fy);
        ctx.lineTo(fx + cornerSize, fy);
        // Top-right
        ctx.moveTo(fx + fw - cornerSize, fy);
        ctx.lineTo(fx + fw, fy);
        ctx.lineTo(fx + fw, fy + cornerSize);
        // Bottom-left
        ctx.moveTo(fx, fy + fh - cornerSize);
        ctx.lineTo(fx, fy + fh);
        ctx.lineTo(fx + cornerSize, fy + fh);
        // Bottom-right
        ctx.moveTo(fx + fw - cornerSize, fy + fh);
        ctx.lineTo(fx + fw, fy + fh);
        ctx.lineTo(fx + fw, fy + fh - cornerSize);
        ctx.stroke();

        // Quality badges
        let badgeY = fy - 10;
        for (const [key, check] of Object.entries(result.checks)) {
            if (key === 'faceDetected') continue;

            const badgeColor = check.pass ? CONFIG.overlayColorGood : CONFIG.overlayColorBad;
            const badgeText = `${check.label}: ${check.detail}`;

            ctx.font = '12px system-ui';
            const textWidth = ctx.measureText(badgeText).width;
            const padding = 8;

            ctx.fillStyle = badgeColor;
            ctx.fillRect(fx, badgeY - 20, textWidth + padding * 2, 20);
            ctx.fillStyle = '#0d1117';
            ctx.fillText(badgeText, fx + padding, badgeY - 5);

            badgeY -= 24;
        }
    }

    function updateQualityPanel(result) {
        const panel = document.getElementById('quality-panel');
        if (!panel || !result) return;

        let html = '<div class="quality-checks">';
        for (const [key, check] of Object.entries(result.checks)) {
            const icon = check.pass ?
                '<i class="bi bi-check-circle-fill text-success"></i>' :
                '<i class="bi bi-x-circle-fill text-danger"></i>';
            html += `
                <div class="quality-check d-flex align-items-center gap-2 mb-1">
                    ${icon}
                    <span class="small">${check.label}: <strong>${check.detail}</strong></span>
                </div>
            `;
        }
        html += '</div>';

        if (result.allPass) {
            html += '<div class="alert alert-success small mb-0"><i class="bi bi-check-circle me-1"></i>Selfie pronta para busca!</div>';
        } else {
            html += '<div class="alert alert-warning small mb-0"><i class="bi bi-exclamation-triangle me-1"></i>Ajuste a selfie para melhor resultado</div>';
        }

        panel.innerHTML = html;
    }

    // ========================================================================
    // MAIN LOOP
    // ========================================================================
    function analysisLoop() {
        if (!isAnalyzing) return;

        const result = analyzeFrame();
        if (result) {
            drawOverlay(result);
            updateQualityPanel(result);
        }

        animationId = requestAnimationFrame(analysisLoop);
    }

    // ========================================================================
    // PUBLIC API
    // ========================================================================
    window.GWFaceSearch = {
        init: function(videoEl, canvasEl, qualityPanelEl) {
            video = videoEl;
            canvas = canvasEl;
            ctx = canvas.getContext('2d');

            // Set canvas size to match video
            const resize = () => {
                if (video.videoWidth && video.videoHeight) {
                    canvas.width = video.videoWidth;
                    canvas.height = video.videoHeight;
                }
            };
            video.addEventListener('loadedmetadata', resize);
            video.addEventListener('resize', resize);

            // Start analysis when video plays
            video.addEventListener('play', () => {
                isAnalyzing = true;
                analysisLoop();
            });
            video.addEventListener('pause', () => {
                isAnalyzing = false;
                if (animationId) cancelAnimationFrame(animationId);
            });
        },

        stop: function() {
            isAnalyzing = false;
            if (animationId) cancelAnimationFrame(animationId);
        },

        getLastResult: function() {
            return lastResult;
        },

        analyzeStaticImage: function(imgEl, qualityPanelEl) {
            // For file input preview (non-camera)
            const tempCanvas = document.createElement('canvas');
            const tempCtx = tempCanvas.getContext('2d');
            tempCanvas.width = imgEl.naturalWidth || imgEl.width;
            tempCanvas.height = imgEl.naturalHeight || imgEl.height;
            tempCtx.drawImage(imgEl, 0, 0);

            const imageData = tempCtx.getImageData(0, 0, tempCanvas.width, tempCanvas.height);

            const brightness = calculateBrightness(imageData);
            const sharpness = calculateSharpness(imageData);
            const face = simpleFaceDetect(imageData);

            const checks = {
                brightness: {
                    value: brightness,
                    pass: brightness >= CONFIG.minBrightness && brightness <= CONFIG.maxBrightness,
                    label: 'Iluminação',
                    detail: brightness < CONFIG.minBrightness ? 'Muito escuro' :
                            brightness > CONFIG.maxBrightness ? 'Muito claro' : 'OK'
                },
                sharpness: {
                    value: sharpness,
                    pass: sharpness >= CONFIG.minSharpness,
                    label: 'Nitidez',
                    detail: sharpness < CONFIG.minSharpness ? 'Desfocada' : 'OK'
                },
                faceSize: {
                    value: face.found ? face.ratio : 0,
                    pass: face.found && face.ratio >= CONFIG.minFaceSize && face.ratio <= CONFIG.maxFaceSize,
                    label: 'Enquadramento',
                    detail: !face.found ? 'Rosto não detectado' :
                            face.ratio < CONFIG.minFaceSize ? 'Muito longe' :
                            face.ratio > CONFIG.maxFaceSize ? 'Muito perto' : 'OK'
                },
                faceDetected: {
                    value: face.found ? 1 : 0,
                    pass: face.found,
                    label: 'Detecção facial',
                    detail: face.found ? 'Rosto detectado' : 'Nenhum rosto'
                }
            };

            const allPass = Object.values(checks).every(c => c.pass);
            const result = { checks, face, allPass, brightness, sharpness };

            // Draw on a canvas overlay if provided
            const overlayCanvas = document.getElementById('selfie-overlay');
            if (overlayCanvas) {
                const octx = overlayCanvas.getContext('2d');
                overlayCanvas.width = tempCanvas.width;
                overlayCanvas.height = tempCanvas.height;
                octx.drawImage(imgEl, 0, 0);

                if (face.found) {
                    const fx = face.x, fy = face.y, fw = face.width, fh = face.height;
                    const color = allPass ? CONFIG.overlayColorGood : CONFIG.overlayColorWarn;
                    octx.strokeStyle = color;
                    octx.lineWidth = 3;
                    octx.strokeRect(fx, fy, fw, fh);
                }
            }

            if (qualityPanelEl) {
                updateQualityPanel(result);
            }

            return result;
        }
    };

})();