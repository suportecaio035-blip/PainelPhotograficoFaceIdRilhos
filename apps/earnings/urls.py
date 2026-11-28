"""
URLs para Gestão de Ganhos de Motociclista
"""
from django.urls import path
from . import views

app_name = 'earnings'

urlpatterns = [
    # Dashboard
    path('', views.EarningsDashboardView.as_view(), name='dashboard'),

    # Motocicleta
    path('moto/cadastrar/', views.MotorcycleCreateView.as_view(), name='motorcycle_create'),
    path('moto/editar/', views.MotorcycleUpdateView.as_view(), name='motorcycle_update'),

    # Custo Operacional
    path('custos/', views.CostBreakdownListView.as_view(), name='cost_breakdown_list'),
    path('custos/adicionar/', views.CostBreakdownCreateView.as_view(), name='cost_breakdown_create'),
    path('custos/<int:pk>/editar/', views.CostBreakdownUpdateView.as_view(), name='cost_breakdown_update'),
    path('custos/<int:pk>/excluir/', views.CostBreakdownDeleteView.as_view(), name='cost_breakdown_delete'),

    # Corridas
    path('corridas/', views.RideListView.as_view(), name='ride_list'),
    path('corridas/nova/', views.RideCreateView.as_view(), name='ride_create'),
    path('corridas/<int:pk>/', views.RideDetailView.as_view(), name='ride_detail'),
    path('corridas/<int:pk>/editar/', views.RideUpdateView.as_view(), name='ride_update'),
    path('corridas/<int:pk>/excluir/', views.RideDeleteView.as_view(), name='ride_delete'),

    # Cotações Particulares
    path('cotacoes/', views.PrivateQuoteListView.as_view(), name='private_quote_list'),
    path('cotacoes/nova/', views.PrivateQuoteCreateView.as_view(), name='private_quote_create'),

    # Configurações de Notificação
    path('notificacoes/', views.NotificationSettingsView.as_view(), name='notification_settings'),

    # API
    path('api/dashboard-data/', views.api_dashboard_data, name='api_dashboard_data'),
]