"""
GhostWire Photo - Orders Views
==============================
Views para carrinho, pedidos, checkout.
"""
import json
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import DetailView, ListView
from django.utils.translation import gettext_lazy as _

from apps.events.models import Event
from apps.photos.models import Photo
from apps.orders.models import Cart, CartItem, Order, OrderItem


class CartMixin:
    """Mixin para obter/criar carrinho do usuário."""
    
    def get_cart(self, event):
        cart, created = Cart.objects.get_or_create(
            user=self.request.user,
            event=event,
        )
        return cart


class AddToCartView(LoginRequiredMixin, CartMixin, View):
    """Adicionar foto ao carrinho (AJAX)."""
    
    def post(self, request, photo_pk):
        photo = get_object_or_404(Photo, pk=photo_pk, is_available=True)
        event = photo.event
        
        if not event.is_published:
            return JsonResponse({'success': False, 'error': 'Evento não está publicado'}, status=400)
        
        cart = self.get_cart(event)
        cart_item, created = CartItem.objects.get_or_create(cart=cart, photo=photo)
        
        return JsonResponse({
            'success': True,
            'created': created,
            'cart_count': cart.count,
            'cart_total': str(cart.total),
            'message': 'Foto adicionada ao carrinho' if created else 'Foto já estava no carrinho',
        })


class RemoveFromCartView(LoginRequiredMixin, CartMixin, View):
    """Remover foto do carrinho (AJAX)."""
    
    def post(self, request, photo_pk):
        photo = get_object_or_404(Photo, pk=photo_pk)
        cart = self.get_cart(photo.event)
        
        CartItem.objects.filter(cart=cart, photo=photo).delete()
        
        return JsonResponse({
            'success': True,
            'cart_count': cart.count,
            'cart_total': str(cart.total),
        })


class CartView(LoginRequiredMixin, CartMixin, View):
    """Visualizar carrinho."""
    template_name = 'orders/cart.html'
    
    def get(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk, is_published=True)
        cart = self.get_cart(event)
        
        return render(request, self.template_name, {
            'event': event,
            'cart': cart,
            'items': cart.items.select_related('photo').all(),
        })


class CheckoutView(LoginRequiredMixin, CartMixin, View):
    """Checkout - criar pedido a partir do carrinho."""
    template_name = 'orders/checkout.html'
    
    def get(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk, is_published=True)
        cart = self.get_cart(event)
        
        if cart.count == 0:
            messages.warning(request, _('Carrinho vazio.'))
            return redirect('orders:cart', event_pk=event.pk)
        
        items = cart.items.select_related('photo').all()
        
        return render(request, self.template_name, {
            'event': event,
            'cart': cart,
            'items': items,
            'total': cart.total,
        })
    
    @transaction.atomic
    def post(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk, is_published=True)
        cart = self.get_cart(event)
        
        if cart.count == 0:
            return JsonResponse({'success': False, 'error': 'Carrinho vazio'}, status=400)
        
        items = cart.items.select_related('photo').all()
        
        # Criar pedido
        order = Order.objects.create(
            customer=request.user,
            event=event,
            total_amount=cart.total,
            status=Order.Status.PENDING_PAYMENT,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
        )
        
        # Criar itens
        for cart_item in items:
            OrderItem.objects.create(
                order=order,
                photo=cart_item.photo,
                unit_price=cart_item.photo.price,
            )
        
        # Limpar carrinho
        cart.items.all().delete()
        
        # Redirecionar para pagamento
        return JsonResponse({
            'success': True,
            'order_id': order.pk,
            'redirect_url': f'/payments/checkout/{order.pk}/',
        })


class OrderListView(LoginRequiredMixin, ListView):
    """Lista de pedidos do usuário."""
    model = Order
    template_name = 'orders/order_list.html'
    context_object_name = 'orders'
    paginate_by = 20
    
    def get_queryset(self):
        return Order.objects.filter(customer=self.request.user).select_related('event').order_by('-created_at')


class OrderDetailView(LoginRequiredMixin, DetailView):
    """Detalhe do pedido."""
    model = Order
    template_name = 'orders/order_detail.html'
    context_object_name = 'order'
    
    def get_queryset(self):
        return Order.objects.filter(customer=self.request.user).select_related('event').prefetch_related('items__photo')
