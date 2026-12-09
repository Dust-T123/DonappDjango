"""Gestión de eventos."""

from django.contrib import messages
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.utils import ESTADOS_FINALES_EVENTO
from core.vistas import a_panel, primer_error
from cuentas.decorators import rol_requerido
from cuentas.utils import PANEL_ADMIN, volver_al_panel
from eventos.forms import EstadoEventoForm, EventoForm
from eventos.models import Evento


@rol_requerido('asistente', 'administrador')
@require_POST
def evento_crear(request):
    from paneles.centro import decisiones
    form = EventoForm(request.POST, request.FILES, nuevo=True)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'eventos')
    c = form.cleaned_data
    Evento.objects.create(
        nombre=c['titulo_pub'] or c['nombre_evento'], contenido=c['contenido_pub'], imagen=c['imagen_pub'] or None,
        fecha_publicacion=timezone.localdate(), fecha_inicio=c['fecha_inicio'], fecha_fin=c['fecha_fin'],
        lugar=c['lugar_entrega'], estado=c['estado_evento'] or 'borrador')
    messages.success(request, 'Evento creado.')
    return volver_al_panel(request, 'eventos')


@rol_requerido('asistente', 'administrador')
@require_POST
def evento_editar(request, pk):
    from paneles.centro import decisiones
    evento = get_object_or_404(Evento, pk=pk)
    if evento.estado in ESTADOS_FINALES_EVENTO:
        messages.error(request, f'Este evento está {evento.estado} y queda como constancia: ya no se puede modificar.')
        return volver_al_panel(request, 'eventos')
    form = EventoForm(request.POST, request.FILES, nuevo=False)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'eventos')
    c = form.cleaned_data
    evento.nombre, evento.contenido = c['titulo_pub'] or c['nombre_evento'], c['contenido_pub']
    evento.fecha_inicio, evento.fecha_fin, evento.lugar = c['fecha_inicio'], c['fecha_fin'], c['lugar_entrega']
    evento.estado = c['estado_evento'] or evento.estado
    if c['imagen_pub']:
        evento.imagen = c['imagen_pub']
    evento.save()
    messages.success(request, 'Evento actualizado.')
    return volver_al_panel(request, 'eventos')


@rol_requerido('asistente', 'administrador')
@require_POST
def evento_estado(request, pk):
    from paneles.centro import decisiones
    evento = get_object_or_404(Evento, pk=pk)
    if evento.estado in ESTADOS_FINALES_EVENTO:
        messages.error(request, f'Este evento está {evento.estado} y queda como constancia: ya no se puede modificar.')
        return volver_al_panel(request, 'eventos')
    form = EstadoEventoForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'eventos')
    nuevo = form.cleaned_data['estado']
    resultado = decisiones.decidir(request, decisiones.evaluar_evento(evento, nuevo, request.user))
    if not resultado.ok:
        (messages.warning if resultado.nivel == 'warning' else messages.error)(request, resultado.mensaje)
        return volver_al_panel(request, 'eventos')
    evento.estado = nuevo
    evento.save(update_fields=['estado'])
    messages.success(request, 'Estado del evento actualizado a: '
                              + evento.estado.replace('_', ' ').capitalize())
    return volver_al_panel(request, 'eventos')


@rol_requerido('administrador')
@require_POST
def evento_eliminar(request, pk):
    from paneles.centro import decisiones
    get_object_or_404(Evento, pk=pk).delete()
    messages.success(request, 'Evento eliminado.')
    return a_panel(PANEL_ADMIN, 'eventos')
