"""Correos de cuentas: código de cambio de contraseña y resultado de correcciones."""

import logging

from core.notificaciones import enviar_correo


logger = logging.getLogger(__name__)


def enviar_codigo_password(usuario, codigo):
    """Envía el código de 6 dígitos. Aquí SÍ se propaga el error: el usuario debe saber si no llegó."""
    enviar_correo(usuario.email, 'Donapp – Código para cambiar tu contraseña', 'cuentas/emails/codigo_cambio_password',
            {'nombre': usuario.nombre, 'codigo': codigo})


def notificar_correccion(usuario, campo, resultado, valor_nuevo='', motivo=''):
    """Avisa al usuario si su solicitud de corrección de datos fue aprobada o rechazada.
    Como en Laravel, un fallo de correo no debe impedir la resolución."""
    try:
        enviar_correo(usuario.email, f'Donapp – Tu solicitud de corrección fue {resultado}', 'cuentas/emails/notificacion_correccion',
                {'nombre': usuario.nombre, 'campo': campo, 'resultado': resultado,
                 'valor_nuevo': valor_nuevo, 'motivo': motivo})
        return True
    except Exception:
        logger.exception('No se pudo enviar la notificación de corrección a %s', usuario.email)
        return False
