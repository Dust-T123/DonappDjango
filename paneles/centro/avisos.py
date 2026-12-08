"""Notificaciones dentro del sistema: no dependen del correo.

`notificar` evita duplicados: si ya hay un aviso SIN LEER con la misma `clave` para esa
persona, no crea otro (así las automatizaciones pueden correr muchas veces sin llenar la bandeja).
"""

from paneles.centro import prioridad, stock
from cuentas.models import Notificacion, Usuario


def notificar(usuario, titulo, mensaje, nivel='info', enlace='', clave=''):
    if usuario is None:
        return None
    if clave and Notificacion.objects.filter(usuario=usuario, clave=clave, leida=False).exists():
        return None
    return Notificacion.objects.create(usuario=usuario, titulo=titulo[:120], mensaje=mensaje[:400],
                                       nivel=nivel, enlace=enlace, clave=clave[:80])


def notificar_staff(titulo, mensaje, nivel='aviso', enlace='', clave='', solo_admin=False):
    roles = ('administrador',) if solo_admin else ('asistente', 'administrador')
    for u in Usuario.objects.filter(rol__in=roles, estado='activo'):
        notificar(u, titulo, mensaje, nivel, enlace, clave)


# ── Eventos del negocio ──────────────────────────────────────────────────────

def nueva_donacion(donacion, donante):
    aviso = ''
    if donacion.categoria and donacion.categoria.exige_vencimiento and not donacion.fecha_vencimiento:
        aviso = ' ¡Falta fecha de vencimiento!'
    motivo = stock.razon_no_apto(donacion)
    nivel = 'aviso' if (motivo or aviso) else 'info'
    notificar_staff(
        f'Nueva donación #{donacion.id}',
        f'{donante.nombre} ofrece {donacion.stock}× «{donacion.descripcion}». '
        f'Donante: {prioridad.etiqueta(donante)}.{aviso}{" No apto: " + motivo if motivo else ""}',
        nivel, 'donapp', clave=f'don-nueva-{donacion.id}')


def nueva_solicitud(solicitud):
    disp = stock.disponible_para(solicitud)
    quien = solicitud.solicitante
    if disp >= solicitud.cantidad:
        estado_stock, nivel = f'Stock disponible: {disp}.', 'info'
    elif disp > 0:
        estado_stock, nivel = f'Stock insuficiente: hay {disp} y pide {solicitud.cantidad}.', 'aviso'
    else:
        estado_stock, nivel = 'SIN STOCK de este ítem: no podrá aprobarse todavía.', 'alerta'
    notificar_staff(
        f'Nueva solicitud #{solicitud.id}',
        f'{quien.nombre} pide {solicitud.cantidad}× «{solicitud.descripcion}». '
        f'Prioridad: {prioridad.etiqueta(quien)}. {estado_stock}',
        nivel, 'donapp', clave=f'sol-nueva-{solicitud.id}')


def nueva_visita(visita):
    notificar_staff(
        f'Visita domiciliaria solicitada #{visita.id}',
        f'{visita.usuario.nombre} pidió una visita. Prioridad actual: {prioridad.etiqueta(visita.usuario)}. '
        f'Motivo: {visita.motivo[:120]}',
        'aviso', 'visitas', clave=f'vis-nueva-{visita.id}')


def estado_cambiado(usuario, objeto, estado, observacion='', enlace='', extra=''):
    """Aviso al donante/solicitante cuando el personal resuelve algo suyo."""
    nivel = {'aprobada': 'exito', 'completada': 'exito', 'realizada': 'exito', 'rechazada': 'alerta',
             'cancelada': 'aviso'}.get(estado, 'info')
    texto = f'Tu {objeto} cambió a «{estado}».'
    if extra:
        texto += f' {extra}'
    if observacion:
        texto += f' Motivo/observación: {observacion}'
    notificar(usuario, f'{objeto.capitalize()}: {estado}', texto, nivel, enlace)


def stock_nuevo(donacion):
    """Una donación aprobada trae stock: avisa de las solicitudes pendientes que ya pueden evaluarse."""
    from solicitudes.models import Solicitud
    if donacion.categoria_id is None or stock.razon_no_apto(donacion):
        return 0
    desbloqueadas = [s for s in Solicitud.objects.filter(estado='pendiente', categoria_id=donacion.categoria_id)
                     .select_related('solicitante') if stock.coincide(donacion, s)]
    for s in desbloqueadas:
        notificar(s.solicitante, 'Ya hay stock de lo que pediste',
                  f'Entró stock de «{donacion.descripcion}». Tu solicitud #{s.id} será evaluada pronto.',
                  'exito', 'solicitudes', clave=f'sol-stock-{s.id}')
    if desbloqueadas:
        notificar_staff('Solicitudes con stock disponible',
                        f'La donación #{donacion.id} desbloquea {len(desbloqueadas)} solicitud(es) pendiente(s): '
                        f'#{", #".join(str(s.id) for s in desbloqueadas[:8])}. Revísalas por prioridad.',
                        'aviso', 'donapp', clave=f'stock-nuevo-{donacion.id}')
    return len(desbloqueadas)
