"""Copia de seguridad descargable (solo administradores)."""

import gzip
import io
import logging

from django.core.cache import cache
from django.core.management import call_command
from django.http import HttpResponse
from django.shortcuts import redirect
from django.contrib import messages
from django.utils import timezone
from django.views.decorators.http import require_POST

from cuentas.decorators import rol_requerido

logger = logging.getLogger(__name__)
ESPERA_SEG = 60
EXCLUIR = ['contenttypes', 'sessions', 'auth.permission', 'admin.logentry']


@rol_requerido('administrador')
@require_POST
def respaldo_descargar(request):
    """Genera un archivo .json.gz con todos los datos (restaurable con `manage.py loaddata`).
    Contiene datos personales y contraseñas cifradas: se guarda en un lugar seguro. Una por minuto."""
    clave = f'respaldo:{request.user.pk}'
    if cache.get(clave):
        messages.error(request, 'Ya generaste una copia hace menos de un minuto. Espera un momento e inténtalo de nuevo.')
        return redirect('dashboard_administrador')
    cache.set(clave, 1, ESPERA_SEG)
    salida = io.StringIO()
    try:
        call_command('dumpdata', exclude=EXCLUIR, stdout=salida)
    except Exception as e:
        logger.exception('Falló la copia de seguridad')
        cache.delete(clave)
        messages.error(request, f'No se pudo generar la copia de seguridad: {e.__class__.__name__}: {e}')
        return redirect('dashboard_administrador')
    logger.warning('Copia de seguridad descargada por usuario=%s', request.user.pk)
    nombre = f'donapp_respaldo_{timezone.localtime():%Y%m%d_%H%M}.json.gz'
    respuesta = HttpResponse(gzip.compress(salida.getvalue().encode('utf-8')), content_type='application/gzip')
    respuesta['Content-Disposition'] = f'attachment; filename="{nombre}"'
    return respuesta
