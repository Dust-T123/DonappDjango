"""Visitas domiciliarias: acciones del donante y gestión por el personal."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.notificaciones import notificar_estado
from core.vistas import a_panel, primer_error
from cuentas.decorators import rol_requerido
from cuentas.utils import volver_al_panel
from visitas.forms import EstadoVisitaForm, NotaVisitaForm, VisitaForm
from visitas.models import (
    ESTADOS_ACTIVOS_VISITA,
    ESTADOS_FINALES_VISITA,
    VisitaDomiciliaria,
    VisitaObservacion,
)


@rol_requerido('donante')
@require_POST
def visita_crear(request):
    from paneles.centro import avisos, decisiones
    # Solo una visita activa (pendiente o aprobada) a la vez por usuario.
    if VisitaDomiciliaria.objects.filter(usuario=request.user, estado__in=ESTADOS_ACTIVOS_VISITA).exists():
        messages.error(request, 'Ya tienes una visita domiciliaria pendiente o aprobada. '
                                'Espera a que se resuelva o cancélala antes de solicitar otra.')
        return a_panel('dashboard_usuario', 'visitas')
    form = VisitaForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'visitas')
    c = form.cleaned_data
    visita = VisitaDomiciliaria.objects.create(usuario=request.user, direccion=c['direccion'], motivo=c['motivo'],
                                      fecha_preferida=c['fechaPreferida'], estado='pendiente')
    avisos.nueva_visita(visita)
    messages.success(request, 'Tu solicitud de visita domiciliaria fue enviada. '
                              'Un asistente o administrador la revisará pronto.')
    return a_panel('dashboard_usuario', 'visitas')


@rol_requerido('donante')
@require_POST
def visita_cancelar(request, pk):
    from paneles.centro import avisos, decisiones
    visita = get_object_or_404(VisitaDomiciliaria, pk=pk, usuario=request.user)
    if visita.estado != 'pendiente':
        messages.error(request, 'Solo puedes cancelar visitas que aún están pendientes.')
        return a_panel('dashboard_usuario', 'visitas')
    visita.estado, visita.fecha_resolucion = 'cancelada', timezone.now()
    visita.save()
    messages.success(request, 'Visita cancelada.')
    return a_panel('dashboard_usuario', 'visitas')


@rol_requerido('donante')
@require_POST
def visita_nota_donante(request, pk):
    from paneles.centro import avisos, decisiones
    visita = get_object_or_404(VisitaDomiciliaria, pk=pk, usuario=request.user)
    form = NotaVisitaForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'visitas')
    VisitaObservacion.objects.create(visita=visita, usuario=request.user, texto=form.cleaned_data['texto'])
    messages.success(request, 'Nota agregada.')
    return a_panel('dashboard_usuario', 'visitas')


@rol_requerido('asistente', 'administrador')
@require_POST
def visita_estado(request, pk):
    from paneles.centro import avisos, decisiones
    visita = get_object_or_404(VisitaDomiciliaria.objects.select_related('usuario'), pk=pk)
    form = EstadoVisitaForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'visitas')
    # Una visita finalizada queda como constancia: solo admite notas de bitácora.
    if visita.estado in ESTADOS_FINALES_VISITA:
        messages.error(request, 'Esta visita ya fue finalizada y no se puede modificar su estado.')
        return volver_al_panel(request, 'visitas')
    c = form.cleaned_data
    nueva_prioridad = (request.POST.get('prioridad') or '').strip().lower()
    evaluacion = decisiones.evaluar_visita(visita, c['estado'], request.user, nueva_prioridad, c['observacion'])
    resultado = decisiones.decidir(request, evaluacion)
    if not resultado.ok:
        (messages.warning if resultado.nivel == 'warning' else messages.error)(request, resultado.mensaje)
        return volver_al_panel(request, 'visitas')
    decisiones.aplicar_visita(visita, c['estado'], c['observacion'], request.user, nueva_prioridad, resultado)
    if c['estado'] == 'realizada':
        messages.success(request, f'Visita realizada: la prioridad de {visita.usuario.nombre} quedó verificada como {nueva_prioridad.upper()}.')
    else:
        messages.success(request, 'Estado de la visita actualizado.')
    return volver_al_panel(request, 'visitas')


@rol_requerido('asistente', 'administrador')
@require_POST
def visita_nota_personal(request, pk):
    from paneles.centro import avisos, decisiones
    visita = get_object_or_404(VisitaDomiciliaria.objects.select_related('usuario'), pk=pk)
    form = NotaVisitaForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'visitas')
    with transaction.atomic():
        VisitaObservacion.objects.create(visita=visita, usuario=request.user, texto=form.cleaned_data['texto'])
        if visita.usuario.rol == 'donante':
            visita.usuario.observacion_visita = form.cleaned_data['texto']
            visita.usuario.save(update_fields=['observacion_visita'])
    messages.success(request, 'Nota agregada a la bitácora.')
    return volver_al_panel(request, 'visitas')
