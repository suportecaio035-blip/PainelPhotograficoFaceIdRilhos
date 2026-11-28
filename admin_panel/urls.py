"""
Admin Panel URLs
"""
from django.urls import path
from . import views

app_name = 'admin_panel'

urlpatterns = [
    path('', views.DashboardView.as_view(), name='dashboard'),
    path('eventos/', views.EventListView.as_view(), name='event_list'),
    path('eventos/criar/', views.EventCreateView.as_view(), name='event_create'),
    path('eventos/<int:pk>/editar/', views.EventUpdateView.as_view(), name='event_update'),
    path('eventos/<int:pk>/excluir/', views.EventDeleteView.as_view(), name='event_delete'),
    path('eventos/<int:pk>/publicar/', views.EventPublishView.as_view(), name='event_publish'),
    path('eventos/<int:pk>/despublicar/', views.EventUnpublishView.as_view(), name='event_unpublish'),
    path('fotos/', views.PhotoListView.as_view(), name='photo_list'),
    path('fotos/<int:pk>/excluir/', views.PhotoDeleteView.as_view(), name='photo_delete'),
    path('pedidos/', views.OrderListView.as_view(), name='order_list'),
    path('pedidos/<int:pk>/', views.OrderDetailView.as_view(), name='order_detail'),
    path('vendas/', views.SalesReportView.as_view(), name='sales_report'),
    path('django-admin/', views.DjangoAdminRedirectView.as_view(), name='django_admin_redirect'),
]