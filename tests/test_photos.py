"""
GhostWire Photo - Photos Tests
==============================
Testes para app de fotos e storage.
"""
import pytest
from unittest.mock import patch, MagicMock
from django.test import TestCase
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
import io

from apps.photos.storage import (
    validate_image_file,
    get_image_dimensions,
    generate_preview_with_watermark,
)
from apps.photos.models import Photo


class StorageValidationTest(TestCase):
    """Testes de validação de arquivos."""
    
    def create_test_image(self, format='JPEG', size=(800, 600), color='red'):
        img = Image.new('RGB', size, color=color)
        buffer = io.BytesIO()
        img.save(buffer, format=format)
        buffer.seek(0)
        return ContentFile(buffer.read(), f'test.{format.lower()}')
    
    def test_validate_valid_jpeg(self):
        file = self.create_test_image('JPEG')
        is_valid, error, mime = validate_image_file(file)
        self.assertTrue(is_valid)
        self.assertEqual(mime, 'image/jpeg')
        self.assertEqual(error, '')
    
    def test_validate_valid_png(self):
        file = self.create_test_image('PNG')
        is_valid, error, mime = validate_image_file(file)
        self.assertTrue(is_valid)
        self.assertEqual(mime, 'image/png')
    
    def test_validate_valid_webp(self):
        file = self.create_test_image('WEBP')
        is_valid, error, mime = validate_image_file(file)
        self.assertTrue(is_valid)
        self.assertEqual(mime, 'image/webp')
    
    def test_validate_invalid_format(self):
        # Criar arquivo texto disfarçado
        file = ContentFile(b'not an image', 'test.txt')
        is_valid, error, mime = validate_image_file(file)
        self.assertFalse(is_valid)
        self.assertIn('não reconhecido', error)
    
    def test_validate_file_too_large(self):
        # 60MB > 50MB limite
        large_content = b'x' * (60 * 1024 * 1024)
        file = ContentFile(large_content, 'large.jpg')
        # Adicionar header JPEG para passar magic bytes
        file = ContentFile(b'\xFF\xD8\xFF' + large_content[3:], 'large.jpg')
        is_valid, error, mime = validate_image_file(file)
        self.assertFalse(is_valid)
        self.assertIn('muito grande', error)


class ImageDimensionsTest(TestCase):
    """Testes de obtenção de dimensões."""
    
    def test_get_dimensions_jpeg(self):
        img = Image.new('RGB', (1920, 1080), color='blue')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG')
        buffer.seek(0)
        file = ContentFile(buffer.read(), 'test.jpg')
        
        width, height = get_image_dimensions(file)
        self.assertEqual(width, 1920)
        self.assertEqual(height, 1080)
    
    def test_get_dimensions_invalid(self):
        file = ContentFile(b'invalid', 'test.jpg')
        width, height = get_image_dimensions(file)
        self.assertIsNone(width)
        self.assertIsNone(height)


class WatermarkTest(TestCase):
    """Testes de geração de prévia com marca-d'água."""
    
    def test_generate_preview_adds_watermark(self):
        img = Image.new('RGB', (1000, 800), color='green')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG')
        buffer.seek(0)
        file = ContentFile(buffer.read(), 'test.jpg')
        
        preview = generate_preview_with_watermark(file)
        
        # Verificar que é uma imagem válida
        self.assertIsInstance(preview, ContentFile)
        self.assertGreater(len(preview.read()), 0)
        
        # Verificar dimensões (mantém original se < 1920)
        file.seek(0)
        preview_img = Image.open(preview)
        self.assertEqual(preview_img.size, (1000, 800))
    
    def test_generate_preview_resizes_large(self):
        img = Image.new('RGB', (4000, 3000), color='yellow')
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG')
        buffer.seek(0)
        file = ContentFile(buffer.read(), 'large.jpg')
        
        preview = generate_preview_with_watermark(file)
        preview_img = Image.open(preview)
        
        # Deve ter sido redimensionado para max 1920
        self.assertLessEqual(max(preview_img.size), 1920)


class PhotoModelTest(TestCase):
    """Testes do modelo Photo."""

    def setUp(self):
        from apps.accounts.models import User
        from apps.events.models import Event
        from django.utils import timezone
        from datetime import timedelta

        self.user = User.objects.create_user(
            email='photo@example.com',
            name='Photographer',
            password='pass123',
            role='photographer'
        )
        self.event = Event.objects.create(
            photographer=self.user,
            title='Evento Teste',
            event_date=timezone.now().date() + timedelta(days=30),
        )

    @patch('apps.photos.tasks.generate_photo_preview.delay')
    def test_photo_creation(self, mock_delay):
        photo = Photo.objects.create(
            event=self.event,
            original_file='originals/test/test.jpg',
            original_storage_key='originals/test/test.jpg',
            filename='test.jpg',
            mime_type='image/jpeg',
            file_size=1024000,
            width=1920,
            height=1080,
            processing_status='completed',
            price=29.90,
        )
        self.assertEqual(photo.filename, 'test.jpg')
        self.assertEqual(photo.price, 29.90)
        self.assertTrue(photo.is_available)
        # Verifica que a task foi chamada (apenas se signals não desabilitados)
        if not getattr(settings, 'DISABLE_PHOTO_SIGNALS', False):
            mock_delay.assert_called_once_with(photo.pk)

    @patch('apps.photos.tasks.generate_photo_preview.delay')
    def test_photo_str(self, mock_delay):
        photo = Photo.objects.create(
            event=self.event,
            original_file='originals/test/test.jpg',
            original_storage_key='originals/test/test.jpg',
            filename='minha_foto.jpg',
            mime_type='image/jpeg',
            file_size=1024000,
        )
        self.assertIn('minha_foto.jpg', str(photo))
        self.assertIn('Evento Teste', str(photo))
        # Verifica que a task foi chamada (apenas se signals não desabilitados)
        if not getattr(settings, 'DISABLE_PHOTO_SIGNALS', False):
            mock_delay.assert_called_once_with(photo.pk)
