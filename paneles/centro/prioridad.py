"""Prioridad de un donante/solicitante y su verificación por visita domiciliaria.

Cualquiera puede decir que tiene prioridad alta: por eso la prioridad solo CUENTA cuando
una visita domiciliaria REALIZADA la verificó (`Usuario.prioridad_verificada_en`) y la
verificación sigue vigente (un año por defecto, `DONAPP_VIGENCIA_PRIORIDAD_DIAS`).
Una prioridad "declarada" (cargada a mano o importada) se muestra, pero se trata como
"sin verificar": no habilita entregas.
"""

from django.conf import settings
from django.utils import timezone

RANGO = {'urgente': 0, 'alta': 1, 'media': 2, 'baja': 3}
SIN_PRIORIDAD = 4
ETIQUETA = {'urgente': 'Urgente', 'alta': 'Alta', 'media': 'Media', 'baja': 'Baja'}


def vigencia_dias():
    return getattr(settings, 'DONAPP_VIGENCIA_PRIORIDAD_DIAS', 365)


def estado_prioridad(usuario):
    """Estado de la prioridad de un usuario: declarada, verificada, vigencia y rango efectivo."""
    declarada = usuario.prioridad if usuario else None
    verificada_en = getattr(usuario, 'prioridad_verificada_en', None)
    dias_desde, dias_restantes, vigente = None, None, False
    if declarada and verificada_en:
        dias_desde = (timezone.now() - verificada_en).days
        dias_restantes = vigencia_dias() - dias_desde
        vigente = dias_restantes >= 0
    if not declarada:
        texto = 'Sin prioridad asignada'
    elif vigente:
        texto = f'{ETIQUETA[declarada]} (verificada por visita)'
    elif verificada_en:
        texto = f'{ETIQUETA[declarada]} (verificación vencida)'
    else:
        texto = f'{ETIQUETA[declarada]} (sin verificar)'
    return {
        'declarada': declarada, 'verificada': vigente, 'verificada_en': verificada_en,
        'dias_restantes': dias_restantes,
        'por_vencer': vigente and dias_restantes <= 30,
        'efectiva': declarada if vigente else None,
        'rango': RANGO[declarada] if vigente else SIN_PRIORIDAD,
        'texto': texto,
    }


def rango(usuario):
    return estado_prioridad(usuario)['rango']


def etiqueta(usuario):
    return estado_prioridad(usuario)['texto']
