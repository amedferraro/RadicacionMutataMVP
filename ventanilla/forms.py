from django import forms
from django.core.exceptions import ValidationError

from ventanilla.models import Dependencia, TipoDocumento

TAILWIND_INPUT_CLASS = (
    'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm '
    'text-slate-900 shadow-sm transition focus:border-emerald-600 focus:outline-none '
    'focus:ring-2 focus:ring-emerald-600/20'
)

TAILWIND_SELECT_CLASS = (
    'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm '
    'text-slate-900 shadow-sm transition focus:border-emerald-600 focus:outline-none '
    'focus:ring-2 focus:ring-emerald-600/20'
)

TAILWIND_TEXTAREA_CLASS = (
    'w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm '
    'text-slate-900 shadow-sm transition focus:border-emerald-600 focus:outline-none '
    'focus:ring-2 focus:ring-emerald-600/20'
)


class RadicacionForm(forms.Form):
    tipo_documento = forms.ModelChoiceField(
        queryset=TipoDocumento.objects.all().order_by('nombre'),
        empty_label='Seleccione el tipo documental...',
        required=True,
        label='Tipo Documental',
        widget=forms.Select(
            attrs={
                'class': TAILWIND_SELECT_CLASS,
                'required': True,
                'id': 'id_tipo_documento',
            }
        ),
    )
    dependencia_destino = forms.ModelChoiceField(
        queryset=Dependencia.objects.filter(activa=True).order_by('nombre'),
        empty_label='Seleccione la dependencia destino...',
        required=True,
        label='Dependencia Destino',
        widget=forms.Select(
            attrs={
                'class': TAILWIND_SELECT_CLASS,
                'required': True,
            }
        ),
    )
    remitente = forms.CharField(
        max_length=255,
        required=True,
        label='Remitente',
        widget=forms.TextInput(
            attrs={
                'class': TAILWIND_INPUT_CLASS,
                'placeholder': 'Nombre completo del ciudadano, entidad o funcionario...',
                'required': True,
            }
        ),
    )
    asunto = forms.CharField(
        required=True,
        label='Asunto',
        widget=forms.Textarea(
            attrs={
                'class': TAILWIND_TEXTAREA_CLASS,
                'rows': 4,
                'placeholder': 'Describa de forma clara y concisa el asunto del documento...',
                'required': True,
            }
        ),
    )

    def clean_remitente(self):
        valor = (self.cleaned_data.get('remitente') or '').strip()
        if not valor:
            raise ValidationError('El remitente es obligatorio y no puede estar vacío.')
        return valor

    def clean_asunto(self):
        valor = (self.cleaned_data.get('asunto') or '').strip()
        if not valor:
            raise ValidationError('El asunto es obligatorio y no puede estar vacío.')
        return valor


class MovimientoForm(forms.Form):
    ESTADOS_MOVIMIENTO = [
        ('EN_TRAMITE', 'En Trámite'),
        ('RESPONDIDO', 'Respondido'),
    ]

    nuevo_estado = forms.ChoiceField(
        choices=ESTADOS_MOVIMIENTO,
        required=True,
        label='Nuevo Estado',
        widget=forms.Select(
            attrs={
                'class': TAILWIND_SELECT_CLASS,
                'required': True,
            }
        ),
    )
    nueva_dependencia = forms.ModelChoiceField(
        queryset=Dependencia.objects.filter(activa=True).order_by('nombre'),
        empty_label='Seleccione la dependencia destino...',
        required=True,
        label='Dependencia Destino',
        widget=forms.Select(
            attrs={
                'class': TAILWIND_SELECT_CLASS,
                'required': True,
            }
        ),
    )
    observacion = forms.CharField(
        required=True,
        label='Observación / Actuación',
        widget=forms.Textarea(
            attrs={
                'class': TAILWIND_TEXTAREA_CLASS,
                'rows': 3,
                'placeholder': 'Registre la actuación realizada, número de oficio o motivo del traslado...',
                'required': True,
            }
        ),
    )

    def clean_observacion(self):
        valor = (self.cleaned_data.get('observacion') or '').strip()
        if not valor:
            raise ValidationError('La observación del movimiento es obligatoria.')
        return valor


class AnulacionForm(forms.Form):
    motivo = forms.CharField(
        required=True,
        label='Motivo de Anulación Justificada',
        widget=forms.Textarea(
            attrs={
                'class': (
                    'w-full rounded-lg border border-red-300 bg-white px-3.5 py-2.5 text-sm '
                    'text-slate-900 shadow-sm transition focus:border-red-600 focus:outline-none '
                    'focus:ring-2 focus:ring-red-600/20'
                ),
                'rows': 3,
                'placeholder': 'Explique detalladamente la causal de anulación (error de radicación, duplicado, etc.)...',
                'required': True,
            }
        ),
    )

    def clean_motivo(self):
        valor = (self.cleaned_data.get('motivo') or '').strip()
        if not valor:
            raise ValidationError('El motivo de anulación es obligatorio.')
        return valor
