"""
Views para Gestão de Ganhos de Motociclista
Dashboard, Custo Operacional, Cotações, Histórico
"""
from decimal import Decimal, ROUND_HALF_UP
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import (
    ListView, DetailView, CreateView, UpdateView, DeleteView, TemplateView
)
from django.urls import reverse_lazy, reverse
from django.contrib import messages
from django.http import JsonResponse
from django.db.models import Sum, Count, Avg, F
from django.utils import timezone
from datetime import timedelta, date
from django.db.models.functions import TruncDate

from .models import (
    Motorcycle, CostBreakdown, Ride, PrivateQuote,
    NotificationSettings, DailySummary
)


class EarningsDashboardView(LoginRequiredMixin, TemplateView):
    """Dashboard principal de ganhos"""
    template_name = 'earnings/dashboard.html'
    login_url = '/accounts/login/'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        # Obter ou criar moto
        motorcycle, created = Motorcycle.objects.get_or_create(
            user=user,
            defaults={
                'name': 'Honda Titan 160',
                'vehicle_type': 'financed',
            }
        )

        # Resumo do mês atual
        today = date.today()
        month_start = today.replace(day=1)

        rides_month = Ride.objects.filter(
            user=user,
            started_at__date__gte=month_start,
            status='completed'
        )

        # Totais do mês
        totals = rides_month.aggregate(
            total_rides=Count('id'),
            total_km=Sum('distance_km'),
            total_gross=Sum('gross_value'),
            total_cost=Sum('operational_cost'),
            total_profit=Sum('net_profit'),
        )

        total_km = totals['total_km'] or Decimal('0')
        total_gross = totals['total_gross'] or Decimal('0')
        total_cost = totals['total_cost'] or Decimal('0')
        total_profit = totals['total_profit'] or Decimal('0')

        # Médias
        avg_gross_per_km = (total_gross / total_km).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) if total_km > 0 else Decimal('0.00')
        avg_profit_per_km = (total_profit / total_km).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) if total_km > 0 else Decimal('0.00')

        total_hours = rides_month.aggregate(Sum('duration_min'))['duration_min__sum'] or 0
        total_hours_decimal = Decimal(total_hours) / Decimal(60)
        avg_gross_per_hour = (total_gross / total_hours_decimal).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) if total_hours > 0 else Decimal('0.00')
        avg_profit_per_hour = (total_profit / total_hours_decimal).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) if total_hours > 0 else Decimal('0.00')

        # Classificação do mês
        if avg_profit_per_km >= Decimal('1.49'):
            month_class = 'good'
            month_class_label = '🟢 Bom'
        elif avg_profit_per_km >= Decimal('1.20'):
            month_class = 'medium'
            month_class_label = '🟡 Intermediário'
        else:
            month_class = 'bad'
            month_class_label = '🔴 Ruim'

        # Projeções
        monthly_proj = motorcycle.get_monthly_projection()
        daily_proj = motorcycle.get_daily_projection()

        # Últimas 7 dias para gráfico
        week_start = today - timedelta(days=6)
        daily_data = Ride.objects.filter(
            user=user,
            started_at__date__gte=week_start,
            status='completed'
        ).values('started_at__date').annotate(
            rides=Count('id'),
            km=Sum('distance_km'),
            gross=Sum('gross_value'),
            profit=Sum('net_profit'),
        ).order_by('started_at__date')

        # Preencher dias faltantes
        daily_labels = []
        daily_profit_data = []
        daily_km_data = []
        for i in range(7):
            d = week_start + timedelta(days=i)
            daily_labels.append(d.strftime('%d/%m'))
            day_data = next((x for x in daily_data if x['started_at__date'] == d), None)
            if day_data:
                daily_profit_data.append(float(day_data['profit'] or 0))
                daily_km_data.append(float(day_data['km'] or 0))
            else:
                daily_profit_data.append(0)
                daily_km_data.append(0)

        # Breakdown de custos
        cost_breakdown = motorcycle.get_cost_breakdown()

        # Últimas 5 corridas
        recent_rides = Ride.objects.filter(
            user=user,
            status='completed'
        ).order_by('-started_at')[:5]

        # Cotações recentes
        recent_quotes = PrivateQuote.objects.filter(user=user).order_by('-created_at')[:5]

        context.update({
            'motorcycle': motorcycle,
            'month_class': month_class,
            'month_class_label': month_class_label,
            'totals': {
                'rides': totals['total_rides'] or 0,
                'km': total_km.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
                'gross': total_gross.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
                'cost': total_cost.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
                'profit': total_profit.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
                'avg_gross_per_km': avg_gross_per_km,
                'avg_profit_per_km': avg_profit_per_km,
                'avg_gross_per_hour': avg_gross_per_hour,
                'avg_profit_per_hour': avg_profit_per_hour,
            },
            'daily_labels': daily_labels,
            'daily_profit_data': daily_profit_data,
            'daily_km_data': daily_km_data,
            'monthly_proj': monthly_proj,
            'daily_proj': daily_proj,
            'cost_breakdown': cost_breakdown,
            'recent_rides': recent_rides,
            'recent_quotes': recent_quotes,
            'target_per_km': motorcycle.min_tariff_per_km,
            'target_per_hour': (motorcycle.min_tariff_per_km * (Decimal(motorcycle.estimated_monthly_km) / (Decimal(motorcycle.hours_online_per_day) * Decimal(motorcycle.work_days_per_week) * Decimal(4)))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
        })
        return context


class MotorcycleCreateView(LoginRequiredMixin, CreateView):
    model = Motorcycle
    fields = [
        'name', 'vehicle_type', 'license_plate', 'year',
        'cost_per_km', 'min_tariff_per_km',
        'daily_goal', 'work_days_per_week', 'hours_online_per_day',
        'estimated_monthly_km',
    ]
    template_name = 'earnings/motorcycle_form.html'
    success_url = reverse_lazy('earnings:dashboard')
    login_url = '/accounts/login/'

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, 'Motocicleta cadastrada com sucesso!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Cadastrar Motocicleta'
        return context


class MotorcycleUpdateView(LoginRequiredMixin, UpdateView):
    model = Motorcycle
    fields = [
        'name', 'vehicle_type', 'license_plate', 'year',
        'cost_per_km', 'min_tariff_per_km',
        'daily_goal', 'work_days_per_week', 'hours_online_per_day',
        'estimated_monthly_km',
    ]
    template_name = 'earnings/motorcycle_form.html'
    success_url = reverse_lazy('earnings:dashboard')
    login_url = '/accounts/login/'

    def get_queryset(self):
        return Motorcycle.objects.filter(user=self.request.user)

    def form_valid(self, form):
        messages.success(self.request, 'Motocicleta atualizada com sucesso!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Editar Motocicleta'
        return context


class CostBreakdownListView(LoginRequiredMixin, ListView):
    model = CostBreakdown
    template_name = 'earnings/cost_breakdown_list.html'
    context_object_name = 'costs'
    login_url = '/accounts/login/'

    def get_queryset(self):
        motorcycle = get_object_or_404(Motorcycle, user=self.request.user)
        return CostBreakdown.objects.filter(motorcycle=motorcycle, is_active=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        motorcycle = get_object_or_404(Motorcycle, user=self.request.user)
        context['motorcycle'] = motorcycle
        context['total_monthly'] = sum(c.monthly_value for c in context['costs'])
        context['cost_per_km'] = motorcycle.cost_per_km
        return context


class CostBreakdownCreateView(LoginRequiredMixin, CreateView):
    model = CostBreakdown
    fields = ['name', 'monthly_value', 'order']
    template_name = 'earnings/cost_breakdown_form.html'
    success_url = reverse_lazy('earnings:cost_breakdown_list')
    login_url = '/accounts/login/'

    def form_valid(self, form):
        motorcycle = get_object_or_404(Motorcycle, user=self.request.user)
        form.instance.motorcycle = motorcycle
        messages.success(self.request, 'Custo adicionado com sucesso!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Adicionar Custo Operacional'
        return context


class CostBreakdownUpdateView(LoginRequiredMixin, UpdateView):
    model = CostBreakdown
    fields = ['name', 'monthly_value', 'order', 'is_active']
    template_name = 'earnings/cost_breakdown_form.html'
    success_url = reverse_lazy('earnings:cost_breakdown_list')
    login_url = '/accounts/login/'

    def get_queryset(self):
        return CostBreakdown.objects.filter(motorcycle__user=self.request.user)

    def form_valid(self, form):
        messages.success(self.request, 'Custo atualizado com sucesso!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Editar Custo Operacional'
        return context


class CostBreakdownDeleteView(LoginRequiredMixin, DeleteView):
    model = CostBreakdown
    template_name = 'earnings/cost_breakdown_confirm_delete.html'
    success_url = reverse_lazy('earnings:cost_breakdown_list')
    login_url = '/accounts/login/'

    def get_queryset(self):
        return CostBreakdown.objects.filter(motorcycle__user=self.request.user)

    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Custo removido com sucesso!')
        return super().delete(request, *args, **kwargs)


class RideListView(LoginRequiredMixin, ListView):
    model = Ride
    template_name = 'earnings/ride_list.html'
    context_object_name = 'rides'
    paginate_by = 20
    login_url = '/accounts/login/'

    def get_queryset(self):
        queryset = Ride.objects.filter(user=self.request.user)

        # Filtros
        platform = self.request.GET.get('platform')
        if platform:
            queryset = queryset.filter(platform=platform)

        status = self.request.GET.get('status')
        if status:
            queryset = queryset.filter(status=status)

        date_from = self.request.GET.get('date_from')
        if date_from:
            queryset = queryset.filter(started_at__date__gte=date_from)

        date_to = self.request.GET.get('date_to')
        if date_to:
            queryset = queryset.filter(started_at__date__lte=date_to)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Totais do período filtrado
        queryset = self.get_queryset()
        totals = queryset.filter(status='completed').aggregate(
            total_rides=Count('id'),
            total_km=Sum('distance_km'),
            total_gross=Sum('gross_value'),
            total_cost=Sum('operational_cost'),
            total_profit=Sum('net_profit'),
        )

        context['totals'] = totals
        context['platforms'] = Ride.PLATFORM_CHOICES
        context['statuses'] = Ride.STATUS_CHOICES

        # Filtros ativos
        context['current_platform'] = self.request.GET.get('platform', '')
        context['current_status'] = self.request.GET.get('status', '')
        context['current_date_from'] = self.request.GET.get('date_from', '')
        context['current_date_to'] = self.request.GET.get('date_to', '')

        return context


class RideCreateView(LoginRequiredMixin, CreateView):
    model = Ride
    fields = [
        'platform', 'external_id',
        'pickup_address', 'dropoff_address',
        'distance_km', 'duration_min', 'stops',
        'gross_value', 'tolls_extras',
        'started_at', 'finished_at',
    ]
    template_name = 'earnings/ride_form.html'
    success_url = reverse_lazy('earnings:ride_list')
    login_url = '/accounts/login/'

    def get_initial(self):
        initial = super().get_initial()
        motorcycle = Motorcycle.objects.filter(user=self.request.user).first()
        if motorcycle:
            initial['cost_per_km_at_time'] = motorcycle.cost_per_km
        initial['started_at'] = timezone.now()
        return initial

    def form_valid(self, form):
        form.instance.user = self.request.user
        motorcycle = Motorcycle.objects.filter(user=self.request.user).first()
        if motorcycle:
            form.instance.motorcycle = motorcycle
            form.instance.cost_per_km_at_time = motorcycle.cost_per_km
        messages.success(self.request, 'Corrida registrada com sucesso!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Registrar Corrida'
        return context


class RideDetailView(LoginRequiredMixin, DetailView):
    model = Ride
    template_name = 'earnings/ride_detail.html'
    context_object_name = 'ride'
    login_url = '/accounts/login/'

    def get_queryset(self):
        return Ride.objects.filter(user=self.request.user)


class RideUpdateView(LoginRequiredMixin, UpdateView):
    model = Ride
    fields = [
        'platform', 'external_id',
        'pickup_address', 'dropoff_address',
        'distance_km', 'duration_min', 'stops',
        'gross_value', 'tolls_extras',
        'started_at', 'finished_at',
        'status',
    ]
    template_name = 'earnings/ride_form.html'
    success_url = reverse_lazy('earnings:ride_list')
    login_url = '/accounts/login/'

    def get_queryset(self):
        return Ride.objects.filter(user=self.request.user)

    def form_valid(self, form):
        messages.success(self.request, 'Corrida atualizada com sucesso!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Editar Corrida'
        return context


class RideDeleteView(LoginRequiredMixin, DeleteView):
    model = Ride
    template_name = 'earnings/ride_confirm_delete.html'
    success_url = reverse_lazy('earnings:ride_list')
    login_url = '/accounts/login/'

    def get_queryset(self):
        return Ride.objects.filter(user=self.request.user)

    def delete(self, request, *args, **kwargs):
        messages.success(request, 'Corrida removida com sucesso!')
        return super().delete(request, *args, **kwargs)


class PrivateQuoteCreateView(LoginRequiredMixin, CreateView):
    model = PrivateQuote
    fields = [
        'trip_km', 'pickup_km', 'return_empty',
        'duration_min', 'wait_min', 'tolls_extras',
        'target_per_km', 'target_per_hour',
    ]
    template_name = 'earnings/private_quote_form.html'
    success_url = reverse_lazy('earnings:dashboard')
    login_url = '/accounts/login/'

    def get_initial(self):
        initial = super().get_initial()
        motorcycle = Motorcycle.objects.filter(user=self.request.user).first()
        if motorcycle:
            initial['target_per_km'] = motorcycle.min_tariff_per_km
            # Calcular target por hora baseado na meta diária
            daily_km = motorcycle.estimated_monthly_km / 30
            daily_hours = motorcycle.hours_online_per_day
            if daily_hours > 0:
                initial['target_per_hour'] = (
                    motorcycle.min_tariff_per_km * daily_km / daily_hours
                ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        return initial

    def form_valid(self, form):
        form.instance.user = self.request.user
        motorcycle = Motorcycle.objects.filter(user=self.request.user).first()
        if motorcycle:
            form.instance.motorcycle = motorcycle
        messages.success(self.request, 'Cotação calculada com sucesso!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Nova Cotação Particular'
        return context


class PrivateQuoteListView(LoginRequiredMixin, ListView):
    model = PrivateQuote
    template_name = 'earnings/private_quote_list.html'
    context_object_name = 'quotes'
    paginate_by = 20
    login_url = '/accounts/login/'

    def get_queryset(self):
        return PrivateQuote.objects.filter(user=self.request.user)


class NotificationSettingsView(LoginRequiredMixin, UpdateView):
    model = NotificationSettings
    fields = [
        'show_overlay_card', 'card_type', 'card_duration', 'card_opacity',
        'card_font_size', 'card_font',
        'show_badge', 'show_badge_reason', 'badge_size',
        'warning_priority',
        'show_android_notification', 'notification_fields',
        'enable_tts', 'tts_voice', 'tts_speed',
    ]
    template_name = 'earnings/notification_settings.html'
    success_url = reverse_lazy('earnings:notification_settings')
    login_url = '/accounts/login/'

    def get_object(self, queryset=None):
        obj, created = NotificationSettings.objects.get_or_create(user=self.request.user)
        return obj

    def form_valid(self, form):
        messages.success(self.request, 'Configurações de notificação salvas!')
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Configurações de Notificação'
        context['default_fields'] = NotificationSettings.get_default_notification_fields()
        return context


@login_required
def api_dashboard_data(request):
    """API para dados do dashboard (gráficos)"""
    user = request.user
    days = int(request.GET.get('days', 30))

    start_date = date.today() - timedelta(days=days)

    daily = Ride.objects.filter(
        user=user,
        started_at__date__gte=start_date,
        status='completed'
    ).values('started_at__date').annotate(
        rides=Count('id'),
        km=Sum('distance_km'),
        gross=Sum('gross_value'),
        profit=Sum('net_profit'),
    ).order_by('started_at__date')

    labels = []
    km_data = []
    gross_data = []
    profit_data = []

    for d in daily:
        labels.append(d['started_at__date'].strftime('%d/%m'))
        km_data.append(float(d['km'] or 0))
        gross_data.append(float(d['gross'] or 0))
        profit_data.append(float(d['profit'] or 0))

    return JsonResponse({
        'labels': labels,
        'km': km_data,
        'gross': gross_data,
        'profit': profit_data,
    })