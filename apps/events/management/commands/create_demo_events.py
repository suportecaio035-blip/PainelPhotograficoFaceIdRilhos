"""
Cria 2 eventos de demonstração com fotos da pasta local.
Uso: python manage.py create_demo_events
"""
import os
import shutil
from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.core.files import File
from django.conf import settings
from django.utils import timezone

from apps.events.models import Event
from apps.photos.models import Photo
from apps.accounts.models import User


class Command(BaseCommand):
    help = 'Cria 2 eventos demo com fotos da pasta Pictures/Aeteria/imagem/pos ruptura/'

    def add_arguments(self, parser):
        parser.add_argument(
            '--source-dir',
            default='/home/caio/Pictures/Aeteria/imagem/pos ruptura',
            help='Diretório com as imagens de origem',
        )
        parser.add_argument(
            '--photographer-email',
            default='fotografo@rilhos.com',
            help='Email do fotógrafo dono dos eventos',
        )

    def handle(self, *args, **options):
        source_dir = options['source_dir']
        photographer_email = options['photographer_email']

        # Verifica fotógrafo
        try:
            photographer = User.objects.get(email=photographer_email)
        except User.DoesNotExist:
            self.stderr.write(f'❌ Fotógrafo {photographer_email} não encontrado')
            return

        # Lista arquivos de imagem válidos
        valid_extensions = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif'}
        all_files = []
        for f in sorted(os.listdir(source_dir)):
            ext = os.path.splitext(f)[1].lower()
            if ext in valid_extensions and not f.startswith('.'):
                full_path = os.path.join(source_dir, f)
                if os.path.isfile(full_path):
                    all_files.append((f, full_path))

        if not all_files:
            self.stderr.write('❌ Nenhuma imagem válida encontrada')
            return

        self.stdout.write(f'📁 Encontradas {len(all_files)} imagens')

        # Divide em 2 grupos
        mid = len(all_files) // 2
        group1 = all_files[:mid]
        group2 = all_files[mid:]

        # Dados dos eventos
        events_data = [
            {
                'title': 'Festival Aether — Noite de Ruptura',
                'description': (
                    'Uma noite de música eletrônica experimental e artes visuais imersivas. '
                    'O Festival Aether reuniu artistas da cena underground para uma experiência '
                    'sensorial única, onde som e imagem se fundiram em performances ao vivo. '
                    'Capturei os momentos de maior intensidade — a quebra do padrão, a ruptura '
                    'do esperado, a energia coletiva pulsando no escuro.'
                ),
                'event_date': date.today() - timedelta(days=15),
                'images': group1,
            },
            {
                'title': 'Ensaio Conceitual — Fragmentos do Abismo',
                'description': (
                    'Sessão fotográfica conceitual explorando temas de fragmentação, identidade '
                    'e reconstrução. Cada imagem é um fragmento de uma narrativa maior — o abismo '
                    'entre quem somos e quem poderíamos ser. Luz, sombra e textura compõem um '
                    'diálogo visual sobre os espaços internos que habitamos.'
                ),
                'event_date': date.today() - timedelta(days=30),
                'images': group2,
            },
        ]

        for i, evt_data in enumerate(events_data, 1):
            self.stdout.write(f'\n📅 Criando evento {i}: {evt_data["title"]}')

            # Cria evento
            event = Event.objects.create(
                photographer=photographer,
                title=evt_data['title'],
                description=evt_data['description'],
                event_date=evt_data['event_date'],
                is_published=True,
                published_at=timezone.now(),
                facial_recognition_enabled=True,
                processing_status=Event.ProcessingStatus.COMPLETED,
                processing_completed_at=timezone.now(),
            )
            event.ensure_facial_password()
            self.stdout.write(f'   ✅ Evento criado (ID: {event.pk})')

            # Cria fotos
            cover_photo = None
            for j, (filename, filepath) in enumerate(evt_data['images']):
                self.stdout.write(f'   📸 Processando {filename}...')

                # Copia para media root temporário para upload
                import uuid
                ext = os.path.splitext(filename)[1].lower()
                unique_name = f'{uuid.uuid4()}{ext}'
                temp_path = os.path.join(settings.MEDIA_ROOT, 'temp', unique_name)
                os.makedirs(os.path.dirname(temp_path), exist_ok=True)
                shutil.copy2(filepath, temp_path)

                # Cria Photo
                with open(temp_path, 'rb') as f:
                    photo = Photo.objects.create(
                        event=event,
                        filename=filename,
                        mime_type=self._get_mime_type(ext),
                        file_size=os.path.getsize(temp_path),
                        processing_status=Photo.ProcessingStatus.COMPLETED,
                        processing_completed_at=timezone.now(),
                        is_available=True,
                        price=25.00,
                    )
                    # Salva arquivo original
                    photo.original_file.save(unique_name, File(f), save=True)
                    photo.original_storage_key = photo.original_file.name
                    photo.save()

                # Primeira foto vira capa
                if j == 0:
                    cover_photo = photo

                # Limpa temp
                os.remove(temp_path)
                self.stdout.write(f'      ✅ Foto {j+1} criada')

            # Define capa
            if cover_photo:
                event.cover_image = cover_photo
                event.save(update_fields=['cover_image'])
                self.stdout.write(f'   🎨 Capa definida: {cover_photo.filename}')

            self.stdout.write(f'   🎉 Evento "{event.title}" publicado com {event.photo_count} fotos')

        self.stdout.write(self.style.SUCCESS('\n✅ Dois eventos demo criados com sucesso!'))

    def _get_mime_type(self, ext):
        mapping = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.webp': 'image/webp',
            '.heic': 'image/heic',
            '.heif': 'image/heif',
        }
        return mapping.get(ext.lower(), 'image/jpeg')