"""Solicitudes: acciones del donante y cambio de estado por el personal."""

from django.contrib import messages
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from core.forms import EstadoGestionForm
from core.notificaciones import notificar_estado
from core.utils import ESTADO_CANCELADO
from core.vistas import a_panel, primer_error
from cuentas.decorators import rol_requerido
from cuentas.utils import volver_al_panel
from solicitudes.forms import SolicitudForm
from solicitudes.models import Solicitud


@rol_requerido('donante')
@require_POST
def solicitud_crear(request):
    form = SolicitudForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'solicitudes')
    # En Laravel idGestor se llenaba con el propio solicitante; aquí queda vacío
    # hasta que un asistente/administrador la gestione.
    Solicitud.objects.create(descripcion=form.cleaned_data['descripcion'], estado='pendiente',
                             solicitante=request.user, categoria=form.cleaned_data['idCategoria'])
    messages.success(request, '¡Solicitud registrada! Queda pendiente de revisión.')
    return a_panel('dashboard_usuario', 'solicitudes')


@rol_requerido('donante')
@require_POST
def solicitud_editar(request, pk):
    solicitud = get_object_or_404(Solicitud, pk=pk, solicitante=request.user, estado='pendiente')
    form = SolicitudForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'solicitudes')
    solicitud.descripcion = form.cleaned_data['descripcion']
    solicitud.categoria = form.cleaned_data['idCategoria']
    solicitud.save()
    messages.success(request, 'Solicitud actualizada correctamente.')
    return a_panel('dashboard_usuario', 'solicitudes')


@rol_requerido('donante')
@require_POST
def solicitud_cancelar(request, pk):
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
    solicitud = get_object_or_404(Solicitud.objects.select_related('solicitante'), pk=pk)
    form = EstadoGestionForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'donapp')
    if solicitud.estado == ESTADO_CANCELADO:
        messages.error(request, 'Esta solicitud está cancelada y queda como constancia en el historial; '
                                'no se puede modificar su estado.')
        return volver_al_panel(request, 'donapp')
    solicitud.estado = form.cleaned_data['estado']
    solicitud.observacion = form.cleaned_data['observacion'] or None
    solicitud.gestor = request.user
    solicitud.save(update_fields=['estado', 'observacion', 'gestor'])
    if solicitud.solicitante:
        notificar_estado(solicitud.solicitante, 'solicitud', solicitud.estado, solicitud.observacion or '')
    messages.success(request, 'Estado actualizado.')
    return volver_al_panel(request, 'donapp')
