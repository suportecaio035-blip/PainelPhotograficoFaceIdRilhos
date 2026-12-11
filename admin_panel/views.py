"""
Admin Panel Views
Painel administrativo do site (separado do Django Admin)
"""
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import (
    TemplateView, ListView, CreateView, UpdateView, DeleteView, DetailView
)
from django.urls import reverse_lazy, reverse
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.db.models import Count, Sum, Q, F
from django.http import JsonResponse
from django.utils import timezone
from datetime import timedelta

from apps.events.models import Event, Gallery
from apps.photos.models import Photo
from apps.orders.models import Order, OrderItem


# ==============================================================================
# MIXINS
# ==============================================================================

class SiteAdminRequiredMixin(UserPassesTestMixin):
    """
    Permite acesso para:
    - Superusers (dono do site) - tem acesso total + Django Admin
    - Photographers - acesso ao painel do site (eventos, fotos, pedidos)
    - Staff users (com is_admin=True) - acesso ao painel do site
    """
    def test_func(self):
        user = self.request.user
        return user.is_authenticated and (
            user.is_superuser or
            user.is_photographer or
            getattr(user, 'is_admin', False) or
            user.is_staff
        )

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect(f"{reverse('account_login')}?next={self.request.path}")
        messages.error(self.request, 'Você não tem permissão para acessar o painel administrativo.')
        return redirect('events:event_list')


class SuperuserRequiredMixin(UserPassesTestMixin):
    """Apenas superusers (dono do site) - para link do Django Admin"""
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_superuser

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect(f"{reverse('account_login')}?next={self.request.path}")
        messages.error(self.request, 'Acesso restrito ao proprietário do site.')
        return redirect('admin_panel:dashboard')


# ==============================================================================
# DASHBOARD
# ==============================================================================

class DashboardView(SiteAdminRequiredMixin, TemplateView):
    template_name = 'admin_panel/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        # Base querysets - fotógrafos veem apenas seus eventos
        if user.is_superuser or getattr(user, 'is_admin', False):
            events_qs = Event.objects.all()
            photos_qs = Photo.objects.all()
            orders_qs = Order.objects.all()
        else:
            # Fotógrafo vê apenas seus eventos
            events_qs = Event.objects.filter(photographer=user)
            photos_qs = Photo.objects.filter(event__photographer=user)
            orders_qs = Order.objects.filter(event__photographer=user)

        # Stats
        context.update({
            'total_events': events_qs.count(),
            'published_events': events_qs.filter(is_published=True).count(),
            'draft_events': events_qs.filter(is_published=False).count(),
            'total_photos': photos_qs.count(),
            'published_photos': photos_qs.filter(is_available=True).count(),
            'total_orders': orders_qs.count(),
            'completed_orders': orders_qs.filter(status='completed').count(),
            'pending_orders': orders_qs.filter(status__in=['pending_payment', 'paid']).count(),
            'total_revenue': orders_qs.filter(status='completed').aggregate(
                total=Sum('total_amount')
            )['total'] or 0,
            'recent_events': events_qs.select_related('photographer').order_by('-created_at')[:5],
            'recent_orders': orders_qs.select_related('event', 'customer').order_by('-created_at')[:5],
            'is_superuser': user.is_superuser,
        })

        # Chart data - last 30 days
        from django.db.models.functions import TruncDate
        thirty_days_ago = timezone.now() - timedelta(days=30)
        daily_sales = orders_qs.filter(
            status=Order.Status.COMPLETED,
            created_at__gte=thirty_days_ago
        ).annotate(
            date=TruncDate('created_at')
        ).values('date').annotate(
            total=Sum('total_amount'),
            count=Count('id')
        ).order_by('date')

        context['chart_labels'] = [item['date'].strftime('%d/%m') for item in daily_sales]
        context['chart_data'] = [float(item['total']) for item in daily_sales]
        context['chart_counts'] = [item['count'] for item in daily_sales]

        return context


# ==============================================================================
# EVENTOS
# ==============================================================================

class EventListView(SiteAdminRequiredMixin, ListView):
    model = Event
    template_name = 'admin_panel/events/list.html'
    context_object_name = 'events'
    paginate_by = 20

    def get_queryset(self):
        user = self.request.user
        qs = Event.objects.select_related('photographer', 'cover_image').annotate(
            photos_count=Count('photos'),
            orders_count=Count('orders'),
            total_revenue=Sum('orders__total_amount', filter=Q(orders__status='completed'))
        )

        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(photographer=user)

        # Filtros
        status = self.request.GET.get('status')
        if status == 'published':
            qs = qs.filter(is_published=True)
        elif status == 'draft':
            qs = qs.filter(is_published=False)

        search = self.request.GET.get('q')
        if search:
            qs = qs.filter(Q(title__icontains=search) | Q(description__icontains=search))

        return qs.order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Event usa is_published (boolean) e ProcessingStatus para processamento
        context['status_choices'] = [
            ('published', 'Publicado'),
            ('draft', 'Rascunho'),
        ]
        context['current_status'] = self.request.GET.get('status', '')
        context['search_query'] = self.request.GET.get('q', '')
        return context


class EventCreateView(SiteAdminRequiredMixin, CreateView):
    model = Event
    template_name = 'admin_panel/events/form.html'
    fields = ['title', 'description', 'event_date', 'is_published', 'facial_recognition_enabled',
              'cover_image']
    success_url = reverse_lazy('admin_panel:event_list')

    def form_valid(self, form):
        form.instance.photographer = self.request.user
        messages.success(self.request, 'Evento criado com sucesso!')
        return super().form_valid(form)


class EventUpdateView(SiteAdminRequiredMixin, UpdateView):
    model = Event
    template_name = 'admin_panel/events/form.html'
    fields = ['title', 'description', 'event_date', 'is_published', 'facial_recognition_enabled',
              'cover_image']
    success_url = reverse_lazy('admin_panel:event_list')

    def get_queryset(self):
        user = self.request.user
        qs = Event.objects.all()
        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(photographer=user)
        return qs

    def form_valid(self, form):
        messages.success(self.request, 'Evento atualizado com sucesso!')
        return super().form_valid(form)


class EventDeleteView(SiteAdminRequiredMixin, DeleteView):
    model = Event
    template_name = 'admin_panel/events/confirm_delete.html'
    success_url = reverse_lazy('admin_panel:event_list')

    def get_queryset(self):
        user = self.request.user
        qs = Event.objects.all()
        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(photographer=user)
        return qs

    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Evento excluído com sucesso!')
        return super().delete(request, *args, **kwargs)


class EventPublishView(SiteAdminRequiredMixin, TemplateView):
    def post(self, request, pk):
        user = request.user
        qs = Event.objects.all()
        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(photographer=user)

        event = get_object_or_404(qs, pk=pk)
        if event.publish():
            messages.success(request, f'Evento "{event.title}" publicado!')
        else:
            messages.error(request, 'Não foi possível publicar. Verifique se há fotos processadas.')
        return redirect('admin_panel:event_list')


class EventUnpublishView(SiteAdminRequiredMixin, TemplateView):
    def post(self, request, pk):
        user = request.user
        qs = Event.objects.all()
        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(photographer=user)

        event = get_object_or_404(qs, pk=pk)
        event.unpublish()
        messages.success(request, f'Evento "{event.title}" despublicado!')
        return redirect('admin_panel:event_list')


# ==============================================================================
# FOTOS
# ==============================================================================

class PhotoListView(SiteAdminRequiredMixin, ListView):
    model = Photo
    template_name = 'admin_panel/photos/list.html'
    context_object_name = 'photos'
    paginate_by = 50

    def get_queryset(self):
        user = self.request.user
        qs = Photo.objects.select_related('event', 'gallery').order_by('-created_at')

        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(event__photographer=user)

        # Filtros
        event_id = self.request.GET.get('event')
        if event_id:
            qs = qs.filter(event_id=event_id)

        gallery_id = self.request.GET.get('gallery')
        if gallery_id:
            qs = qs.filter(gallery_id=gallery_id)

        published = self.request.GET.get('published')
        if published == 'true':
            qs = qs.filter(is_published=True)
        elif published == 'false':
            qs = qs.filter(is_published=False)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        if user.is_superuser or getattr(user, 'is_admin', False):
            events = Event.objects.all()
        else:
            events = Event.objects.filter(photographer=user)

        context['events'] = events
        context['galleries'] = Gallery.objects.filter(event__in=events)
        context['current_event'] = self.request.GET.get('event', '')
        context['current_gallery'] = self.request.GET.get('gallery', '')
        context['current_published'] = self.request.GET.get('published', '')
        return context


class PhotoDeleteView(SiteAdminRequiredMixin, DeleteView):
    model = Photo
    template_name = 'admin_panel/photos/confirm_delete.html'
    success_url = reverse_lazy('admin_panel:photo_list')

    def get_queryset(self):
        user = self.request.user
        qs = Photo.objects.all()
        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(event__photographer=user)
        return qs

    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Foto excluída com sucesso!')
        return super().delete(request, *args, **kwargs)


# ==============================================================================
# PEDIDOS
# ==============================================================================

class OrderListView(SiteAdminRequiredMixin, ListView):
    model = Order
    template_name = 'admin_panel/orders/list.html'
    context_object_name = 'orders'
    paginate_by = 20

    def get_queryset(self):
        user = self.request.user
        qs = Order.objects.select_related('event', 'customer').prefetch_related('items__photo').order_by('-created_at')

        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(event__photographer=user)

        # Filtros
        status = self.request.GET.get('status')
        if status:
            qs = qs.filter(status=status)

        event_id = self.request.GET.get('event')
        if event_id:
            qs = qs.filter(event_id=event_id)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        if user.is_superuser or getattr(user, 'is_admin', False):
            events = Event.objects.all()
        else:
            events = Event.objects.filter(photographer=user)

        context['events'] = events
        context['status_choices'] = Order.Status.choices
        context['current_status'] = self.request.GET.get('status', '')
        context['current_event'] = self.request.GET.get('event', '')
        return context


class OrderDetailView(SiteAdminRequiredMixin, DetailView):
    model = Order
    template_name = 'admin_panel/orders/detail.html'
    context_object_name = 'order'

    def get_queryset(self):
        user = self.request.user
        qs = Order.objects.select_related('event', 'customer').prefetch_related('items__photo')
        if not (user.is_superuser or getattr(user, 'is_admin', False)):
            qs = qs.filter(event__photographer=user)
        return qs


# ==============================================================================
# VENDAS / RELATÓRIOS
# ==============================================================================

class SalesReportView(SiteAdminRequiredMixin, TemplateView):
    template_name = 'admin_panel/sales_report.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        if user.is_superuser or getattr(user, 'is_admin', False):
            orders_qs = Order.objects.filter(status='completed')
            events_qs = Event.objects.all()
        else:
            events_qs = Event.objects.filter(photographer=user)
            orders_qs = Order.objects.filter(event__photographer=user, status='completed')

        # Período
        period = self.request.GET.get('period', '30')
        days = int(period)
        start_date = timezone.now() - timedelta(days=days)

        orders_period = orders_qs.filter(created_at__gte=start_date)

        # Totais
        context.update({
            'total_revenue': orders_period.aggregate(total=Sum('total_amount'))['total'] or 0,
            'total_orders': orders_period.count(),
            'total_photos_sold': OrderItem.objects.filter(order__in=orders_period).count(),
            'avg_ticket': orders_period.aggregate(avg=Sum('total_amount') / Count('id'))['avg'] or 0,
            'period': period,
            'periods': [
                ('7', 'Últimos 7 dias'),
                ('30', 'Últimos 30 dias'),
                ('90', 'Últimos 90 dias'),
                ('365', 'Último ano'),
            ],
        })

        # Top eventos
        context['top_events'] = events_qs.annotate(
            revenue=Sum('orders__total_amount', filter=Q(orders__status='completed', orders__created_at__gte=start_date)),
            orders_count=Count('orders', filter=Q(orders__status='completed', orders__created_at__gte=start_date))
        ).filter(revenue__gt=0).order_by('-revenue')[:10]

        # Vendas por dia (para gráfico) - usando TruncDate ao invés de .extra()
        from django.db.models.functions import TruncDate
        daily = orders_period.annotate(
            date=TruncDate('created_at')
        ).values('date').annotate(
            total=Sum('total_amount'),
            count=Count('id')
        ).order_by('date')

        context['chart_labels'] = [item['date'].strftime('%d/%m') for item in daily]
        context['chart_data'] = [float(item['total']) for item in daily]
        context['chart_counts'] = [item['count'] for item in daily]

        return context


# ==============================================================================
# REDIRECT DJANGO ADMIN (apenas superuser)
# ==============================================================================

class DjangoAdminRedirectView(SuperuserRequiredMixin, TemplateView):
    def get(self, request, *args, **kwargs):
        return redirect('admin:index')