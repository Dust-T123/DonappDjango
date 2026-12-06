"""Correo transaccional genérico (cambios de estado)."""

import logging

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string


logger = logging.getLogger(__name__)


def enviar_correo(destino, asunto, plantilla, contexto):
    """`plantilla` es la ruta SIN extensión (p. ej. 'cuentas/emails/codigo_cambio_password'): se usan
    <plantilla>.txt y <plantilla>.html. Así cada app guarda sus propios correos."""
    mensaje = EmailMultiAlternatives(asunto, render_to_string(f'{plantilla}.txt', contexto), to=[destino])
    mensaje.attach_alternative(render_to_string(f'{plantilla}.html', contexto), 'text/html')
    mensaje.send()


def notificar_estado(usuario, tipo, nuevo_estado, observacion=''):
    """Avisa al usuario el cambio de estado de su donación, solicitud o visita.

    Igual que en Laravel, un fallo de correo NO debe impedir el cambio de estado:
    se registra en el log y se continúa. Devuelve True si se envió.
    """
    try:
        enviar_correo(usuario.email, f'Donapp – Actualización de tu {tipo}', 'core/emails/notificacion_estado',
                {'nombre': usuario.nombre, 'tipo': tipo, 'estado': nuevo_estado, 'observacion': observacion})
        return True
    except Exception:
        logger.exception('No se pudo enviar la notificación de estado a %s', usuario.email)
        return False
