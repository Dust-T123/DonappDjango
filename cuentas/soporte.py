"""Soporte: reglas anti-abuso y correos/avisos de los tickets."""

import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from core.notificaciones import enviar_correo
from cuentas.models import Notificacion, Ticket, Usuario

logger = logging.getLogger(__name__)

MAX_ABIERTOS = 3          # tickets sin resolver por persona
MAX_POR_DIA = 5           # tickets creados en 24 horas por persona
RESPUESTA_MIN = 10


def limite_alcanzado(usuario):
    """Devuelve el motivo si la persona no puede crear otro ticket, o None."""
    if Ticket.objects.filter(usuario=usuario).exclude(estado='resuelto').count() >= MAX_ABIERTOS:
        return (f'Ya tienes {MAX_ABIERTOS} tickets sin resolver. Espera la respuesta del equipo antes de enviar otro.')
    desde = timezone.now() - timedelta(hours=24)
    if Ticket.objects.filter(usuario=usuario, creado__gte=desde).count() >= MAX_POR_DIA:
        return f'Alcanzaste el máximo de {MAX_POR_DIA} tickets en 24 horas. Inténtalo mañana.'
    return None


def _destinatarios_equipo():
    if settings.SOPORTE_EMAIL:
        return [settings.SOPORTE_EMAIL]
    return list(Usuario.objects.filter(rol='administrador', estado='activo').values_list('email', flat=True))


def avisar_creacion(ticket):
    """Confirmación a la persona y aviso al equipo. Un fallo de correo no impide crear el ticket."""
    contexto = {'ticket': ticket, 'nombre': ticket.usuario.nombre}
    try:
        enviar_correo(ticket.usuario.email, f'Donapp – Recibimos tu mensaje {ticket.numero}',
                      'cuentas/emails/ticket_recibido', contexto)
    except Exception:
        logger.exception('No se pudo confirmar el ticket %s', ticket.numero)
    Notificacion.objects.bulk_create([
        Notificacion(usuario=u, nivel='aviso', titulo=f'Nuevo ticket {ticket.numero}',
                     mensaje=f'{ticket.get_tipo_display()}: {ticket.asunto}'[:380], clave=f'ticket_nuevo:{ticket.pk}')
        for u in Usuario.objects.filter(rol__in=('asistente', 'administrador'), estado='activo')])
    for destino in _destinatarios_equipo():
        try:
            enviar_correo(destino, f'Donapp – Nuevo ticket {ticket.numero}: {ticket.get_tipo_display()}',
                          'cuentas/emails/ticket_nuevo', contexto)
        except Exception:
            logger.exception('No se pudo avisar al equipo del ticket %s', ticket.numero)


def avisar_respuesta(ticket):
    """Aviso dentro del sistema + correo. Devuelve True si el correo salió."""
    Notificacion.objects.create(
        usuario=ticket.usuario, nivel='exito', titulo=f'Respondimos tu ticket {ticket.numero}',
        mensaje=ticket.respuesta[:380], clave=f'ticket:{ticket.pk}')
    try:
        enviar_correo(ticket.usuario.email, f'Donapp – Respuesta a tu ticket {ticket.numero}',
                      'cuentas/emails/ticket_respuesta', {'ticket': ticket, 'nombre': ticket.usuario.nombre})
        return True
    except Exception:
        logger.exception('No se pudo enviar la respuesta del ticket %s', ticket.numero)
        return False
