"""
GhostWire Photo - Accounts Tests
================================
Testes para app de contas e autenticação.
"""
import pytest
from django.test import TestCase
from django.urls import reverse
from apps.accounts.models import User


class UserModelTest(TestCase):
    """Testes do modelo User."""
    
    def test_create_user(self):
        user = User.objects.create_user(
            email='test@example.com',
            name='Test User',
            password='testpass123',
        )
        self.assertEqual(user.email, 'test@example.com')
        self.assertEqual(user.name, 'Test User')
        self.assertTrue(user.check_password('testpass123'))
        self.assertEqual(user.role, 'customer')
        self.assertTrue(user.is_active)
    
    def test_create_superuser(self):
        user = User.objects.create_superuser(
            email='admin@example.com',
            name='Admin User',
            password='adminpass123',
        )
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)
        self.assertEqual(user.role, 'admin')
    
    def test_user_properties(self):
        user = User.objects.create_user(
            email='test@example.com',
            name='Test User',
            password='testpass123',
        )
        self.assertTrue(user.is_customer)
        self.assertFalse(user.is_photographer)
        self.assertFalse(user.is_admin)
        
        user.role = 'photographer'
        user.save()
        self.assertTrue(user.is_photographer)
        
        user.role = 'admin'
        user.save()
        self.assertTrue(user.is_admin)
    
    def test_get_short_name(self):
        user = User.objects.create_user(
            email='test@example.com',
            name='João Silva Santos',
            password='testpass123',
        )
        self.assertEqual(user.get_short_name(), 'João')
    
    def test_accept_privacy_notice(self):
        user = User.objects.create_user(
            email='test@example.com',
            name='Test User',
            password='testpass123',
        )
        user.accept_privacy_notice('1.0')
        self.assertEqual(user.privacy_notice_version, '1.0')
        self.assertIsNotNone(user.last_privacy_acceptance)


class UserManagerTest(TestCase):
    """Testes do manager User."""
    
    def test_create_user_requires_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(
                email='',
                name='Test',
                password='pass123',
            )
    
    def test_create_user_requires_password(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(
                email='test@example.com',
                name='Test',
                password=None,
            )


class AuthenticationViewsTest(TestCase):
    """Testes de views de autenticação."""
    
    def test_signup_page_loads(self):
        response = self.client.get(reverse('account_signup'))
        self.assertEqual(response.status_code, 200)
    
    def test_login_page_loads(self):
        response = self.client.get(reverse('account_login'))
        self.assertEqual(response.status_code, 200)
    
    def test_signup_creates_user(self):
        response = self.client.post(reverse('account_signup'), {
            'email': 'newuser@example.com',
            'name': 'New User',
            'password1': 'complexpass123',
            'password2': 'complexpass123',
        })
        # Redirect após signup (email verification)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(email='newuser@example.com').exists())


class ProfileViewTest(TestCase):
    """Testes da view de perfil."""
    
    def setUp(self):
        self.user = User.objects.create_user(
            email='test@example.com',
            name='Test User',
            password='testpass123',
        )
        self.client.force_login(self.user)
    
    def test_profile_view_loads(self):
        response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test User')
    
    def test_profile_update(self):
        response = self.client.post(reverse('accounts:profile'), {
            'name': 'Updated Name',
            'email': 'updated@example.com',
        })
        self.assertEqual(response.status_code, 302)  # Redirect
        self.user.refresh_from_db()
        self.assertEqual(self.user.name, 'Updated Name')
        self.assertEqual(self.user.email, 'updated@example.com')


@pytest.mark.django_db
class TestUserRoles:
    """Testes de roles usando pytest."""

    def test_customer_cannot_access_photographer_dashboard(self, user_client):
        client, user = user_client
        response = client.get(reverse('accounts:photographer_dashboard'))
        # Deve redirecionar ou dar 403
        assert response.status_code in [302, 403]

    def test_photographer_can_access_dashboard(self, photographer_client):
        client, user = photographer_client
        response = client.get(reverse('accounts:photographer_dashboard'))
        assert response.status_code == 200
