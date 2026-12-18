"""
GhostWire Photo - Events Views
==============================
Views para listagem, detalhe, CRUD de eventos.
"""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from django.utils.translation import gettext_lazy as _
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from .models import Event, Gallery


class PhotographerOwnershipMixin(UserPassesTestMixin):
    """Garante que o usuário é o fotógrafo do evento (ou admin)."""

    def test_func(self):
        event = self.get_object()
        user = self.request.user
        return user.is_admin or (user.is_photographer and event.photographer_id == user.id)

    def handle_no_permission(self):
        # Se usuário não está autenticado, delega para LoginRequiredMixin
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        # Se está autenticado mas não tem permissão, mostra erro
        messages.error(self.request, _('Você não tem permissão para acessar este evento.'))
        return redirect('events:event_list')


class EventListView(ListView):
    """Lista pública de eventos publicados."""
    model = Event
    template_name = 'events/event_list.html'
    context_object_name = 'events'
    paginate_by = 12

    @method_decorator(ratelimit(key='ip', rate='30/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        queryset = Event.objects.filter(
            is_published=True,
            processing_status__in=[Event.ProcessingStatus.COMPLETED, Event.ProcessingStatus.PARTIAL]
        ).select_related('photographer', 'cover_image').annotate(
            completed_photo_count=Count('photos', filter=Q(photos__processing_status='completed'))
        )

        # Filtros
        search = self.request.GET.get('q')
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(description__icontains=search)
            )

        return queryset.order_by('-event_date', '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context


class EventDetailView(DetailView):
    """Detalhe do evento (público se publicado, privado se fotógrafo/admin)."""
    model = Event
    template_name = 'events/event_detail.html'
    context_object_name = 'event'

    @method_decorator(ratelimit(key='ip', rate='30/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        user = self.request.user
        if user.is_authenticated and (user.is_photographer or user.is_admin):
            return Event.objects.select_related('photographer', 'cover_image').prefetch_related('galleries')
        return Event.objects.filter(
            is_published=True,
            processing_status__in=[Event.ProcessingStatus.COMPLETED, Event.ProcessingStatus.PARTIAL]
        ).select_related('photographer', 'cover_image').prefetch_related('galleries')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        event = self.object
        context['can_manage'] = self.request.user.is_authenticated and (
            self.request.user.is_admin or
            (self.request.user.is_photographer and event.photographer_id == self.request.user.id)
        )
        context['galleries'] = event.galleries.filter(is_public=True).order_by('order')
        return context


class EventCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """Criar novo evento."""
    model = Event
    template_name = 'events/event_form.html'
    fields = ['title', 'description', 'event_date', 'cover_image']
    success_url = reverse_lazy('accounts:photographer_dashboard')

    @method_decorator(ratelimit(key='user', rate='10/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True))
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def test_func(self):
        return self.request.user.is_photographer or self.request.user.is_admin

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # Filtrar cover_image para mostrar apenas fotos do fotógrafo
        from apps.photos.models import Photo
        form.fields['cover_image'].queryset = Photo.objects.filter(
            event__photographer=self.request.user,
            processing_status='completed'
        ).order_by('-created_at')
        form.fields['cover_image'].required = False
        form.fields['cover_image'].empty_label = '— Nenhuma (será a primeira foto processada) —'
        return form

    def form_valid(self, form):
        form.instance.photographer = self.request.user
        messages.success(self.request, _('Evento criado com sucesso! Agora adicione as fotos.'))
        return super().form_valid(form)

    def handle_no_permission(self):
        # Se usuário não está autenticado, delega para LoginRequiredMixin
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        # Se está autenticado mas não tem permissão, mostra erro
        messages.error(self.request, _('Apenas fotógrafos podem criar eventos.'))
        return redirect('events:event_list')


class EventUpdateView(LoginRequiredMixin, PhotographerOwnershipMixin, UpdateView):
    """Editar evento."""
    model = Event
    template_name = 'events/event_form.html'
    fields = ['title', 'description', 'event_date', 'cover_image']

    @method_decorator(ratelimit(key='user', rate='10/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True))
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        from apps.photos.models import Photo
        form.fields['cover_image'].queryset = Photo.objects.filter(
            event=self.object,
            processing_status='completed'
        ).order_by('-created_at')
        form.fields['cover_image'].required = False
        form.fields['cover_image'].empty_label = '— Nenhuma —'
        return form

    def get_success_url(self):
        return self.object.get_absolute_url()

    def form_valid(self, form):
        messages.success(self.request, _('Evento atualizado com sucesso!'))
        return super().form_valid(form)


class EventDeleteView(LoginRequiredMixin, PhotographerOwnershipMixin, DeleteView):
    """Excluir evento."""
    model = Event
    template_name = 'events/event_confirm_delete.html'
    success_url = reverse_lazy('accounts:photographer_dashboard')

    @method_decorator(ratelimit(key='user', rate='5/m', method='GET', block=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @method_decorator(ratelimit(key='user', rate='3/m', method='POST', block=True))
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        messages.success(request, _('Evento excluído com sucesso.'))
        return super().delete(request, *args, **kwargs)


class EventPublishView(LoginRequiredMixin, PhotographerOwnershipMixin, DetailView):
    """Publicar evento."""
    model = Event

    @method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True))
    def post(self, request, *args, **kwargs):
        event = self.get_object()
        if event.publish():
            messages.success(request, _('Evento publicado com sucesso!'))
        else:
            messages.error(request, _('Não foi possível publicar. Verifique se há fotos processadas.'))
        return redirect(event.get_absolute_url())


class EventUnpublishView(LoginRequiredMixin, PhotographerOwnershipMixin, DetailView):
    """Despublicar evento."""
    model = Event

    @method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True))
    def post(self, request, *args, **kwargs):
        event = self.get_object()
        event.unpublish()
        messages.success(request, _('Evento despublicado.'))
        return redirect(event.get_absolute_url())


# View pública para participantes (busca facial)
@ratelimit(key='ip', rate='20/m', method='GET', block=True)
def event_public_view(request, pk):
    """Página pública do evento para busca facial ou galeria.

    Requer autenticação para eventos com reconhecimento facial ativo.
    Para modo galeria (facial desativado), mostra apenas galerias públicas.
    """
    event = get_object_or_404(
        Event,
        pk=pk,
        is_published=True,
        processing_status__in=[Event.ProcessingStatus.COMPLETED, Event.ProcessingStatus.PARTIAL]
    )

    # Verifica se reconhecimento facial está ativo
    if event.facial_recognition_enabled:
        # Requer autenticação para busca facial (protege dados biométricos)
        if not request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login
            return redirect_to_login(
                request.get_full_path(),
                reverse('account_login')
            )
        # Template com busca facial
        template = 'events/event_public.html'
        context = {
            'event': event,
            'privacy_version': getattr(request, 'privacy_version', None),
        }
    else:
        # Template com galeria de fotos (sem busca facial)
        # Só mostra galerias marcadas como públicas
        template = 'events/event_public_gallery.html'
        galleries = event.galleries.filter(is_public=True).order_by('order')
        gallery_data = []
        for gallery in galleries:
            photos = gallery.photos.filter(processing_status='completed')
            if photos.exists():
                gallery_data.append({
                    'gallery': gallery,
                    'photos': photos,
                })
        # Fotos sem galeria - só mostra se não há galerias ou se usuário autenticado
        unassigned_photos = event.photos.filter(processing_status='completed', gallery__isnull=True)
        if not request.user.is_authenticated and galleries.exists():
            # Se tem galerias públicas, não mostra fotos sem galeria para anônimos
            unassigned_photos = unassigned_photos.none()

        context = {
            'event': event,
            'gallery_data': gallery_data,
            'unassigned_photos': unassigned_photos,
            'privacy_version': getattr(request, 'privacy_version', None),
        }

    return render(request, template, context)


@method_decorator(ratelimit(key='user', rate='10/m', method='POST', block=True), name='post')
class EventToggleFacialRecognitionView(LoginRequiredMixin, PhotographerOwnershipMixin, DetailView):
    """Alternar reconhecimento facial do evento (requer senha)."""
    model = Event

    def post(self, request, *args, **kwargs):
        event = self.get_object()
        # Garantir que existe senha padrão se não houver
        event.ensure_facial_password()
        password = request.POST.get('facial_recognition_password', '')

        if event.toggle_facial_recognition(password):
            status = 'ativado' if event.facial_recognition_enabled else 'desativado'
            messages.success(request, f'Reconhecimento facial {status} com sucesso!')
        else:
            messages.error(request, 'Senha incorreta. Não foi possível alterar a configuração.')

        return redirect(event.get_absolute_url())
