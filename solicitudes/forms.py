"""Formularios de solicitudes."""

from django import forms

from categorias.models import Categoria


class SolicitudForm(forms.Form):
    descripcion = forms.CharField(
        min_length=5, max_length=300,
        error_messages={'required': 'La descripción es obligatoria.',
                        'min_length': 'La descripción debe tener al menos 5 caracteres.'},
    )
    idCategoria = forms.ModelChoiceField(
        queryset=Categoria.objects.all(),
        error_messages={'required': 'Selecciona una categoría.',
                        'invalid_choice': 'La categoría no existe.'},
    )

    cantidad = forms.IntegerField(
        required=False, min_value=1, max_value=9999,
        error_messages={'min_value': 'La cantidad mínima es 1.', 'max_value': 'La cantidad máxima es 9999.',
                        'invalid': 'La cantidad debe ser un número.'},
    )
    articulo = forms.CharField(required=False, max_length=200)

    def clean_cantidad(self):
        return self.cleaned_data.get('cantidad') or 1

    def clean_articulo(self):
        return ' '.join((self.cleaned_data.get('articulo') or '').split())
