"""Solicitudes: acciones del donante y cambio de estado por el personal."""

from django.contrib import messages
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from core.forms import EstadoGestionForm
from core.notificaciones import notificar_estado
from core.utils import ESTADOS_FINALES
from core.vistas import a_panel, primer_error
from cuentas.decorators import rol_requerido
from cuentas.utils import volver_al_panel
from solicitudes.forms import SolicitudForm
from solicitudes.models import Solicitud


@rol_requerido('donante')
@require_POST
def solicitud_crear(request):
    from paneles.centro import automatizacion, avisos, decisiones, stock
    form = SolicitudForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'solicitudes')
    # En Laravel idGestor se llenaba con el propio solicitante; aquí queda vacío
    # hasta que un asistente/administrador la gestione.
    c = form.cleaned_data
    pendientes = Solicitud.objects.filter(solicitante=request.user, estado='pendiente')
    if pendientes.count() >= 5:
        messages.error(request, 'Ya tienes 5 solicitudes pendientes. Espera a que el equipo las resuelva o cancela alguna antes de pedir más.')
        return a_panel('dashboard_usuario', 'solicitudes')
    for prev in pendientes.filter(categoria=c['idCategoria']):
        mismo = (c.get('articulo') and stock.normalizar(prev.articulo) == stock.normalizar(c['articulo'])) \
            or stock.normalizar(prev.descripcion) == stock.normalizar(c['descripcion'])
        if mismo and (prev.atributos or None) == c['atributos']:
            messages.error(request, 'Ya tienes una solicitud pendiente de ese mismo artículo. Cancélala o espera su respuesta.')
            return a_panel('dashboard_usuario', 'solicitudes')
    solicitud = Solicitud.objects.create(
        descripcion=c['descripcion'], estado='pendiente', solicitante=request.user,
        categoria=c['idCategoria'], cantidad=c.get('cantidad') or 1, articulo=c.get('articulo') or '',
        atributos=c['atributos'], acepta_similar=c['acepta_similar'])
    avisos.nueva_solicitud(solicitud)
    visita = automatizacion.crear_visita_verificacion(request.user, solicitud)
    disponible = stock.disponible_para(solicitud)
    if disponible >= solicitud.cantidad:
        mensaje = '¡Solicitud registrada! Hay stock disponible de ese artículo; queda pendiente de revisión.'
        nivel = messages.success
    else:
        mensaje = f'Solicitud registrada, pero hoy NO hay stock suficiente de ese artículo (disponible: {disponible}). Quedará en espera y te avisaremos cuando entre stock.'
        nivel = messages.warning
    if visita:
        mensaje += ' Además creamos una visita domiciliaria para verificar tu prioridad: sin ella no se puede aprobar.'
    nivel(request, mensaje)
    return a_panel('dashboard_usuario', 'solicitudes')


@rol_requerido('donante')
@require_POST
def solicitud_editar(request, pk):
    from paneles.centro import automatizacion, avisos, decisiones, stock
    solicitud = get_object_or_404(Solicitud, pk=pk, solicitante=request.user, estado='pendiente')
    form = SolicitudForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'solicitudes')
    solicitud.descripcion = form.cleaned_data['descripcion']
    solicitud.categoria = form.cleaned_data['idCategoria']
    solicitud.cantidad = form.cleaned_data.get('cantidad') or 1
    solicitud.articulo = form.cleaned_data.get('articulo') or ''
    solicitud.atributos = form.cleaned_data['atributos']
    solicitud.acepta_similar = form.cleaned_data['acepta_similar']
    solicitud.save()
    messages.success(request, 'Solicitud actualizada correctamente.')
    return a_panel('dashboard_usuario', 'solicitudes')


@rol_requerido('donante')
@require_POST
def solicitud_cancelar(request, pk):
    from paneles.centro import automatizacion, avisos, decisiones, stock
    solicitud = get_object_or_404(Solicitud, pk=pk, solicitante=request.user, estado='pendiente')
    # No se borra: queda en el historial con estado "cancelada" (igual que las visitas domiciliarias).
    solicitud.estado = 'cancelada'
    solicitud.observacion = 'Cancelada por el solicitante.'
    solicitud.save(update_fields=['estado', 'observacion'])
    messages.success(request, 'Solicitud cancelada correctamente. Seguirá visible en tu historial.')
    return a_panel('dashboard_usuario', 'solicitudes')


@rol_requerido('asistente', 'administrador')
@require_POST
def solicitud_estado(request, pk):
    from paneles.centro import automatizacion, avisos, decisiones, stock
    solicitud = get_object_or_404(Solicitud.objects.select_related('solicitante'), pk=pk)
    form = EstadoGestionForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'donapp')
    if solicitud.estado in ESTADOS_FINALES:
        messages.error(request, f'Esta solicitud está {solicitud.estado} y queda como constancia en el historial; '
                                'no se puede modificar su estado.')
        return volver_al_panel(request, 'donapp')
    nuevo, observacion = form.cleaned_data['estado'], form.cleaned_data['observacion'] or None
    resultado = decisiones.decidir(request, decisiones.evaluar_solicitud(solicitud, nuevo, request.user))
    if not resultado.ok:
        (messages.warning if resultado.nivel == 'warning' else messages.error)(request, resultado.mensaje)
        return volver_al_panel(request, 'donapp')
    entregadas = None
    if nuevo == 'completada' and (request.POST.get('cantidad_entregada') or '').strip():
        texto = request.POST['cantidad_entregada'].strip()
        reservadas = stock.reservado(solicitud)
        if not texto.isdigit() or not 1 <= int(texto) <= reservadas:
            messages.error(request, f'Las unidades entregadas deben estar entre 1 y {reservadas} (lo reservado).')
            return volver_al_panel(request, 'donapp')
        entregadas = int(texto)
    try:
        decisiones.aplicar_solicitud(solicitud, nuevo, observacion, request.user, resultado, entregadas)
    except decisiones.ErrorDeDecision as e:
        messages.error(request, str(e))
        return volver_al_panel(request, 'donapp')
    if nuevo == 'aprobada':
        messages.success(request, f'Solicitud aprobada: se reservaron {solicitud.cantidad} unidad(es) del stock.')
    else:
        messages.success(request, 'Estado actualizado.')
    return volver_al_panel(request, 'donapp')
