"""Soporte: la persona con cuenta envía un ticket; el equipo lo responde por correo y por avisos."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from cuentas import soporte
from cuentas.decorators import rol_requerido
from cuentas.models import TIPOS_TICKET, Ticket
from cuentas.utils import PANEL_POR_ROL
from core.vistas import a_panel

EQUIPO = rol_requerido('asistente', 'administrador')


def _al_panel(request, tab, **extra):
    """Vuelve a la pestaña indicada del panel del rol de quien actúa (sin panel: al inicio)."""
    if request.user.rol not in PANEL_POR_ROL:
        return redirect('index')
    return a_panel(PANEL_POR_ROL[request.user.rol], tab, **extra)


def _limpio(texto):
    return ' '.join((texto or '').split())


@login_required
def soporte_view(request):
    """«Ayuda y contacto» vive dentro del panel de cada rol: esta ruta solo lleva hasta allí."""
    return _al_panel(request, 'ayuda-contacto')


@login_required
@require_POST
def soporte_crear(request):
    tipo = request.POST.get('tipo', '')
    asunto = _limpio(request.POST.get('asunto'))[:120]
    mensaje = (request.POST.get('mensaje') or '').strip()
    if tipo not in dict(TIPOS_TICKET):
        messages.error(request, 'Elige el tipo de mensaje (duda, algo no funciona, sugerencia u otro).')
    elif len(asunto) < 5:
        messages.error(request, 'El asunto debe tener al menos 5 caracteres.')
    elif len(mensaje) < 20:
        messages.error(request, 'Cuéntanos con más detalle (mínimo 20 caracteres) qué pasó o qué necesitas.')
    elif len(mensaje) > 2000:
        messages.error(request, 'El mensaje es demasiado largo: el máximo es 2000 caracteres.')
    elif (motivo := soporte.limite_alcanzado(request.user)):
        messages.error(request, motivo)
    else:
        ticket = Ticket.objects.create(usuario=request.user, tipo=tipo, asunto=asunto, mensaje=mensaje)
        soporte.avisar_creacion(ticket)
        messages.success(request, f'Recibimos tu mensaje con el número {ticket.numero}. '
                                  'Te responderemos por correo y en la sección «Avisos».')
    return _al_panel(request, 'ayuda-contacto')


@EQUIPO
def soporte_bandeja(request):
    """La bandeja es una pestaña del panel; se conservan el filtro y la página pedidos."""
    extra = {k: v for k, v in (('t_estado', request.GET.get('estado', '')), ('t_pag', request.GET.get('pag', ''))) if v}
    return _al_panel(request, 'bandeja-tickets', **extra)


@EQUIPO
@require_POST
def soporte_responder(request, pk):
    ticket = get_object_or_404(Ticket, pk=pk)
    if ticket.estado == 'resuelto':
        messages.error(request, f'El ticket {ticket.numero} ya fue resuelto y queda como constancia. '
                                'Si la persona necesita algo más, debe abrir un ticket nuevo.')
        return _al_panel(request, 'bandeja-tickets')
    if request.POST.get('accion') == 'revision':
        ticket.estado = 'en_revision'
        ticket.save(update_fields=['estado'])
        messages.success(request, f'El ticket {ticket.numero} quedó en revisión.')
        return _al_panel(request, 'bandeja-tickets')
    respuesta = (request.POST.get('respuesta') or '').strip()
    if len(respuesta) < soporte.RESPUESTA_MIN or len(respuesta) > 2000:
        messages.error(request, f'La respuesta debe tener entre {soporte.RESPUESTA_MIN} y 2000 caracteres.')
        return _al_panel(request, 'bandeja-tickets')
    ticket.respuesta, ticket.estado = respuesta, 'resuelto'
    ticket.respondido_por, ticket.respondido_en = request.user, timezone.now()
    ticket.save()
    if soporte.avisar_respuesta(ticket):
        messages.success(request, f'Respondiste el ticket {ticket.numero}: la persona lo recibe por correo y en sus avisos.')
    else:
        messages.warning(request, f'El ticket {ticket.numero} quedó resuelto y la persona lo ve en sus avisos, '
                                  'pero el correo no se pudo enviar. Revisa la configuración de correo.')
    return _al_panel(request, 'bandeja-tickets')
