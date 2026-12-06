"""Donaciones: acciones del donante y cambio de estado por el personal."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from core.forms import EstadoGestionForm
from core.notificaciones import notificar_estado
from core.utils import ESTADO_CANCELADO
from core.vistas import a_panel, primer_error
from cuentas.decorators import rol_requerido
from cuentas.utils import volver_al_panel
from donaciones.forms import DonacionForm
from donaciones.models import Donacion, DonacionUsuario


@rol_requerido('donante')
@require_POST
def donacion_crear(request):
    form = DonacionForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'donaciones')
    c = form.cleaned_data
    with transaction.atomic():
        donacion = Donacion.objects.create(
            descripcion=c['descripcion'], imagen=c['imagen'] or None, estado='pendiente',
            stock=c['stock'], categoria=c['idCategoria'])
        DonacionUsuario.objects.create(donante=request.user, donacion=donacion)
    messages.success(request, '¡Donación registrada! Queda pendiente de revisión.')
    return a_panel('dashboard_usuario', 'donaciones')


@rol_requerido('donante')
@require_POST
def donacion_editar(request, pk):
    # Solo se edita una donación propia y todavía pendiente.
    donacion = get_object_or_404(Donacion, pk=pk, donantes__donante=request.user, estado='pendiente')
    form = DonacionForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'donaciones')
    c = form.cleaned_data
    donacion.descripcion, donacion.categoria, donacion.stock = c['descripcion'], c['idCategoria'], c['stock']
    if c['imagen']:
        donacion.imagen = c['imagen']
    donacion.save()
    messages.success(request, 'Donación actualizada correctamente.')
    return a_panel('dashboard_usuario', 'donaciones')


@rol_requerido('donante')
@require_POST
def donacion_cancelar(request, pk):
    donacion = get_object_or_404(Donacion, pk=pk, donantes__donante=request.user, estado='pendiente')
    # No se borra: queda en el historial con estado "cancelada" (igual que las visitas domiciliarias).
    donacion.estado = 'cancelada'
    donacion.observacion = 'Cancelada por el donante.'
    donacion.save(update_fields=['estado', 'observacion'])
    messages.success(request, 'Donación cancelada correctamente. Seguirá visible en tu historial.')
    return a_panel('dashboard_usuario', 'donaciones')


@rol_requerido('asistente', 'administrador')
@require_POST
def donacion_estado(request, pk):
    donacion = get_object_or_404(Donacion, pk=pk)
    form = EstadoGestionForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'donapp')
    if donacion.estado == ESTADO_CANCELADO:
        messages.error(request, 'Esta donación está cancelada y queda como constancia en el historial; '
                                'no se puede modificar su estado.')
        return volver_al_panel(request, 'donapp')
    donacion.estado = form.cleaned_data['estado']
    donacion.observacion = form.cleaned_data['observacion'] or None
    donacion.save(update_fields=['estado', 'observacion'])
    registro = DonacionUsuario.objects.filter(donacion=donacion, donante__isnull=False) \
        .select_related('donante').order_by('id').first()
    if registro:
        notificar_estado(registro.donante, 'donación', donacion.estado, donacion.observacion or '')
    messages.success(request, 'Estado actualizado.')
    return volver_al_panel(request, 'donapp')
