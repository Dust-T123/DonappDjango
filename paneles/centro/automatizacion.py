"""Automatizaciones: el sistema revisa solo lo que antes tenía que revisar una persona.

Se ejecutan (1) al abrir el Centro Donapp el personal, como mucho cada 10 minutos, (2) con el
botón «Ejecutar revisión» y (3) por consola: ``python manage.py automatizar_donapp``.
Son idempotentes: ejecutarlas varias veces no duplica avisos ni visitas.
"""

from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from paneles.centro import riesgo, avisos, prioridad, stock
from categorias.models import Categoria
from donaciones.models import Donacion
from solicitudes.models import Solicitud
from visitas.models import VisitaDomiciliaria

DIAS_PRONTO_A_VENCER = 15
DIAS_DONACION_SIN_REVISAR = 7
DIAS_SOLICITUD_EN_ESPERA = 30
INTERVALO_MIN = 10


def crear_visita_verificacion(usuario, solicitud):
    """Crea (si hace falta) la visita que verificará la prioridad de quien pide ayuda."""
    if usuario is None or usuario.rol != 'donante' or prioridad.estado_prioridad(usuario)['verificada']:
        return None
    if riesgo.evaluar(solicitud, usuario)[0]:     # bajo riesgo: se puede aprobar sin visita
        return None
    if VisitaDomiciliaria.objects.filter(usuario=usuario, estado__in=('pendiente', 'aprobada')).exists():
        return None
    v = VisitaDomiciliaria.objects.create(
        usuario=usuario, direccion=usuario.direccion, estado='pendiente', automatica=True,
        motivo=f'Verificación automática de prioridad: la solicitud #{solicitud.id} no puede aprobarse sin visita.')
    avisos.notificar(usuario, 'Programamos una visita para verificar tu prioridad',
                     'Para poder entregarte lo que pediste, un asistente debe visitar tu domicilio. '
                     'Te avisaremos cuando se programe.', 'aviso', 'visitas', clave=f'vis-auto-{v.id}')
    avisos.nueva_visita(v)
    return v


def automatizar():
    """Corre todas las revisiones y devuelve un informe de lo que hizo."""
    informe = {'no_aptos_nuevos': 0, 'visitas_creadas': 0, 'solicitudes_desbloqueadas': 0, 'alertas': 0}
    hoy = stock.hoy()

    # 1) Productos vencidos o demasiado próximos a vencer → lista de no aptos
    nuevos = stock.sincronizar_aptitud()
    informe['no_aptos_nuevos'] = len(nuevos)
    if nuevos:
        unidades = sum(l.stock for l in nuevos)
        avisos.notificar_staff('Productos enviados a «no aptos»',
                               f'{len(nuevos)} lote(s) ({unidades} unidades) pasaron a la lista de no aptos por '
                               'vencimiento. Retíralos del almacén y regístralo en la bitácora.',
                               'alerta', 'stock', clave=f'no-aptos-{hoy.isoformat()}')
        informe['alertas'] += 1

    # 2) Lotes que vencerán pronto: avisar para entregarlos primero
    pronto = [l for l in stock.lotes_aptos() if l.fecha_vencimiento
              and l.fecha_vencimiento <= hoy + timedelta(days=DIAS_PRONTO_A_VENCER)]
    if pronto:
        avisos.notificar_staff('Productos por vencer',
                               f'{len(pronto)} lote(s) vencen en menos de {DIAS_PRONTO_A_VENCER} días: '
                               + ', '.join(f'«{l.descripcion}» ({l.fecha_vencimiento:%d/%m})' for l in pronto[:4])
                               + '. Entrégalos primero.', 'aviso', 'stock', clave=f'por-vencer-{hoy.isoformat()}')
        informe['alertas'] += 1

    # 3) Solicitudes pendientes de personas sin prioridad verificada → visita de verificación automática
    ya = set()
    for s in Solicitud.objects.filter(estado='pendiente', solicitante__estado='activo').select_related('solicitante'):
        if s.solicitante is None or s.solicitante_id in ya:
            continue
        ya.add(s.solicitante_id)
        if crear_visita_verificacion(s.solicitante, s):
            informe['visitas_creadas'] += 1

    # 4) Solicitudes en espera que ya tienen stock
    aptos = stock.lotes_aptos()
    listas = []
    for s in Solicitud.objects.filter(estado='pendiente').select_related('solicitante', 'categoria'):
        if stock.disponible_para(s, aptos) >= s.cantidad and prioridad.estado_prioridad(s.solicitante)['verificada']:
            listas.append(s)
    informe['solicitudes_desbloqueadas'] = len(listas)
    if listas:
        listas.sort(key=lambda s: (prioridad.rango(s.solicitante), s.fecha_creacion))
        avisos.notificar_staff('Solicitudes listas para decidir',
                               f'{len(listas)} solicitud(es) tienen stock y prioridad verificada. La primera por '
                               f'prioridad: #{listas[0].id} de {listas[0].solicitante.nombre} '
                               f'({prioridad.etiqueta(listas[0].solicitante)}).',
                               'aviso', 'donapp', clave=f'listas-{hoy.isoformat()}')

    # 5) Demanda mayor que el stock por categoría
    demanda = stock.demanda_por_categoria()
    for cat in Categoria.objects.filter(id__in=demanda.keys()):
        disp = sum(l.stock for l in stock.lotes_aptos(cat.id))
        if demanda[cat.id] > disp:
            avisos.notificar_staff('Demanda mayor que el stock',
                                   f'En «{cat.nombre}» se piden {demanda[cat.id]} unidades y hay {disp}. '
                                   'Organiza una campaña de recolección.', 'aviso', 'eventos',
                                   clave=f'deficit-{cat.id}-{hoy.isocalendar()[1]}')
            informe['alertas'] += 1

    # 6) Cosas que llevan demasiado tiempo esperando
    antiguas = Solicitud.objects.filter(estado='pendiente',
                                        fecha_creacion__lt=timezone.now() - timedelta(days=DIAS_SOLICITUD_EN_ESPERA)).count()
    if antiguas:
        avisos.notificar_staff('Solicitudes con mucha espera', f'{antiguas} solicitud(es) llevan más de '
                               f'{DIAS_SOLICITUD_EN_ESPERA} días pendientes. Resuélvelas o cancélalas con una explicación.',
                               'alerta', 'donapp', clave=f'antiguas-{hoy.isocalendar()[1]}')
    sin_revisar = Donacion.objects.filter(estado='pendiente',
                                          donantes__fecha_creacion__lt=hoy - timedelta(days=DIAS_DONACION_SIN_REVISAR)).distinct().count()
    if sin_revisar:
        avisos.notificar_staff('Donaciones sin revisar', f'{sin_revisar} donación(es) llevan más de '
                               f'{DIAS_DONACION_SIN_REVISAR} días sin revisar.', 'aviso', 'donapp',
                               clave=f'don-sin-revisar-{hoy.isocalendar()[1]}')

    # 7) Prioridades verificadas que están por vencer
    from cuentas.models import Usuario
    for u in Usuario.objects.filter(rol='donante', estado='activo', prioridad_verificada_en__isnull=False):
        p = prioridad.estado_prioridad(u)
        if p['por_vencer']:
            avisos.notificar(u, 'Tu verificación de prioridad vence pronto',
                             f'Vence en {p["dias_restantes"]} día(s). Solicita una visita domiciliaria para renovarla.',
                             'aviso', 'visitas', clave=f'prio-vence-{u.id}')
    cache.set('donapp_ultima_revision', timezone.now().isoformat(), None)
    return informe


def automatizar_si_toca():
    """Versión con freno: no corre más de una vez cada INTERVALO_MIN minutos."""
    if cache.add('donapp_revision_en_curso', 1, INTERVALO_MIN * 60):
        return automatizar()
    return None
