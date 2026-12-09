"""Donaciones: acciones del donante y cambio de estado por el personal."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from core.forms import EstadoGestionForm
from core.notificaciones import notificar_estado
from core.utils import ESTADOS_FINALES
from core.vistas import a_panel, primer_error
from cuentas.decorators import rol_requerido
from cuentas.utils import volver_al_panel
from donaciones.forms import DonacionForm
from donaciones.models import Donacion, DonacionUsuario


@rol_requerido('donante')
@require_POST
def donacion_crear(request):
    from paneles.centro import avisos, decisiones, stock
    form = DonacionForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'donaciones')
    c = form.cleaned_data
    with transaction.atomic():
        donacion = Donacion.objects.create(
            descripcion=c['descripcion'], imagen=c['imagen'] or None, estado='pendiente',
            stock=c['stock'], categoria=c['idCategoria'], fecha_vencimiento=c.get('fechaVencimiento'),
            atributos=c['atributos'])
        DonacionUsuario.objects.create(donante=request.user, donacion=donacion)
    avisos.nueva_donacion(donacion, request.user)
    messages.success(request, '¡Donación registrada! Queda pendiente de revisión.')
    return a_panel('dashboard_usuario', 'donaciones')


@rol_requerido('donante')
@require_POST
def donacion_editar(request, pk):
    from paneles.centro import avisos, decisiones, stock
    # Solo se edita una donación propia y todavía pendiente.
    donacion = get_object_or_404(Donacion, pk=pk, donantes__donante=request.user, estado='pendiente')
    form = DonacionForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'donaciones')
    c = form.cleaned_data
    donacion.descripcion, donacion.categoria, donacion.stock = c['descripcion'], c['idCategoria'], c['stock']
    donacion.fecha_vencimiento = c.get('fechaVencimiento')
    donacion.atributos = c['atributos']
    if c['imagen']:
        donacion.imagen = c['imagen']
    donacion.save()
    messages.success(request, 'Donación actualizada correctamente.')
    return a_panel('dashboard_usuario', 'donaciones')


@rol_requerido('donante')
@require_POST
def donacion_cancelar(request, pk):
    from paneles.centro import avisos, decisiones, stock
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
    from paneles.centro import avisos, decisiones, stock
    donacion = get_object_or_404(Donacion, pk=pk)
    form = EstadoGestionForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'donapp')
    if donacion.estado in ESTADOS_FINALES:
        messages.error(request, f'Esta donación está {donacion.estado} y queda como constancia en el historial; '
                                'no se puede modificar su estado.')
        return volver_al_panel(request, 'donapp')
    from datetime import datetime
    raw_venc = request.POST.get('fecha_vencimiento')
    vencimiento = None
    if raw_venc:
        try:
            vencimiento = datetime.strptime(raw_venc, '%Y-%m-%d').date()
        except ValueError:
            vencimiento = None
    nuevo, observacion = form.cleaned_data['estado'], form.cleaned_data['observacion'] or None
    evaluacion = decisiones.evaluar_donacion(donacion, nuevo, request.user, vencimiento)
    resultado = decisiones.decidir(request, evaluacion)
    if not resultado.ok:
        (messages.warning if resultado.nivel == 'warning' else messages.error)(request, resultado.mensaje)
        return volver_al_panel(request, 'donapp')
    try:
        donacion = decisiones.aplicar_donacion(donacion, nuevo, observacion, request.user, resultado, vencimiento)
    except decisiones.ErrorDeDecision as e:
        messages.error(request, str(e))
        return volver_al_panel(request, 'donapp')
    if nuevo == 'aprobada' and not donacion.apto:
        messages.warning(request, f'Donación aprobada, pero enviada a la lista de NO APTOS: {donacion.motivo_no_apto}')
    elif nuevo == 'aprobada':
        messages.success(request, 'Donación aprobada: ya forma parte del inventario.')
    else:
        messages.success(request, 'Estado actualizado.')
    return volver_al_panel(request, 'donapp')
