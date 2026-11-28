"""
GhostWire Photo - Storage Utilities
===================================
Utilitários para armazenamento privado, URLs assinadas, validação.
"""
import os
import mimetypes
from io import BytesIO
from typing import Tuple, Optional

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile

from PIL import Image, ImageDraw, ImageFont


# ============================================================================
# VALIDAÇÃO DE ARQUIVOS
# ============================================================================
ALLOWED_MIME_TYPES = {
    'image/jpeg',
    'image/png', 
    'image/webp',
    'image/heic',
    'image/heif',
}

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB

# Assinaturas de arquivos (magic bytes) para validação real
FILE_SIGNATURES = {
    'image/jpeg': [b'\xFF\xD8\xFF'],
    'image/png': [b'\x89\x50\x4E\x47\x0D\x0A\x1A\x0A'],
    'image/webp': [b'\x52\x49\x46\x46'],  # RIFF header (precisa verificar WEBP depois)
    'image/heic': [b'\x00\x00\x00\x18\x66\x74\x79\x70\x68\x65\x69\x63'],  # ftypheic
    'image/heif': [b'\x00\x00\x00\x18\x66\x74\x79\x70\x68\x65\x69\x66'],  # ftypheif
}


def validate_image_file(file) -> Tuple[bool, str, Optional[str]]:
    """
    Valida arquivo de imagem: tamanho, MIME type real, assinatura.
    Returns: (is_valid, error_message, detected_mime_type)
    """
    # Tamanho
    if file.size > MAX_FILE_SIZE:
        return False, f'Arquivo muito grande. Máximo {MAX_FILE_SIZE // (1024*1024)}MB.', None
    
    # Ler primeiros bytes para detectar MIME real
    file.seek(0)
    header = file.read(32)
    file.seek(0)
    
    detected_mime = None
    for mime, signatures in FILE_SIGNATURES.items():
        for sig in signatures:
            if header.startswith(sig):
                detected_mime = mime
                break
        if detected_mime:
            break
    
    # WebP precisa de verificação extra (RIFF + WEBP)
    if not detected_mime and header.startswith(b'RIFF') and b'WEBP' in header[:16]:
        detected_mime = 'image/webp'
    
    if not detected_mime:
        return False, 'Formato de arquivo não reconhecido ou não suportado.', None
    
    if detected_mime not in ALLOWED_MIME_TYPES:
        return False, f'Tipo de arquivo não permitido: {detected_mime}', detected_mime
    
    return True, '', detected_mime


def get_image_dimensions(file) -> Tuple[Optional[int], Optional[int]]:
    """Obtém dimensões da imagem sem carregar tudo na memória."""
    try:
        file.seek(0)
        img = Image.open(file)
        width, height = img.size
        file.seek(0)
        return width, height
    except Exception:
        return None, None


# ============================================================================
# GERAÇÃO DE PRÉVIA COM MARCA-D'ÁGUA
# ============================================================================
WATERMARK_TEXT = 'GHOSTWIRE PHOTO'
WATERMARK_OPACITY = 0.15
PREVIEW_MAX_DIMENSION = 1920
PREVIEW_QUALITY = 85


def generate_preview_with_watermark(original_file, output_format='JPEG') -> ContentFile:
    """
    Gera prévia com marca-d'água diagonal repetida.
    Retorna ContentFile pronto para salvar.
    """
    original_file.seek(0)
    img = Image.open(original_file)
    
    # Converter para RGB se necessário (JPEG não suporta RGBA)
    if img.mode in ('RGBA', 'LA', 'P'):
        bg = Image.new('RGB', img.size, (255, 255, 255))
        if img.mode == 'P':
            img = img.convert('RGBA')
        bg.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
        img = bg
    elif img.mode != 'RGB':
        img = img.convert('RGB')
    
    # Redimensionar se muito grande
    if max(img.size) > PREVIEW_MAX_DIMENSION:
        img.thumbnail((PREVIEW_MAX_DIMENSION, PREVIEW_MAX_DIMENSION), Image.Resampling.LANCZOS)
    
    # Criar marca-d'água
    watermark = create_watermark_image(img.size)
    
    # Aplicar marca-d'água
    img = Image.alpha_composite(img.convert('RGBA'), watermark)
    img = img.convert('RGB')
    
    # Salvar em buffer
    buffer = BytesIO()
    save_format = 'JPEG' if output_format.upper() == 'JPG' else output_format.upper()
    img.save(buffer, format=save_format, quality=PREVIEW_QUALITY, optimize=True)
    buffer.seek(0)
    
    original_file.seek(0)
    
    return ContentFile(buffer.read())


def create_watermark_image(size: Tuple[int, int]) -> Image.Image:
    """Cria imagem RGBA com marca-d'água diagonal repetida."""
    width, height = size
    watermark = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(watermark)
    
    # Tentar usar fonte do sistema, fallback para default
    try:
        font_size = max(24, min(width, height) // 30)
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', font_size)
    except Exception:
        font = ImageFont.load_default()
    
    # Calcular tamanho do texto
    try:
        bbox = draw.textbbox((0, 0), WATERMARK_TEXT, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
    except Exception:
        text_width, text_height = font.getsize(WATERMARK_TEXT)
    
    # Cor da marca-d'água (branco com transparência)
    opacity = int(255 * WATERMARK_OPACITY)
    color = (255, 255, 255, opacity)
    
    # Desenhar repetidamente em diagonal
    spacing_x = text_width * 2.5
    spacing_y = text_height * 4
    
    for y in range(-text_height * 2, height + text_height * 2, int(spacing_y)):
        for x in range(-text_width * 2, width + text_width * 2, int(spacing_x)):
            draw.text((x, y), WATERMARK_TEXT, font=font, fill=color)
    
    return watermark


# ============================================================================
# STORAGE HELPERS
# ============================================================================
def save_original_file(event_id: int, file, filename: str) -> Tuple[str, str]:
    """
    Salva arquivo original no storage privado.
    Returns: (storage_key, saved_filename)
    """
    ext = filename.split('.')[-1].lower()
    import uuid
    storage_key = f'{settings.GHOSTWIRE_ORIGINALS_PREFIX}{event_id}/{uuid.uuid4()}.{ext}'
    
    saved_path = default_storage.save(storage_key, file)
    return saved_path, os.path.basename(saved_path)


def save_preview_file(event_id: int, content_file: ContentFile, original_filename: str) -> Tuple[str, str]:
    """
    Salva prévia no storage (pode ser bucket público/CDN).
    Returns: (storage_key, saved_filename)
    """
    ext = 'jpg'  # Prévias sempre JPEG
    import uuid
    storage_key = f'{settings.GHOSTWIRE_PREVIEWS_PREFIX}{event_id}/{uuid.uuid4()}.{ext}'
    
    saved_path = default_storage.save(storage_key, content_file)
    return saved_path, os.path.basename(saved_path)


def delete_photo_files(original_key: str, preview_key: str = ''):
    """Deleta arquivos do storage."""
    if original_key:
        try:
            default_storage.delete(original_key)
        except Exception:
            pass
    if preview_key:
        try:
            default_storage.delete(preview_key)
        except Exception:
            pass


def generate_signed_url(storage_key: str, expiry: int = 3600) -> str:
    """
    Gera URL assinada para download.
    Para S3Boto3Storage, o método url() já faz isso se AWS_QUERYSTRING_AUTH=True.
    """
    if not storage_key:
        return ''
    
    # Se estiver usando S3 com querystring_auth, url() já retorna assinada
    return default_storage.url(storage_key)
