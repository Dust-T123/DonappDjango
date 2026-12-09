"""Aprobación de correcciones de datos con doble control y acceso al soporte."""

import logging

from django.contrib import messages
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from core.vistas import a_panel, almacen_privado, primer_error
from cuentas.correcciones import ATRIBUTO_CORRECCION
from cuentas.decorators import rol_requerido
from cuentas.forms import RechazoCorreccionForm, validar_numero_documento, validar_valor_correccion
from cuentas.models import CorreccionDatos, Usuario
from cuentas.notificaciones import notificar_correccion
from cuentas.utils import PANEL_ADMIN


logger = logging.getLogger(__name__)

# Firmas de archivo permitidas para el soporte -> (tipo MIME real, extensión)
FIRMAS_SOPORTE = ((b'%PDF-', 'application/pdf', 'pdf'), (b'\x89PNG\r\n\x1a\n', 'image/png', 'png'),
                  (b'\xff\xd8\xff', 'image/jpeg', 'jpg'))


def _validar_valor_correccion(campo, valor, usuario):
    from paneles.centro import avisos, decisiones
    """Devuelve (valor_normalizado, None) o (None, mensaje_de_error).

    El formato lo valida `validar_valor_correccion` (el mismo que se aplica al crear la
    solicitud); aquí se añade solo lo que depende de la base de datos."""
    valor, error = validar_valor_correccion(campo, valor, usuario)
    if error:
        return None, error
    if campo == 'tipoDocumento':
        # El nuevo tipo debe ser coherente con el número que el usuario tiene hoy.
        error = validar_numero_documento(valor, usuario.num_documento)
        if error:
            return None, ('El número actual del documento no es válido para ese tipo. Corrige primero '
                          'el número de documento. ' + error)
    if campo == 'numDocumento' and Usuario.objects.filter(num_documento__iexact=valor) \
            .exclude(pk=usuario.pk).exists():
        return None, 'Ese número de documento ya está registrado por otro usuario.'
    return valor, None


def _purgar_soporte(correccion):
    from paneles.centro import avisos, decisiones
    """Borra el documento de identidad al resolver la solicitud (retención limitada)."""
    if correccion.soporte_ruta:
        try:
            almacen_privado().delete(correccion.soporte_ruta)
        except OSError:
            logger.exception('No se pudo borrar el soporte %s', correccion.soporte_ruta)
        correccion.soporte_ruta = correccion.soporte_mime = None
        correccion.save(update_fields=['soporte_ruta', 'soporte_mime'])


@rol_requerido('administrador')
@require_POST
def correccion_aprobar(request, pk):
    from paneles.centro import avisos, decisiones
    """Aplica el cambio real al usuario. Nunca la aprueba quien la solicitó."""
    with transaction.atomic():
        correccion = get_object_or_404(CorreccionDatos.objects.select_for_update(), pk=pk)
        if correccion.estado != 'pendiente':
            messages.error(request, 'Esta solicitud ya fue resuelta anteriormente.')
            return a_panel(PANEL_ADMIN, 'usuarios')
        if correccion.solicitante_id == request.user.pk:
            messages.error(request, 'No puedes aprobar una solicitud de corrección que tú mismo pediste. '
                                    'Debe hacerlo otro administrador.')
            return a_panel(PANEL_ADMIN, 'usuarios')
        resultado = decisiones.decidir(request, decisiones.evaluar_correccion(correccion, request.user))
        if not resultado.ok:
            (messages.warning if resultado.nivel == 'warning' else messages.error)(request, resultado.mensaje)
            return a_panel(PANEL_ADMIN, 'usuarios')
        afectado = correccion.usuario
        valor, error = _validar_valor_correccion(correccion.campo, correccion.valor_nuevo.strip(), afectado)
        if error:
            messages.error(request, error)
            return a_panel(PANEL_ADMIN, 'usuarios')
        atributo = ATRIBUTO_CORRECCION[correccion.campo]
        setattr(afectado, atributo, valor)
        afectado.save(update_fields=[atributo])
        correccion.estado, correccion.aprobador = 'aprobada', request.user
        correccion.fecha_resolucion = timezone.now()
        correccion.save(update_fields=['estado', 'aprobador', 'fecha_resolucion'])
    _purgar_soporte(correccion)
    notificar_correccion(afectado, correccion.campo, 'aprobada', valor_nuevo=str(valor))
    avisos.notificar(afectado, 'Corrección de datos aprobada', f'Se corrigió tu {correccion.campo}.', 'exito', 'perfil')
    decisiones.anotar(afectado, request.user, 'decision', f'Corrección de {correccion.campo} aprobada por {request.user.nombre}.')
    messages.success(request, 'Corrección aprobada y aplicada al usuario.')
    return a_panel(PANEL_ADMIN, 'usuarios')


@rol_requerido('administrador')
@require_POST
def correccion_rechazar(request, pk):
    from paneles.centro import avisos, decisiones
    form = RechazoCorreccionForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel(PANEL_ADMIN, 'usuarios')
    motivo = form.cleaned_data['motivo']
    with transaction.atomic():
        correccion = get_object_or_404(CorreccionDatos.objects.select_for_update(), pk=pk)
        if correccion.estado != 'pendiente':
            messages.error(request, 'Esta solicitud ya fue resuelta anteriormente.')
            return a_panel(PANEL_ADMIN, 'usuarios')
        correccion.estado, correccion.aprobador = 'rechazada', request.user
        correccion.fecha_resolucion, correccion.observacion_resolucion = timezone.now(), motivo or None
        correccion.save(update_fields=['estado', 'aprobador', 'fecha_resolucion', 'observacion_resolucion'])
    _purgar_soporte(correccion)
    notificar_correccion(correccion.usuario, correccion.campo, 'rechazada', motivo=motivo)
    messages.success(request, 'Corrección rechazada.')
    return a_panel(PANEL_ADMIN, 'usuarios')


@rol_requerido('administrador')
@require_GET
def correccion_soporte(request, pk):
    from paneles.centro import avisos, decisiones
    """Muestra el documento solo a un administrador distinto de quien pidió la corrección,
    y deja registro de quién lo consultó y cuándo (responsabilidad demostrada, Ley 1581)."""
    correccion = get_object_or_404(CorreccionDatos, pk=pk)
    if correccion.solicitante_id == request.user.pk:
        return HttpResponseForbidden('No puedes ver el soporte de una solicitud que tú mismo hiciste.')
    almacen = almacen_privado()
    if not correccion.soporte_ruta or not almacen.exists(correccion.soporte_ruta):
        raise Http404('El soporte ya no está disponible (fue purgado o la solicitud ya se resolvió).')
    archivo = almacen.open(correccion.soporte_ruta, 'rb')
    cabecera = archivo.read(8)
    archivo.seek(0)
    tipo, extension = next(((t, e) for firma, t, e in FIRMAS_SOPORTE if cabecera.startswith(firma)), (None, None))
    if tipo is None:  # contenido que no es ni PDF ni imagen: no se sirve
        archivo.close()
        raise Http404('El archivo de soporte no es válido.')
    logger.info('Consulta de soporte de corrección: correccion=%s admin=%s fecha=%s',
                correccion.pk, request.user.pk, timezone.now().isoformat())
    respuesta = FileResponse(archivo, content_type=tipo)
    respuesta['Content-Disposition'] = f'inline; filename="soporte-correccion-{pk}.{extension}"'
    respuesta['X-Content-Type-Options'] = 'nosniff'
    respuesta['Cache-Control'] = 'private, no-store'
    return respuesta
