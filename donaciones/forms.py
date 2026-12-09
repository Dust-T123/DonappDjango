"""Formularios de donaciones."""

from django import forms

from categorias import atributos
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

    fechaVencimiento = forms.DateField(
        required=False, error_messages={'invalid': 'La fecha de vencimiento no es válida.'}
    )

    def clean(self):
        datos = super().clean()
        categoria = datos.get('idCategoria')
        datos['atributos'] = None
        if categoria is not None:
            valores, error_atributos = atributos.leer(categoria, self.data, 'donacion')
            if error_atributos:
                self.add_error(None, error_atributos)
            datos['atributos'] = valores or None
        if categoria is not None and 'fechaVencimiento' not in self.errors:
            from paneles.centro import stock
            error, apto, motivo = stock.validar_lote(categoria, datos.get('fechaVencimiento'))
            if error:
                self.add_error('fechaVencimiento', error)
            elif not apto:
                self.add_error('fechaVencimiento', motivo + ' Por seguridad no recibimos productos tan próximos a vencer.')
        return datos
