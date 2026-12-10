"""Soporte: la persona con cuenta envía un ticket; el equipo lo responde por correo y por avisos."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from cuentas import soporte
from cuentas.decorators import rol_requerido
from cuentas.models import ESTADOS_TICKET, TIPOS_TICKET, Ticket

EQUIPO = rol_requerido('asistente', 'administrador')


def _limpio(texto):
    return ' '.join((texto or '').split())


@login_required
def soporte_view(request):
    """Formulario de contacto + historial de tickets de la persona."""
    return render(request, 'cuentas/soporte.html', {
        'tipos': TIPOS_TICKET, 'tickets': Ticket.objects.filter(usuario=request.user)[:20],
        'es_equipo': request.user.rol in ('asistente', 'administrador'),
        'abiertos': Ticket.objects.exclude(estado='resuelto').count()
        if request.user.rol in ('asistente', 'administrador') else 0,
    })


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
    return redirect('soporte')


@EQUIPO
def soporte_bandeja(request):
    estado = request.GET.get('estado', '')
    tickets = Ticket.objects.select_related('usuario', 'respondido_por')
    if estado in dict(ESTADOS_TICKET):
        tickets = tickets.filter(estado=estado)
    pagina = Paginator(tickets, 25).get_page(request.GET.get('pag'))
    return render(request, 'cuentas/soporte_bandeja.html', {
        'pagina': pagina, 'estado': estado, 'estados': ESTADOS_TICKET, 'minimo': soporte.RESPUESTA_MIN})


@EQUIPO
@require_POST
def soporte_responder(request, pk):
    ticket = get_object_or_404(Ticket, pk=pk)
    if ticket.estado == 'resuelto':
        messages.error(request, f'El ticket {ticket.numero} ya fue resuelto y queda como constancia. '
                                'Si la persona necesita algo más, debe abrir un ticket nuevo.')
        return redirect('soporte_bandeja')
    if request.POST.get('accion') == 'revision':
        ticket.estado = 'en_revision'
        ticket.save(update_fields=['estado'])
        messages.success(request, f'El ticket {ticket.numero} quedó en revisión.')
        return redirect('soporte_bandeja')
    respuesta = (request.POST.get('respuesta') or '').strip()
    if len(respuesta) < soporte.RESPUESTA_MIN or len(respuesta) > 2000:
        messages.error(request, f'La respuesta debe tener entre {soporte.RESPUESTA_MIN} y 2000 caracteres.')
        return redirect('soporte_bandeja')
    ticket.respuesta, ticket.estado = respuesta, 'resuelto'
    ticket.respondido_por, ticket.respondido_en = request.user, timezone.now()
    ticket.save()
    if soporte.avisar_respuesta(ticket):
        messages.success(request, f'Respondiste el ticket {ticket.numero}: la persona lo recibe por correo y en sus avisos.')
    else:
        messages.warning(request, f'El ticket {ticket.numero} quedó resuelto y la persona lo ve en sus avisos, '
                                  'pero el correo no se pudo enviar. Revisa la configuración de correo.')
    return redirect('soporte_bandeja')
