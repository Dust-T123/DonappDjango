"""Formularios genéricos compartidos por varias apps."""

from django import forms

from core.utils import opciones


# Estados válidos al gestionar una donación o una solicitud (mismos valores que ESTADOS_DONACION/ESTADOS_SOLICITUD;
# una prueba comprueba que no se desincronicen).
ESTADOS_GESTION = opciones('pendiente', 'aprobada', 'rechazada', 'completada', 'cancelada')

OBSERVACION_ESTADO_MAX = 200   # donacion.observacion es varchar(200)


class EstadoGestionForm(forms.Form):
    """Cambio de estado de una donación o solicitud, con observación opcional."""
    estado = forms.ChoiceField(choices=ESTADOS_GESTION, error_messages={'required': 'Selecciona un estado.',
                                                                           'invalid_choice': 'El estado no es válido.'})
    # donacion.observacion es varchar(200): con 250 el guardado fallaba (error 500).
    observacion = forms.CharField(required=False, max_length=OBSERVACION_ESTADO_MAX,
                                  error_messages={'max_length': f'La observación no puede superar {OBSERVACION_ESTADO_MAX} caracteres.'})

    def clean(self):
        datos = super().clean()
        # Regla que el JS ya exigía en pantalla; ahora también en el servidor.
        if datos.get('estado') == 'rechazada' and not (datos.get('observacion') or '').strip():
            self.add_error('observacion', 'La observación es obligatoria al rechazar.')
        return datos
