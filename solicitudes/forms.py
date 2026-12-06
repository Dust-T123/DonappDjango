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
