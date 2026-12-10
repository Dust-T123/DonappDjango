from django import template

register = template.Library()

ETIQUETAS_CAMPO = {
    'nombre': 'Nombre', 'apellido': 'Apellido', 'tipoDocumento': 'Tipo de documento',
    'numDocumento': 'Número de documento', 'fechaNacimiento': 'Fecha de nacimiento',
}


@register.filter
def campo_legible(valor):
    """Nombre en español del campo de una corrección de datos (en la BD se guarda el identificador)."""
    return ETIQUETAS_CAMPO.get(valor, valor)


# ── Ayuda, contacto y copia de seguridad dentro de los paneles ─────────────
# Cada panel (administrador, asistente, donante) las muestra como una pestaña más,
# con el estilo del propio panel. Las etiquetas arman sus datos para no tocar las vistas de los paneles.

def _es_equipo(usuario):
    return getattr(usuario, 'rol', None) in ('asistente', 'administrador')


def _enlace_pestana(usuario, tab):
    """El panel del donante cambia de pestaña con ?tab=; los del equipo, con #ancla."""
    return f'?tab={tab}' if getattr(usuario, 'rol', None) == 'donante' else f'#{tab}'


@register.inclusion_tag('core/partials/panel_ayuda.html', takes_context=True)
def panel_ayuda(context):
    """Pestaña «Centro de ayuda»: mensajes frecuentes, por qué pasan y qué hacer."""
    from publico.ayuda import SECCIONES, SECCIONES_EQUIPO
    usuario = context['request'].user
    return {
        'secciones': SECCIONES + (SECCIONES_EQUIPO if _es_equipo(usuario) else []),
        'enlace_contacto': _enlace_pestana(usuario, 'ayuda-contacto'),
        'activa': context.get('tab_activo') == 'centro-ayuda',
    }


@register.inclusion_tag('core/partials/panel_soporte.html', takes_context=True)
def panel_soporte(context):
    """Pestaña «Ayuda y contacto»: formulario de ticket e historial de la persona."""
    from cuentas.models import TIPOS_TICKET, Ticket
    usuario = context['request'].user
    return {
        'csrf_token': context.get('csrf_token'),
        'tipos': TIPOS_TICKET,
        'tickets': Ticket.objects.filter(usuario=usuario)[:20],
        'enlace_ayuda': _enlace_pestana(usuario, 'centro-ayuda'),
        'es_equipo': _es_equipo(usuario),
        'enlace_bandeja': _enlace_pestana(usuario, 'bandeja-tickets'),
        'activa': context.get('tab_activo') == 'ayuda-contacto',
    }


@register.inclusion_tag('core/partials/panel_bandeja.html', takes_context=True)
def panel_bandeja(context):
    """Pestaña «Bandeja de tickets» (solo equipo): filtra por estado y responde."""
    from django.core.paginator import Paginator
    from cuentas import soporte
    from cuentas.models import ESTADOS_TICKET, Ticket
    request = context['request']
    estado = request.GET.get('t_estado', '')
    tickets = Ticket.objects.select_related('usuario', 'respondido_por')
    if estado in dict(ESTADOS_TICKET):
        tickets = tickets.filter(estado=estado)
    else:
        estado = ''
    return {
        'csrf_token': context.get('csrf_token'),
        'pagina': Paginator(tickets, 25).get_page(request.GET.get('t_pag')),
        'estado': estado, 'estados': ESTADOS_TICKET, 'minimo': soporte.RESPUESTA_MIN,
    }


@register.simple_tag
def tickets_abiertos():
    """Cantidad de tickets sin resolver (insignia del menú del equipo)."""
    from cuentas.models import Ticket
    return Ticket.objects.exclude(estado='resuelto').count()


@register.inclusion_tag('core/partials/modal_respaldo.html', takes_context=True)
def modal_respaldo(context):
    """Ventana de la copia de seguridad: una casilla por sección, con su cantidad de registros."""
    from paneles.views.respaldo import opciones_respaldo
    return {'csrf_token': context.get('csrf_token'), 'opciones': opciones_respaldo()}
