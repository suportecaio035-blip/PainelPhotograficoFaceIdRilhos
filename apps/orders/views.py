"""
GhostWire Photo - Orders Views
==============================
Views para carrinho, pedidos, checkout.
"""
import json
import secrets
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


def get_session_cart_key(event_pk):
    """Retorna a chave de sessão para o carrinho do evento."""
    return f'cart_event_{event_pk}'


class CartMixin:
    """Mixin para obter/criar carrinho (usuário logado ou sessão)."""

    def get_cart(self, event):
        if self.request.user.is_authenticated:
            cart, created = Cart.objects.get_or_create(
                user=self.request.user,
                event=event,
            )
            return cart
        else:
            # Carrinho baseado em sessão para usuários anônimos
            session_key = get_session_cart_key(event.pk)
            cart_data = self.request.session.get(session_key, {})
            return SessionCart(cart_data, self.request.session, session_key)

    def get_or_create_order_token(self):
        """Gera ou recupera token único para pedido de convidado."""
        if 'guest_order_token' not in self.request.session:
            self.request.session['guest_order_token'] = secrets.token_urlsafe(32)
        return self.request.session['guest_order_token']


class SessionCart:
    """Carrinho temporário baseado em sessão (para usuários não logados)."""

    def __init__(self, data, session, session_key):
        self.data = data  # dict: {photo_pk: added_at}
        self.session = session
        self.session_key = session_key

    def __contains__(self, photo_pk):
        return str(photo_pk) in self.data

    def add(self, photo_pk):
        from django.utils import timezone
        self.data[str(photo_pk)] = timezone.now().isoformat()
        self.session[self.session_key] = self.data
        self.session.modified = True

    def remove(self, photo_pk):
        if str(photo_pk) in self.data:
            del self.data[str(photo_pk)]
            self.session[self.session_key] = self.data
            self.session.modified = True

    def clear(self):
        self.data = {}
        self.session[self.session_key] = self.data
        self.session.modified = True

    @property
    def items(self):
        """Retorna lista de dicts com photo e info."""
        photo_pks = [int(pk) for pk in self.data.keys()]
        photos = Photo.objects.filter(pk__in=photo_pks, is_available=True)
        photo_map = {p.pk: p for p in photos}

        result = []
        for pk_str, added_at in self.data.items():
            pk = int(pk_str)
            if pk in photo_map:
                result.append(SessionCartItem(photo_map[pk], added_at))
        return result

    @property
    def count(self):
        return len(self.data)

    @property
    def total(self):
        return sum(item.photo.price for item in self.items)


class SessionCartItem:
    """Item do carrinho de sessão."""

    def __init__(self, photo, added_at):
        self.photo = photo
        self.added_at = added_at


class AddToCartView(CartMixin, View):
    """Adicionar foto ao carrinho (AJAX)."""

    def post(self, request, photo_pk):
        photo = get_object_or_404(Photo, pk=photo_pk, is_available=True)
        event = photo.event

        if not event.is_published:
            return JsonResponse({'success': False, 'error': 'Evento não está publicado'}, status=400)

        cart = self.get_cart(event)

        if isinstance(cart, SessionCart):
            cart.add(photo_pk)
            created = True
        else:
            cart_item, created = CartItem.objects.get_or_create(cart=cart, photo=photo)

        return JsonResponse({
            'success': True,
            'created': created,
            'cart_count': cart.count,
            'cart_total': str(cart.total),
            'message': 'Foto adicionada ao carrinho' if created else 'Foto já estava no carrinho',
        })


class RemoveFromCartView(CartMixin, View):
    """Remover foto do carrinho (AJAX)."""

    def post(self, request, photo_pk):
        photo = get_object_or_404(Photo, pk=photo_pk)
        cart = self.get_cart(photo.event)

        if isinstance(cart, SessionCart):
            cart.remove(photo_pk)
        else:
            CartItem.objects.filter(cart=cart, photo=photo).delete()

        return JsonResponse({
            'success': True,
            'cart_count': cart.count,
            'cart_total': str(cart.total),
        })


class CartView(CartMixin, View):
    """Visualizar carrinho."""
    template_name = 'orders/cart.html'

    def get(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk, is_published=True)
        cart = self.get_cart(event)

        if isinstance(cart, SessionCart):
            items = cart.items
        else:
            items = cart.items.select_related('photo').all()

        return render(request, self.template_name, {
            'event': event,
            'cart': cart,
            'items': items,
        })


class CheckoutView(CartMixin, View):
    """Checkout - criar pedido a partir do carrinho (usuário ou convidado)."""
    template_name = 'orders/checkout.html'

    def get(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk, is_published=True)
        cart = self.get_cart(event)

        if cart.count == 0:
            messages.warning(request, _('Carrinho vazio.'))
            return redirect('orders:cart', event_pk=event.pk)

        if isinstance(cart, SessionCart):
            items = cart.items
        else:
            items = cart.items.select_related('photo').all()

        return render(request, self.template_name, {
            'event': event,
            'cart': cart,
            'items': items,
            'total': cart.total,
            'is_guest': not request.user.is_authenticated,
        })

    @transaction.atomic
    def post(self, request, event_pk):
        event = get_object_or_404(Event, pk=event_pk, is_published=True)
        cart = self.get_cart(event)

        if cart.count == 0:
            return JsonResponse({'success': False, 'error': 'Carrinho vazio'}, status=400)

        if isinstance(cart, SessionCart):
            items = cart.items
        else:
            items = cart.items.select_related('photo').all()

        # Validar e-mail para pedidos de convidado
        guest_email = request.POST.get('guest_email', '').strip()
        if not request.user.is_authenticated:
            if not guest_email or '@' not in guest_email:
                return JsonResponse({'success': False, 'error': 'E-mail obrigatório para compra como convidado'}, status=400)

        # Criar pedido
        order = Order.objects.create(
            customer=request.user if request.user.is_authenticated else None,
            guest_email=guest_email if not request.user.is_authenticated else '',
            guest_token=self.get_or_create_order_token() if not request.user.is_authenticated else '',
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
        if isinstance(cart, SessionCart):
            cart.clear()
        else:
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


class OrderDetailView(View):
    """Detalhe do pedido (suporta usuário logado ou convidado via token)."""
    template_name = 'orders/order_detail.html'

    def get(self, request, pk):
        order = get_object_or_404(
            Order.objects.select_related('event').prefetch_related('items__photo'),
            pk=pk
        )

        # Verificar permissão: usuário dono ou guest com token na sessão
        can_access = False
        if request.user.is_authenticated and order.customer_id == request.user.pk:
            can_access = True
        elif order.is_guest_order:
            guest_token = request.session.get('guest_order_token')
            if guest_token and order.guest_token == guest_token:
                can_access = True

        if not can_access:
            messages.error(request, _('Você não tem permissão para ver este pedido.'))
            return redirect('orders:order_list')

        return render(request, self.template_name, {
            'order': order,
            'is_guest_view': order.is_guest_order,
        })
