"""
Models para Gestão de Ganhos de Motociclista
Inspirado no Rota PP - Dashboard, Custo Operacional, Cotações, Histórico
"""
from django.db import models
from django.conf import settings
from django.utils import timezone
from decimal import Decimal, ROUND_HALF_UP


class Motorcycle(models.Model):
    """Motocicleta do usuário"""
    VEHICLE_TYPE_CHOICES = [
        ('financed', 'Financiado'),
        ('rented', 'Alugado'),
        ('owned', 'Quitado'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='motorcycle'
    )
    name = models.CharField('Nome/Modelo', max_length=100, default='Honda Titan 160')
    vehicle_type = models.CharField(
        'Tipo do veículo',
        max_length=20,
        choices=VEHICLE_TYPE_CHOICES,
        default='financed'
    )
    license_plate = models.CharField('Placa', max_length=10, blank=True)
    year = models.PositiveIntegerField('Ano', null=True, blank=True)

    # Custo operacional por km (calculado ou manual)
    cost_per_km = models.DecimalField(
        'Custo operacional (R$/km)',
        max_digits=6,
        decimal_places=2,
        default=Decimal('0.56')
    )

    # Meta de ganho mínimo por km
    min_tariff_per_km = models.DecimalField(
        'Tarifa mínima (R$/km)',
        max_digits=6,
        decimal_places=2,
        default=Decimal('1.49')
    )

    # Metas
    daily_goal = models.DecimalField(
        'Meta diária (R$)',
        max_digits=10,
        decimal_places=2,
        default=Decimal('297.25')
    )
    work_days_per_week = models.PositiveIntegerField('Dias por semana', default=5)
    hours_online_per_day = models.DecimalField(
        'Horas online por dia',
        max_digits=4,
        decimal_places=1,
        default=Decimal('10.0')
    )

    # Estimativas mensais
    estimated_monthly_km = models.PositiveIntegerField('Km/mês estimado', default=4350)

    is_active = models.BooleanField('Ativa', default=True)
    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)

    class Meta:
        verbose_name = 'Motocicleta'
        verbose_name_plural = 'Motocicletas'

    def __str__(self):
        return f'{self.name} ({self.get_vehicle_type_display()})'

    def get_cost_breakdown(self):
        """Retorna breakdown de custos baseado no tipo de veículo"""
        if self.vehicle_type == 'financed':
            return {
                'financing': {'label': 'Financiamento', 'value': Decimal('1260.00'), 'per_km': Decimal('0.29'), 'pct': 52},
                'fuel': {'label': 'Combustível', 'value': Decimal('537.52'), 'per_km': Decimal('0.12'), 'pct': 22},
                'depreciation': {'label': 'Depreciação', 'value': Decimal('260.00'), 'per_km': Decimal('0.06'), 'pct': 11},
                'maintenance': {'label': 'Manutenção', 'value': Decimal('201.35'), 'per_km': Decimal('0.05'), 'pct': 8},
                'insurance': {'label': 'Seguro', 'value': Decimal('90.00'), 'per_km': Decimal('0.02'), 'pct': 4},
                'ipva': {'label': 'IPVA', 'value': Decimal('99.00'), 'per_km': Decimal('0.02'), 'pct': 4},
            }
        return {}

    def get_monthly_projection(self):
        """Projeção mensal baseada nos parâmetros atuais"""
        km = self.estimated_monthly_km
        revenue = km * self.min_tariff_per_km
        costs = km * self.cost_per_km
        profit = revenue - costs
        return {
            'km': km,
            'revenue': revenue.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'costs': costs.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'profit': profit.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
        }

    def get_daily_projection(self):
        """Projeção diária"""
        daily_km = Decimal(self.estimated_monthly_km) / Decimal(30)
        revenue = daily_km * self.min_tariff_per_km
        costs = daily_km * self.cost_per_km
        profit = revenue - costs
        return {
            'km': daily_km,
            'revenue': revenue.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'costs': costs.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            'profit': profit.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
        }


class CostBreakdown(models.Model):
    """Detalhamento de custos operacionais personalizável"""
    motorcycle = models.ForeignKey(
        Motorcycle,
        on_delete=models.CASCADE,
        related_name='cost_breakdowns'
    )
    name = models.CharField('Nome', max_length=50)
    monthly_value = models.DecimalField('Valor mensal (R$)', max_digits=10, decimal_places=2)
    order = models.PositiveIntegerField('Ordem', default=0)
    is_active = models.BooleanField('Ativo', default=True)

    class Meta:
        ordering = ['order', 'name']
        verbose_name = 'Custo Operacional'
        verbose_name_plural = 'Custos Operacionais'

    def __str__(self):
        return f'{self.name} - R$ {self.monthly_value}/mês'

    @property
    def per_km(self):
        """Custo por km baseado na estimativa mensal"""
        if self.motorcycle.estimated_monthly_km > 0:
            return (self.monthly_value / Decimal(self.motorcycle.estimated_monthly_km)).quantize(
                Decimal('0.01'), rounding=ROUND_HALF_UP
            )
        return Decimal('0.00')

    @property
    def percentage(self):
        """Porcentagem do custo total"""
        total = sum(c.monthly_value for c in self.motorcycle.cost_breakdowns.filter(is_active=True))
        if total > 0:
            return round((self.monthly_value / total) * 100, 1)
        return 0


class Ride(models.Model):
    """Corrida/Entrega realizada"""
    PLATFORM_CHOICES = [
        ('ifood', 'iFood'),
        ('uber', 'Uber'),
        ('uber_eats', 'Uber Eats'),
        ('99', '99'),
        ('99_food', '99 Food'),
        ('other', 'Outro'),
    ]

    STATUS_CHOICES = [
        ('completed', 'Concluída'),
        ('cancelled', 'Cancelada'),
        ('rejected', 'Recusada'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='rides'
    )
    motorcycle = models.ForeignKey(
        Motorcycle,
        on_delete=models.SET_NULL,
        null=True,
        related_name='rides'
    )
    platform = models.CharField('Plataforma', max_length=20, choices=PLATFORM_CHOICES)
    external_id = models.CharField('ID externo', max_length=100, blank=True)

    # Dados da corrida
    pickup_address = models.TextField('Endereço de embarque', blank=True)
    dropoff_address = models.TextField('Endereço de destino', blank=True)
    distance_km = models.DecimalField('Distância (km)', max_digits=6, decimal_places=2)
    duration_min = models.PositiveIntegerField('Tempo (min)')
    stops = models.PositiveIntegerField('Paradas', default=0)

    # Valores
    gross_value = models.DecimalField('Valor bruto (R$)', max_digits=8, decimal_places=2)
    cost_per_km_at_time = models.DecimalField('Custo/km no momento', max_digits=6, decimal_places=2)
    tolls_extras = models.DecimalField('Pedágios/Extras (R$)', max_digits=8, decimal_places=2, default=Decimal('0.00'))

    # Cálculos
    operational_cost = models.DecimalField('Custo operacional (R$)', max_digits=8, decimal_places=2)
    net_profit = models.DecimalField('Lucro líquido (R$)', max_digits=8, decimal_places=2)
    profit_per_km = models.DecimalField('Lucro/km (R$)', max_digits=6, decimal_places=2)
    profit_per_hour = models.DecimalField('Lucro/hora (R$)', max_digits=6, decimal_places=2)
    gross_per_km = models.DecimalField('Faturamento/km (R$)', max_digits=6, decimal_places=2)
    gross_per_hour = models.DecimalField('Faturamento/hora (R$)', max_digits=6, decimal_places=2)

    # Classificação automática (semáforo)
    CLASSIFICATION_CHOICES = [
        ('bad', '🔴 Ruim'),
        ('medium', '🟡 Intermediário'),
        ('good', '🟢 Bom'),
    ]
    classification_km = models.CharField('Classificação por KM', max_length=10, choices=CLASSIFICATION_CHOICES)
    classification_hour = models.CharField('Classificação por Hora', max_length=10, choices=CLASSIFICATION_CHOICES)

    status = models.CharField('Status', max_length=20, choices=STATUS_CHOICES, default='completed')
    started_at = models.DateTimeField('Iniciada em')
    finished_at = models.DateTimeField('Finalizada em', null=True, blank=True)
    created_at = models.DateTimeField('Registrada em', auto_now_add=True)

    class Meta:
        ordering = ['-started_at']
        verbose_name = 'Corrida'
        verbose_name_plural = 'Corridas'

    def __str__(self):
        return f'{self.platform} - R$ {self.gross_value} - {self.distance_km}km'

    def save(self, *args, **kwargs):
        # Auto-calcular campos
        if self.distance_km and self.duration_min:
            self.gross_per_km = (self.gross_value / self.distance_km).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            hours = Decimal(self.duration_min) / Decimal(60)
            if hours > 0:
                self.gross_per_hour = (self.gross_value / hours).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                self.profit_per_hour = (self.net_profit / hours).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        if self.distance_km:
            self.operational_cost = (self.distance_km * self.cost_per_km_at_time).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self.net_profit = (self.gross_value - self.operational_cost + self.tolls_extras).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self.profit_per_km = (self.net_profit / self.distance_km).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        # Classificação por KM (baseado nas metas do usuário)
        if self.profit_per_km is not None:
            if self.profit_per_km < Decimal('1.20'):
                self.classification_km = 'bad'
            elif self.profit_per_km < Decimal('1.49'):
                self.classification_km = 'medium'
            else:
                self.classification_km = 'good'

        # Classificação por Hora
        if self.profit_per_hour is not None:
            if self.profit_per_hour < Decimal('24.00'):
                self.classification_hour = 'bad'
            elif self.profit_per_hour < Decimal('30.00'):
                self.classification_hour = 'medium'
            else:
                self.classification_hour = 'good'

        super().save(*args, **kwargs)


class PrivateQuote(models.Model):
    """Cotação de viagem particular"""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='private_quotes'
    )
    motorcycle = models.ForeignKey(
        Motorcycle,
        on_delete=models.SET_NULL,
        null=True,
        related_name='private_quotes'
    )

    # Dados da viagem
    trip_km = models.DecimalField('Km da viagem', max_digits=6, decimal_places=2)
    pickup_km = models.DecimalField('Km até passageiro', max_digits=6, decimal_places=2, default=Decimal('0.00'))
    return_empty = models.BooleanField('Volta vazia', default=True)
    duration_min = models.PositiveIntegerField('Tempo da viagem (min)')
    wait_min = models.PositiveIntegerField('Espera (min)', default=0)
    tolls_extras = models.DecimalField('Pedágios/Extras (R$)', max_digits=8, decimal_places=2, default=Decimal('0.00'))

    # Metas da análise ativa
    target_per_km = models.DecimalField('Meta R$/km', max_digits=6, decimal_places=2)
    target_per_hour = models.DecimalField('Meta R$/h', max_digits=6, decimal_places=2)

    # Cálculos
    total_km = models.DecimalField('Km total', max_digits=6, decimal_places=2)
    operational_cost = models.DecimalField('Custo operacional (R$)', max_digits=8, decimal_places=2)
    suggested_price = models.DecimalField('Preço sugerido (R$)', max_digits=8, decimal_places=2)
    minimum_price = models.DecimalField('Preço mínimo (R$)', max_digits=8, decimal_places=2)

    created_at = models.DateTimeField('Criado em', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Cotação Particular'
        verbose_name_plural = 'Cotações Particulares'

    def __str__(self):
        return f'Cotação {self.trip_km}km - R$ {self.suggested_price}'

    def save(self, *args, **kwargs):
        # Km total = ida + volta (se volta vazia) + km até passageiro
        self.total_km = self.trip_km + self.pickup_km
        if self.return_empty:
            self.total_km += self.trip_km

        # Custo operacional
        self.operational_cost = (self.total_km * self.motorcycle.cost_per_km).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        # Preço sugerido baseado na meta por km
        self.suggested_price = (self.total_km * self.target_per_km + self.tolls_extras).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        # Preço mínimo (só cobre custos)
        self.minimum_price = (self.operational_cost + self.tolls_extras).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        super().save(*args, **kwargs)


class NotificationSettings(models.Model):
    """Configurações de notificação estilo Rota PP"""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_settings'
    )

    # Card overlay (aparece por cima do app)
    show_overlay_card = models.BooleanField('Mostrar card na tela', default=True)
    card_type = models.CharField(
        'Tipo de cartão',
        max_length=20,
        choices=[('complete', 'Completo'), ('secondary', 'Secundário')],
        default='complete'
    )
    card_duration = models.PositiveIntegerField('Tempo na tela (seg)', default=12)
    card_opacity = models.PositiveIntegerField('Opacidade (%)', default=100)
    card_font_size = models.CharField(
        'Tamanho da fonte',
        max_length=2,
        choices=[('P', 'Pequeno'), ('M', 'Médio'), ('G', 'Grande')],
        default='M'
    )
    card_font = models.CharField('Fonte', max_length=50, default='Roboto')

    # Badge colorido (Aceitar/Analisar/Rejeitar)
    show_badge = models.BooleanField('Mostrar badge colorido', default=True)
    show_badge_reason = models.BooleanField('Mostrar motivo no badge', default=True)
    badge_size = models.CharField('Tamanho badge', max_length=2, choices=[('P', 'P'), ('M', 'M'), ('G', 'G')], default='M')

    # Prioridade de avisos
    warning_priority = models.JSONField('Prioridade avisos', default=list)

    # Android notification bar
    show_android_notification = models.BooleanField('Notificação na barra', default=True)
    notification_fields = models.JSONField('Campos da notificação', default=list)

    # TTS (Text-to-Speech)
    enable_tts = models.BooleanField('Ler ofertas em voz', default=True)
    tts_voice = models.CharField('Voz TTS', max_length=50, default='pt-BR')
    tts_speed = models.DecimalField('Velocidade TTS', max_digits=3, decimal_places=1, default=Decimal('1.0'))

    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)

    class Meta:
        verbose_name = 'Configuração de Notificação'
        verbose_name_plural = 'Configurações de Notificações'

    def __str__(self):
        return f'Notificações - {self.user}'

    @classmethod
    def get_default_notification_fields(cls):
        return [
            {'key': 'gross_value', 'label': 'Valor da corrida', 'enabled': True, 'slot': 1},
            {'key': 'duration_min', 'label': 'Tempo total', 'enabled': True, 'slot': 2},
            {'key': 'distance_km', 'label': 'Distância total', 'enabled': True, 'slot': 3},
            {'key': 'profit_per_km', 'label': 'Lucro/km', 'enabled': True, 'slot': 4},
            {'key': 'profit_per_hour', 'label': 'Lucro/hora', 'enabled': True, 'slot': 5},
            {'key': 'net_profit', 'label': 'Lucro (R$)', 'enabled': True, 'slot': 6},
            {'key': 'gross_per_km', 'label': 'R$/km', 'enabled': False, 'slot': 0},
            {'key': 'gross_per_hour', 'label': 'R$/hora', 'enabled': False, 'slot': 0},
            {'key': 'rating', 'label': 'Nota', 'enabled': False, 'slot': 0},
            {'key': 'profit_pct', 'label': 'Lucro %', 'enabled': False, 'slot': 0},
            {'key': 'profit_per_hour', 'label': 'Lucro/hora', 'enabled': False, 'slot': 0},
            {'key': 'rides_count', 'label': 'Corridas', 'enabled': False, 'slot': 0},
        ]


class DailySummary(models.Model):
    """Resumo diário de ganhos"""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='daily_summaries'
    )
    date = models.DateField('Data')
    motorcycle = models.ForeignKey(
        Motorcycle,
        on_delete=models.SET_NULL,
        null=True,
        related_name='daily_summaries'
    )

    # Totais
    total_rides = models.PositiveIntegerField('Total corridas', default=0)
    total_km = models.DecimalField('Total km', max_digits=8, decimal_places=2, default=Decimal('0.00'))
    total_duration_min = models.PositiveIntegerField('Tempo total (min)', default=0)
    total_gross = models.DecimalField('Faturamento bruto (R$)', max_digits=10, decimal_places=2, default=Decimal('0.00'))
    total_cost = models.DecimalField('Custos operacionais (R$)', max_digits=10, decimal_places=2, default=Decimal('0.00'))
    total_profit = models.DecimalField('Lucro líquido (R$)', max_digits=10, decimal_places=2, default=Decimal('0.00'))

    # Médias
    avg_gross_per_km = models.DecimalField('Média R$/km', max_digits=6, decimal_places=2, default=Decimal('0.00'))
    avg_gross_per_hour = models.DecimalField('Média R$/hora', max_digits=6, decimal_places=2, default=Decimal('0.00'))
    avg_profit_per_km = models.DecimalField('Média Lucro/km', max_digits=6, decimal_places=2, default=Decimal('0.00'))
    avg_profit_per_hour = models.DecimalField('Média Lucro/hora', max_digits=6, decimal_places=2, default=Decimal('0.00'))

    # Classificação do dia
    day_classification = models.CharField(
        'Classificação do dia',
        max_length=10,
        choices=[('bad', '🔴 Ruim'), ('medium', '🟡 Intermediário'), ('good', '🟢 Bom')],
        default='bad'
    )

    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)

    class Meta:
        ordering = ['-date']
        unique_together = ['user', 'date']
        verbose_name = 'Resumo Diário'
        verbose_name_plural = 'Resumos Diários'

    def __str__(self):
        return f'{self.date} - R$ {self.total_profit} lucro'