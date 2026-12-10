"""
GhostWire Photo - Photos Views
==============================
Views para upload, listagem, gerenciamento de fotos.
"""
import json
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import ListView
from django.utils.translation import gettext_lazy as _
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from apps.events.models import Event
from apps.photos.models import Photo, PhotoBatch
from apps.photos.services import PhotoUploadService, PhotoProcessingService, PhotoDeletionService
from apps.photos.storage import validate_image_file


class PhotographerOwnershipMixin(UserPassesTestMixin):
    def test_func(self):
        event = self.get_event()
        user = self.request.user
        return user.is_admin or (user.is_photographer and event.photographer_id == user.id)

    def get_event(self):
        if hasattr(self, 'event'):
            return self.event
        if 'event_pk' in self.kwargs:
            self.event = get_object_or_404(Event, pk=self.kwargs['event_pk'])
        elif 'pk' in self.kwargs:
            photo = get_object_or_404(Photo, pk=self.kwargs['pk'])
            self.event = photo.event
        return self.event

    def handle_no_permission(self):
        # Se usuário não está autenticado, delega para LoginRequiredMixin
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        # Se está autenticado mas não tem permissão, mostra erro
        messages.error(self.request, _('Acesso negado.'))
        return redirect('events:event_list')


class PhotoUploadView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Upload múltiplo de fotos para um evento."""
    template_name = 'photos/photo_upload.html'

    @method_decorator(ratelimit(key='user', rate='20/m', method='GET', block=True))
    def get(self, request, event_pk):
        event = self.get_event()
        batches = event.upload_batches.all()[:10]

        return render(request, self.template_name, {
            'event': event,
            'batches': batches,
            'max_file_size_mb': 50,
            'allowed_types': 'JPG, PNG, WebP, HEIC',
        })

    @method_decorator(ratelimit(key='user', rate='20/m', method='POST', block=True))
    def post(self, request, event_pk):
        event = self.get_event()
        files = request.FILES.getlist('files')

        if not files:
            return JsonResponse({'success': False, 'error': 'Nenhum arquivo enviado'}, status=400)

        # Validar cada arquivo rapidamente
        valid_files = []
        errors = []

        for file in files:
            is_valid, error, mime_type = validate_image_file(file)
            if is_valid:
                valid_files.append(file)
            else:
                errors.append({'file': file.name, 'error': error})

        if not valid_files:
            return JsonResponse({
                'success': False,
                'error': 'Nenhum arquivo válido',
                'errors': errors
            }, status=400)

        # Processar upload
        service = PhotoUploadService(event, request.user)
        success, failed, process_errors = service.process_uploaded_files(valid_files)

        all_errors = errors + process_errors

        return JsonResponse({
            'success': success > 0,
            'uploaded': success,
            'failed': failed + len(errors),
            'batch_id': service.batch.pk if service.batch else None,
            'errors': all_errors,
            'redirect_url': str(event.get_absolute_url()) if success > 0 else None,
        })


class PhotoListView(LoginRequiredMixin, PhotographerOwnershipMixin, ListView):
    """Lista de fotos do evento (para fotógrafo)."""
    model = Photo
    template_name = 'photos/photo_list.html'
    context_object_name = 'photos'
    paginate_by = 24

    @method_decorator(ratelimit(key='user', rate='30/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        event = self.get_event()
        queryset = event.photos.select_related('gallery').order_by('-created_at')

        # Filtros
        status = self.request.GET.get('status')
        if status:
            queryset = queryset.filter(processing_status=status)

        gallery = self.request.GET.get('gallery')
        if gallery:
            queryset = queryset.filter(gallery_id=gallery)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        event = self.get_event()
        context['event'] = event
        context['galleries'] = event.galleries.all()
        context['status_choices'] = Photo.ProcessingStatus.choices
        context['current_status'] = self.request.GET.get('status', '')
        context['current_gallery'] = self.request.GET.get('gallery', '')
        return context


class PhotoDetailView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Detalhe da foto."""
    template_name = 'photos/photo_detail.html'

    @method_decorator(ratelimit(key='user', rate='30/m', method='GET', block=True))
    def get(self, request, pk):
        photo = get_object_or_404(Photo.objects.select_related('event', 'gallery'), pk=pk)
        self.event = photo.event  # Para o mixin

        return render(request, self.template_name, {
            'photo': photo,
            'event': photo.event,
        })


class PhotoDeleteView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Excluir foto."""

    @method_decorator(ratelimit(key='user', rate='10/m', method='POST', block=True))
    def post(self, request, pk):
        photo = get_object_or_404(Photo, pk=pk)
        self.event = photo.event

        event_pk = photo.event.pk
        success = PhotoDeletionService.delete_photo(photo)

        if success:
            messages.success(request, _('Foto excluída com sucesso.'))
        else:
            messages.error(request, _('Erro ao excluir foto.'))

        if request.headers.get('HX-Request'):
            return JsonResponse({'success': success})

        return redirect('photos:photo_list', event_pk=event_pk)


class PhotoBatchStatusView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Status do lote de upload (para polling)."""

    @method_decorator(ratelimit(key='user', rate='60/m', method='GET', block=True))
    def get(self, request, event_pk, batch_pk):
        event = self.get_event()
        batch = get_object_or_404(PhotoBatch, pk=batch_pk, event=event)

        return JsonResponse({
            'batch_id': batch.pk,
            'status': batch.status,
            'total': batch.total_files,
            'processed': batch.processed_files,
            'failed': batch.failed_files,
            'progress': (batch.processed_files / batch.total_files * 100) if batch.total_files > 0 else 0,
        })


class PhotoReprocessView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Reprocessar foto (prévia + facial)."""

    @method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True))
    def post(self, request, pk):
        photo = get_object_or_404(Photo, pk=pk)
        self.event = photo.event

        # Resetar status
        photo.processing_status = Photo.ProcessingStatus.GENERATING_PREVIEW
        photo.processing_error = ''
        photo.save(update_fields=['processing_status', 'processing_error', 'updated_at'])

        # Disparar tarefas assíncronas
        from apps.photos.tasks import generate_photo_preview
        from apps.recognition.tasks import process_photo_faces

        generate_photo_preview.delay(photo.pk)
        process_photo_faces.delay(photo.pk)

        messages.success(request, _('Reprocessamento iniciado.'))

        if request.headers.get('HX-Request'):
            return JsonResponse({'success': True})

        return redirect('photos:photo_detail', pk=photo.pk)


class PhotoPriceUpdateView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Atualizar preço da foto (AJAX)."""

    @method_decorator(ratelimit(key='user', rate='20/m', method='POST', block=True))
    def post(self, request, pk):
        photo = get_object_or_404(Photo, pk=pk)
        self.event = photo.event

        try:
            price = request.POST.get('price')
            if price is not None:
                photo.price = price
                photo.save(update_fields=['price', 'updated_at'])
                return JsonResponse({'success': True, 'price': str(photo.price)})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=400)

        return JsonResponse({'success': False, 'error': 'Preço não fornecido'}, status=400)


class PhotoBulkDeleteView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Excluir múltiplas fotos em lote."""

    @method_decorator(ratelimit(key='user', rate='10/m', method='POST', block=True))
    def post(self, request, event_pk):
        event = self.get_event()
        photo_ids = request.POST.getlist('photo_ids')

        if not photo_ids:
            return JsonResponse({'success': False, 'error': 'Nenhuma foto selecionada'}, status=400)

        photos = Photo.objects.filter(pk__in=photo_ids, event=event)
        deleted_count = 0
        errors = []

        for photo in photos:
            success = PhotoDeletionService.delete_photo(photo)
            if success:
                deleted_count += 1
            else:
                errors.append(f'Erro ao excluir {photo.filename}')

        return JsonResponse({
            'success': True,
            'deleted_count': deleted_count,
            'errors': errors,
            'message': f'{deleted_count} foto(s) excluída(s) com sucesso.'
        })


class PhotoBulkPriceUpdateView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Atualizar preço de múltiplas fotos em lote."""

    @method_decorator(ratelimit(key='user', rate='20/m', method='POST', block=True))
    def post(self, request, event_pk):
        event = self.get_event()
        photo_ids = request.POST.getlist('photo_ids')
        price = request.POST.get('price')

        if not photo_ids:
            return JsonResponse({'success': False, 'error': 'Nenhuma foto selecionada'}, status=400)

        if price is None or price == '':
            return JsonResponse({'success': False, 'error': 'Preço não fornecido'}, status=400)

        try:
            price = float(price)
            if price < 0:
                return JsonResponse({'success': False, 'error': 'Preço não pode ser negativo'}, status=400)
        except ValueError:
            return JsonResponse({'success': False, 'error': 'Preço inválido'}, status=400)

        photos = Photo.objects.filter(pk__in=photo_ids, event=event)
        updated_count = photos.update(price=price, updated_at=timezone.now())

        return JsonResponse({
            'success': True,
            'updated_count': updated_count,
            'price': str(price),
            'message': f'Preço atualizado para {updated_count} foto(s).'
        })


class PhotoBulkGalleryUpdateView(LoginRequiredMixin, PhotographerOwnershipMixin, View):
    """Mover múltiplas fotos para galeria em lote."""

    @method_decorator(ratelimit(key='user', rate='20/m', method='POST', block=True))
    def post(self, request, event_pk):
        event = self.get_event()
        photo_ids = request.POST.getlist('photo_ids')
        gallery_id = request.POST.get('gallery_id')

        if not photo_ids:
            return JsonResponse({'success': False, 'error': 'Nenhuma foto selecionada'}, status=400)

        # gallery_id pode ser vazio para "sem galeria"
        gallery = None
        if gallery_id:
            try:
                gallery = event.galleries.get(pk=gallery_id)
            except Exception:
                return JsonResponse({'success': False, 'error': 'Galeria não encontrada'}, status=400)

        photos = Photo.objects.filter(pk__in=photo_ids, event=event)
        updated_count = photos.update(gallery=gallery, updated_at=timezone.now())

        gallery_name = gallery.name if gallery else 'Sem galeria'
        return JsonResponse({
            'success': True,
            'updated_count': updated_count,
            'gallery_name': gallery_name,
            'message': f'{updated_count} foto(s) movida(s) para "{gallery_name}".'
        })
