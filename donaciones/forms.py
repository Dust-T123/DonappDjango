"""Formularios de donaciones."""

from django import forms

from categorias.models import Categoria


class DonacionForm(forms.Form):
    descripcion = forms.CharField(
        min_length=5, max_length=200,
        error_messages={'required': 'La descripción es obligatoria.',
                        'min_length': 'La descripción debe tener al menos 5 caracteres.'},
    )
    idCategoria = forms.ModelChoiceField(
        queryset=Categoria.objects.all(),
        error_messages={'required': 'Selecciona una categoría.',
                        'invalid_choice': 'La categoría no existe.'},
    )
    stock = forms.IntegerField(
        min_value=1, max_value=9999,
        error_messages={'required': 'La cantidad es obligatoria.',
                        'min_value': 'La cantidad mínima es 1.',
                        'max_value': 'La cantidad máxima es 9999.'},
    )
    # ImageField verifica con Pillow que el archivo sea realmente una imagen.
    imagen = forms.ImageField(required=False, error_messages={'invalid_image': 'La imagen no es válida.'})
