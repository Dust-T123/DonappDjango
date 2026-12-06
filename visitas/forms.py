"""Formularios de visitas domiciliarias."""

from datetime import date

from django import forms
from django.core.exceptions import ValidationError


class VisitaForm(forms.Form):
    direccion = forms.CharField(min_length=5, max_length=255,
                                error_messages={'required': 'La dirección es obligatoria.',
                                                'min_length': 'La dirección debe tener al menos 5 caracteres.'})
    motivo = forms.CharField(min_length=10, max_length=300,
                             error_messages={'required': 'El motivo es obligatorio.',
                                             'min_length': 'El motivo debe tener al menos 10 caracteres.'})
    fechaPreferida = forms.DateField(required=False, error_messages={'invalid': 'La fecha preferida no es válida.'})

    def clean_fechaPreferida(self):
        fecha = self.cleaned_data.get('fechaPreferida')
        if fecha and fecha < date.today():
            raise ValidationError('La fecha preferida no puede ser anterior a hoy.')
        return fecha


class NotaVisitaForm(forms.Form):
    texto = forms.CharField(min_length=3, max_length=500,
                            error_messages={'required': 'Escribe la nota.',
                                            'min_length': 'La nota debe tener al menos 3 caracteres.'})


class EstadoVisitaForm(forms.Form):
    estado = forms.ChoiceField(choices=[(v, v) for v in ('aprobada', 'rechazada', 'realizada', 'cancelada')],
                               error_messages={'required': 'Selecciona un estado.',
                                               'invalid_choice': 'El estado no es válido.'})
    observacion = forms.CharField(required=False, max_length=500)
