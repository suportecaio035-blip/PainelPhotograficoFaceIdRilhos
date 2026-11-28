"""
GhostWire Photo - Events URLs
=============================
"""
from django.urls import path

from .views import (
    EventListView,
    EventDetailView,
    EventCreateView,
    EventUpdateView,
    EventDeleteView,
    EventPublishView,
    EventUnpublishView,
    EventToggleFacialRecognitionView,
    event_public_view,
)

app_name = 'events'

urlpatterns = [
    # Público
    path('', EventListView.as_view(), name='event_list'),
    path('evento/<int:pk>/', EventDetailView.as_view(), name='event_detail'),
    path('evento/<int:pk>/publico/', event_public_view, name='event_public'),

    # Fotógrafo (CRUD)
    path('criar/', EventCreateView.as_view(), name='event_create'),
    path('evento/<int:pk>/editar/', EventUpdateView.as_view(), name='event_update'),
    path('evento/<int:pk>/excluir/', EventDeleteView.as_view(), name='event_delete'),
    path('evento/<int:pk>/publicar/', EventPublishView.as_view(), name='event_publish'),
    path('evento/<int:pk>/despublicar/', EventUnpublishView.as_view(), name='event_unpublish'),
    path('evento/<int:pk>/facial-toggle/', EventToggleFacialRecognitionView.as_view(), name='event_facial_toggle'),
]
