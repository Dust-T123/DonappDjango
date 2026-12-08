"""Formularios de eventos."""

from datetime import date

from django import forms

from eventos.models import ESTADOS_EVENTO


class EventoForm(forms.Form):
    nombre_evento = forms.CharField(min_length=3, max_length=150,
                                    error_messages={'required': 'El nombre del evento es obligatorio.',
                                                    'min_length': 'El nombre del evento debe tener al menos 3 caracteres.'})
    fecha_inicio = forms.DateField(error_messages={'required': 'La fecha de inicio es obligatoria.',
                                                   'invalid': 'La fecha de inicio no es válida.'})
    fecha_fin = forms.DateField(error_messages={'required': 'La fecha de fin es obligatoria.',
                                                'invalid': 'La fecha de fin no es válida.'})
    lugar_entrega = forms.CharField(min_length=3, max_length=255,
                                    error_messages={'required': 'El lugar de entrega es obligatorio.',
                                                    'min_length': 'El lugar debe tener al menos 3 caracteres.'})
    # Se guarda en evento.nombre (varchar 150): con 200 el servidor fallaba al guardar.
    titulo_pub = forms.CharField(min_length=3, max_length=150,
                                 error_messages={'required': 'El título de la publicación es obligatorio.',
                                                 'min_length': 'El título debe tener al menos 3 caracteres.',
                                                 'max_length': 'El título no puede superar 150 caracteres.'})
    contenido_pub = forms.CharField(min_length=10, max_length=500,
                                    error_messages={'required': 'El contenido es obligatorio.',
                                                    'min_length': 'El contenido debe tener al menos 10 caracteres.'})
    estado_evento = forms.ChoiceField(choices=ESTADOS_EVENTO, required=False,
                                      error_messages={'invalid_choice': 'El estado del evento no es válido.'})
    imagen_pub = forms.ImageField(required=False, error_messages={'invalid_image': 'La imagen no es válida.'})

    def __init__(self, *args, nuevo=True, **kwargs):
        super().__init__(*args, **kwargs)
        # Al crear no se aceptan fechas pasadas; al editar sí (un evento ya iniciado se puede corregir).
        self.nuevo = nuevo

    def clean(self):
        datos = super().clean()
        inicio, fin = datos.get('fecha_inicio'), datos.get('fecha_fin')
        if self.nuevo:
            if inicio and inicio < date.today():
                self.add_error('fecha_inicio', 'No se pueden crear eventos con fechas pasadas. '
                                               'Selecciona hoy o una fecha futura.')
            elif fin and fin < date.today():
                self.add_error('fecha_fin', 'La fecha de fin debe ser hoy o una fecha futura, '
                                            'y no puede ser anterior a la de inicio.')
        if inicio and fin and fin < inicio and 'fecha_fin' not in self.errors:
            self.add_error('fecha_fin', 'La fecha de fin no puede ser anterior a la de inicio.')
        return datos


class EstadoEventoForm(forms.Form):
    estado = forms.ChoiceField(choices=ESTADOS_EVENTO, error_messages={'required': 'Selecciona un estado.',
                                                                         'invalid_choice': 'El estado no es válido.'})
