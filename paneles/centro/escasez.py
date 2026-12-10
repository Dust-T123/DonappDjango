"""Escasez: qué hacer cuando muchas personas piden lo mismo y no alcanza para todas.

Reglas del turno justo (en este orden):
  1. Prioridad verificada por visita (urgente > alta > media > baja). Sin verificar va al final del grupo.
  2. Descanso: quien ya recibió algo de esa categoría en los últimos DIAS_DESCANSO días pasa después.
  3. Antigüedad: quien lleva más tiempo esperando va primero.
  4. Cantidad pedida: a igualdad, se atiende primero lo más pequeño (cubre a más hogares).
Cupo justo: si no alcanza para todos, cada hogar recibe stock // hogares en espera (mínimo 1, máximo lo que pidió)
y lo que sobra se reparte siguiendo la cola. Es una guía para el personal: la decisión final sigue siendo suya.
"""

from datetime import timedelta

from django.utils import timezone

from categorias.models import Categoria
from donaciones.models import AsignacionStock
from paneles.centro import prioridad, stock
from solicitudes.models import Solicitud

DIAS_DESCANSO = 30
TOP_COLA = 15
TOP_CATEGORIAS = 6


def recibieron_recientemente(dias=DIAS_DESCANSO):
    """{(solicitante_id, categoria_id)} con entregas o reservas recientes."""
    desde = timezone.now() - timedelta(days=dias)
    return set(AsignacionStock.objects.filter(
        estado__in=('reservada', 'entregada'), fecha__gte=desde, solicitud__categoria__isnull=False,
        solicitud__solicitante__isnull=False,
    ).values_list('solicitud__solicitante_id', 'solicitud__categoria_id'))


def cupo_justo(disponible, hogares, pedido):
    """Unidades que corresponden a un hogar que pidió `pedido` cuando hay `disponible` para `hogares`."""
    if hogares <= 0:
        return pedido
    return min(pedido, max(1, disponible // hogares)) if disponible > 0 else 0


def cola(categoria_id, disponible, recibieron=None):
    """Cola de turnos de una categoría con lo que se le podría asignar a cada solicitud."""
    recibieron = recibieron if recibieron is not None else recibieron_recientemente()
    ahora = timezone.now()
    filas = []
    for s in Solicitud.objects.filter(estado='pendiente', categoria_id=categoria_id,
                                      solicitante__isnull=False).select_related('solicitante'):
        p = prioridad.estado_prioridad(s.solicitante)
        descanso = (s.solicitante_id, categoria_id) in recibieron
        dias = (ahora - s.fecha_creacion).days
        filas.append({
            'solicitud': s, 'solicitante': s.solicitante, 'prioridad': p['texto'], 'verificada': p['verificada'],
            'descanso': descanso, 'dias': dias,
            '_orden': (p['rango'], descanso, -dias, s.cantidad, s.id),
        })
    filas.sort(key=lambda f: f['_orden'])
    hogares = len({f['solicitante'].id for f in filas})
    restante = disponible
    vistos = set()
    for n, f in enumerate(filas, 1):
        f['turno'] = n
        s = f['solicitud']
        base = cupo_justo(disponible, hogares, s.cantidad)
        # el cupo base se da a cada hogar una sola vez; otras solicitudes del mismo hogar esperan
        asignar = 0 if f['solicitante'].id in vistos else min(base, restante)
        vistos.add(f['solicitante'].id)
        f['asignar'] = asignar
        f['atendida'] = asignar > 0
        restante -= asignar
        del f['_orden']
    # lo que sobra del cupo parejo sigue la cola, sin pasar de lo pedido
    for f in filas:
        if restante <= 0:
            break
        if f['atendida']:
            extra = min(restante, f['solicitud'].cantidad - f['asignar'])
            f['asignar'] += extra
            restante -= extra
    return filas, hogares


def panorama():
    """Categorías donde se piden más unidades de las que hay, con su cola justa y recomendación."""
    aptos = stock.lotes_aptos()
    demanda = stock.demanda_por_categoria()
    recibieron = recibieron_recientemente()
    nombres = {c.id: c.nombre for c in Categoria.objects.all()}
    salida = []
    for cid, pedido in demanda.items():
        disp = sum(l.stock for l in aptos if l.categoria_id == cid)
        if pedido <= disp:
            continue
        filas, hogares = cola(cid, disp, recibieron)
        atendidos = sum(1 for f in filas if f['atendida'])
        faltan = pedido - disp
        if disp == 0:
            texto = (f'No hay stock apto: {hogares} hogar(es) esperan {pedido} unidad(es). '
                     'Lanza una campaña de recolección; mientras tanto nadie puede ser atendido.')
        else:
            cupo = max(1, disp // hogares) if hogares else 0
            texto = (f'Se pueden atender {atendidos} de {hogares} hogar(es) con un cupo justo de {cupo} unidad(es) '
                     f'por hogar. Para cubrir a todos faltan {faltan} unidad(es): organiza una campaña de recolección.')
        salida.append({'categoria': nombres.get(cid, 'Sin categoría'), 'pedido': pedido, 'stock': disp,
                       'faltan': faltan, 'hogares': hogares, 'atendidos': atendidos,
                       'cobertura': round(100 * disp / pedido) if pedido else 100,
                       'cola': filas[:TOP_COLA], 'mas': max(0, len(filas) - TOP_COLA), 'texto': texto})
    salida.sort(key=lambda d: -d['faltan'])
    return salida[:TOP_CATEGORIAS]
