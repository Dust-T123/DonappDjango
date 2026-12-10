"""Copia de seguridad descargable por secciones (solo administradores)."""

import gzip
import io
import json
import logging

from django.apps import apps
from django.contrib import messages
from django.core.cache import cache
from django.core.management import call_command
from django.http import HttpResponse
from django.shortcuts import redirect

from paneles.centro import respaldo_aviso
from django.utils import timezone
from django.views.decorators.http import require_POST

from cuentas.decorators import rol_requerido

logger = logging.getLogger(__name__)
ESPERA_SEG = 60

# clave → (título, icono, descripción, modelos, secciones que necesita para poder restaurarse)
SECCIONES = {
    'usuarios': ('Usuarios y cuentas', 'fa-users', 'Datos personales y contraseñas de todas las cuentas.',
                 ['cuentas.Usuario'], ()),
    'correcciones': ('Correcciones de datos', 'fa-id-card', 'Solicitudes de corrección de nombre, documento y fecha.',
                     ['cuentas.CorreccionDatos'], ('usuarios',)),
    'categorias': ('Categorías', 'fa-tags', 'Categorías y los datos que pide cada una.',
                   ['categorias.Categoria'], ('usuarios',)),
    'donaciones': ('Donaciones', 'fa-hand-holding-heart', 'Donaciones, sus donantes y el stock disponible.',
                   ['donaciones.Donacion', 'donaciones.DonacionUsuario'], ('usuarios', 'categorias')),
    'solicitudes': ('Solicitudes', 'fa-clipboard-list', 'Solicitudes de ayuda y su estado.',
                    ['solicitudes.Solicitud'], ('usuarios', 'categorias')),
    'stock': ('Movimientos de stock', 'fa-warehouse', 'Entradas, salidas y asignaciones de stock a solicitudes.',
              ['donaciones.AsignacionStock', 'donaciones.MovimientoStock'], ('usuarios', 'categorias', 'donaciones', 'solicitudes')),
    'eventos': ('Eventos', 'fa-calendar-days', 'Eventos publicados por la Fundación.', ['eventos.Evento'], ()),
    'visitas': ('Visitas domiciliarias', 'fa-house-chimney-user', 'Visitas y sus observaciones.',
                ['visitas.VisitaDomiciliaria', 'visitas.VisitaObservacion'], ('usuarios',)),
    'tickets': ('Tickets de soporte', 'fa-headset', 'Mensajes de ayuda y sus respuestas.', ['cuentas.Ticket'], ('usuarios',)),
    'bitacora': ('Bitácora y avisos', 'fa-bell', 'Observaciones de seguimiento y avisos dentro del sistema.',
                 ['cuentas.Bitacora', 'cuentas.Notificacion'], ('usuarios',)),
}


def opciones_respaldo():
    """Lista para la ventana: cada sección con su cantidad de registros y lo que necesita."""
    return [{
        'clave': clave, 'titulo': titulo, 'icono': icono, 'descripcion': descripcion,
        'requiere': ' '.join(requiere), 'requiere_titulos': ', '.join(SECCIONES[r][0] for r in requiere),
        'registros': sum(apps.get_model(m).objects.count() for m in modelos),
    } for clave, (titulo, icono, descripcion, modelos, requiere) in SECCIONES.items()]


def _con_dependencias(elegidas):
    """Añade las secciones de las que dependen las elegidas (sin ellas la copia no se podría restaurar)."""
    todas = set(elegidas)
    for clave in elegidas:
        todas.update(SECCIONES[clave][4])
    return [c for c in SECCIONES if c in todas]


def _sin_claves(texto_json):
    """Vacía las contraseñas cifradas: la copia sirve para consultar datos, no para restaurar accesos."""
    datos = json.loads(texto_json)
    for d in datos:
        if d['model'] == 'cuentas.usuario':
            d['fields']['password'] = ''
    return json.dumps(datos, ensure_ascii=False)


@rol_requerido('administrador')
@require_POST
def respaldo_descargar(request):
    """Genera un .json.gz con las secciones elegidas (restaurable con `manage.py loaddata`).
    Contiene datos personales: se guarda en un lugar seguro. No incluye archivos subidos (imágenes ni documentos).
    Una copia por minuto y administrador."""
    elegidas = [c for c in dict.fromkeys(request.POST.getlist('secciones')) if c in SECCIONES]
    if not elegidas:
        messages.error(request, 'Elige al menos una sección para la copia de seguridad.')
        return redirect('dashboard_administrador')
    clave = f'respaldo:{request.user.pk}'
    if cache.get(clave):
        messages.error(request, 'Ya generaste una copia hace menos de un minuto. Espera un momento e inténtalo de nuevo.')
        return redirect('dashboard_administrador')
    secciones = _con_dependencias(elegidas)
    modelos = [m for c in secciones for m in SECCIONES[c][3]]
    quitar_claves = request.POST.get('sin_claves') == '1' and 'usuarios' in secciones
    cache.set(clave, 1, ESPERA_SEG)
    salida = io.StringIO()
    try:
        call_command('dumpdata', *modelos, stdout=salida)
        contenido = _sin_claves(salida.getvalue()) if quitar_claves else salida.getvalue()
    except Exception as e:
        logger.exception('Falló la copia de seguridad')
        cache.delete(clave)
        messages.error(request, 'No se pudo generar la copia de seguridad. Inténtalo de nuevo en unos minutos; si se repite, avisa al equipo técnico.')
        return redirect('dashboard_administrador')
    logger.warning('Copia de seguridad descargada por usuario=%s secciones=%s sin_claves=%s',
                   request.user.pk, ','.join(secciones), quitar_claves)
    if len(secciones) == len(SECCIONES):   # solo la copia completa reinicia el reloj del aviso
        respaldo_aviso.registrar(request.user)
    tipo = 'completa' if len(secciones) == len(SECCIONES) else 'parcial'
    nombre = f'donapp_respaldo_{tipo}_{timezone.localtime():%Y%m%d_%H%M}.json.gz'
    respuesta = HttpResponse(gzip.compress(contenido.encode('utf-8')), content_type='application/gzip')
    respuesta['Content-Disposition'] = f'attachment; filename="{nombre}"'
    return respuesta
