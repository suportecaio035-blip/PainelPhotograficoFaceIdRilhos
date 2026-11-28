"""
GhostWire Photo - Privacy Forms
===============================
Formulários para solicitações de direitos.
"""
from django import forms
from django.utils.translation import gettext_lazy as _

from .models import DataRequest


class DataRequestForm(forms.ModelForm):
    """Formulário para solicitação de direitos do titular."""
    
    class Meta:
        model = DataRequest
        fields = ['request_type', 'description']
        widgets = {
            'request_type': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Detalhes adicionais (opcional)...'
            }),
        }
        labels = {
            'request_type': _('Tipo de Solicitação'),
            'description': _('Detalhes'),
        }
        help_texts = {
            'request_type': _('Selecione o direito que deseja exercer conforme a LGPD Art. 18'),
            'description': _('Informações adicionais para ajudar no processamento'),
        }
    
    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        # Se usuário não tem consentimento biométrico, não mostrar revogação
        if user and not user.biometric_consents.filter(
            consent_status='given'
        ).exists():
            self.fields['request_type'].choices = [
                c for c in DataRequest.RequestType.choices 
                if c[0] != 'revoke_consent'
            ]
