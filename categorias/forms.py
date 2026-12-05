"""Formularios de categorías."""

import re

from django import forms
from django.core.exceptions import ValidationError

from categorias.models import Categoria


SOLO_CATEGORIA = re.compile(r'^[A-Za-záéíóúÁÉÍÓÚñÑüÜ\s()\-,:.]+$')


class CategoriaForm(forms.Form):
    # El campo se llama nombre_categoria como en el Blade original.
    nombre_categoria = forms.CharField(
        min_length=3, max_length=100,
        error_messages={'required': 'El nombre de la categoría es obligatorio.',
                        'min_length': 'El nombre debe tener al menos 3 caracteres.'},
    )

    def __init__(self, *args, excluir_pk=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.excluir_pk = excluir_pk

    def clean_nombre_categoria(self):
        nombre = ' '.join(self.cleaned_data['nombre_categoria'].split())
        if not SOLO_CATEGORIA.match(nombre):
            raise ValidationError('El nombre de una categoría solo puede contener letras, espacios, '
                                  'guiones, paréntesis, comas, puntos y dos puntos (nunca números).')
        if Categoria.objects.filter(nombre__iexact=nombre).exclude(pk=self.excluir_pk).exists():
            raise ValidationError('Ya existe una categoría con ese nombre.')
        return nombre
