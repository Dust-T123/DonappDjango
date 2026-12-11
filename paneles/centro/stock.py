"""Reglas de stock: todo lo que entra por donaciones y sale por solicitudes pasa por aquí.

- Una donación APROBADA es un lote del inventario; `Donacion.stock` son las unidades
  que todavía quedan disponibles en ese lote.
- Un lote es APTO si no está vencido ni dentro del margen de vigencia mínima
  (`DONAPP_DIAS_MIN_VIGENCIA`, 7 días por defecto) y nadie lo marcó como no apto.
  Los lotes no aptos no se pueden entregar y se listan aparte.
- Aprobar una solicitud RESERVA unidades de los lotes aptos (primero los que vencen antes);
  rechazarla/cancelarla las DEVUELVE; completarla las marca como ENTREGADAS.
"""

import re
import unicodedata
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from categorias import atributos
from donaciones.models import AsignacionStock, Donacion
from solicitudes.models import Solicitud

STOCK_BAJO = getattr(settings, 'DONAPP_STOCK_BAJO', 5)
PALABRAS_VACIAS = {'para', 'unas', 'unos', 'como', 'esta', 'este', 'necesito', 'necesita', 'quiero', 'tengo',
                   'favor', 'ayuda', 'donde', 'desde', 'hasta', 'muy', 'mas', 'con', 'sin', 'los', 'las',
                   'del', 'por', 'que', 'una', 'uno', 'solicito', 'solicitud', 'urgente', 'nuevo', 'nueva',
                   'usado', 'usada', 'buen', 'buena', 'estado'}


def margen_dias():
    return getattr(settings, 'DONAPP_DIAS_MIN_VIGENCIA', 7)


def hoy():
    return timezone.localdate()


def limite_vigencia():
    """Un lote que vence antes de esta fecha ya no es apto para entregar."""
    return hoy() + timedelta(days=margen_dias())


# ── Texto / coincidencia de artículos ────────────────────────────────────────

def normalizar(texto):
    texto = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9 ]+', ' ', texto.lower()).strip()


def _raiz(palabra):
    for sufijo in ('es', 's'):
        if len(palabra) > 5 and palabra.endswith(sufijo):
            return palabra[:-len(sufijo)]
    return palabra


def palabras(texto):
    return {_raiz(p) for p in normalizar(texto).split() if len(p) >= 4 and p not in PALABRAS_VACIAS}


def _mismo_articulo(lote, solicitud):
    if solicitud.articulo:
        return normalizar(solicitud.articulo) == normalizar(lote.descripcion)
    return bool(palabras(solicitud.descripcion) & palabras(lote.descripcion))


def compatibilidad(lote, solicitud):
    """(nivel, orden): 'exacta', 'similar' o None según el artículo y la talla/tamaño."""
    nivel, orden = atributos.comparar(solicitud.categoria, solicitud.atributos, lote.atributos)
    if nivel is None:
        return None, 0
    # Con talla indicada, dentro de la categoría manda la talla; el texto solo ordena.
    por_talla = bool((solicitud.atributos or {}).get('talla') and (lote.atributos or {}).get('talla'))
    if _mismo_articulo(lote, solicitud):
        return nivel, orden
    pedido = palabras(f'{solicitud.articulo} {solicitud.descripcion}')
    if pedido & palabras(lote.descripcion):
        return 'similar', max(orden, 4)
    if por_talla and not solicitud.articulo:
        return 'similar', max(orden, 5)
    return None, 0


def coincide(lote, solicitud):
    """¿Se le puede entregar este lote? Lo similar solo cuenta si la persona lo aceptó."""
    nivel, _ = compatibilidad(lote, solicitud)
    return nivel == 'exacta' or (nivel == 'similar' and solicitud.acepta_similar)


# ── Aptitud ──────────────────────────────────────────────────────────────────

def razon_no_apto(donacion):
    """Motivo por el que un lote no se puede entregar, o None si es apto."""
    if not donacion.apto:
        return donacion.motivo_no_apto or 'Marcado como no apto.'
    venc = donacion.fecha_vencimiento
    if venc:
        if venc < hoy():
            return f'Vencido el {venc:%d/%m/%Y}.'
        if venc < limite_vigencia():
            return f'Vence el {venc:%d/%m/%Y} (menos de {margen_dias()} días): demasiado próximo.'
    return None


def validar_lote(categoria, fecha_vencimiento):
    """Reglas de vencimiento de una donación nueva.

    Devuelve (error, apto, motivo). `error` bloquea el registro; si no hay error pero el
    producto es demasiado próximo a vencer, `apto` es False y `motivo` lo explica.
    """
    if categoria is not None and categoria.exige_vencimiento and not fecha_vencimiento:
        return (f'La categoría «{categoria.nombre}» exige fecha de vencimiento.', True, None)
    if fecha_vencimiento:
        if fecha_vencimiento < hoy():
            return (f'El producto está vencido ({fecha_vencimiento:%d/%m/%Y}); no puede recibirse.', True, None)
        if fecha_vencimiento < limite_vigencia():
            return (None, False, f'Vence el {fecha_vencimiento:%d/%m/%Y} (menos de {margen_dias()} días): demasiado próximo.')
    return (None, True, None)


def lotes_aprobados():
    return Donacion.objects.filter(estado='aprobada', stock__gt=0).select_related('categoria')


def lotes_aptos(categoria_id=None):
    lotes = [d for d in lotes_aprobados().filter(**({'categoria_id': categoria_id} if categoria_id else {}))
             if razon_no_apto(d) is None]
    return sorted(lotes, key=lambda d: (d.fecha_vencimiento is None, d.fecha_vencimiento or hoy(), d.id))


def lotes_no_aptos():
    """Lotes aprobados con unidades que no se pueden entregar, con su motivo."""
    salida = []
    for d in lotes_aprobados():
        motivo = razon_no_apto(d)
        if motivo:
            d.motivo = motivo
            salida.append(d)
    return sorted(salida, key=lambda d: (d.fecha_vencimiento is None, d.fecha_vencimiento or hoy(), d.id))


def lotes_para(solicitud, aptos=None):
    """Lotes aptos que pueden cubrir la solicitud, los que vencen primero van primero."""
    if solicitud.categoria_id is None:
        return []
    if aptos is None:
        aptos = lotes_aptos(solicitud.categoria_id)
    salida = [l for l in aptos if l.categoria_id == solicitud.categoria_id and coincide(l, solicitud)]
    return sorted(salida, key=lambda l: compatibilidad(l, solicitud)[1])   # lo exacto primero


def exactas_para(solicitud, aptos=None):
    return sum(l.stock for l in lotes_para(solicitud, aptos) if compatibilidad(l, solicitud)[0] == 'exacta')


def parecidos_para(solicitud, aptos):
    return [l for l in aptos if l.categoria_id == solicitud.categoria_id
            and compatibilidad(l, solicitud)[0] == 'similar']


def disponible_para(solicitud, aptos=None):
    return sum(l.stock for l in lotes_para(solicitud, aptos))


def no_aptos_para(solicitud):
    return sum(l.stock for l in lotes_no_aptos() if l.categoria_id == solicitud.categoria_id and coincide(l, solicitud))


def articulos_disponibles(categoria_id=None):
    """[{'articulo','categoria','cantidad','lotes','vence'}] solo con lo apto."""
    grupos = {}
    for l in lotes_aptos(categoria_id):
        g = grupos.setdefault((normalizar(l.descripcion), l.categoria_id), {
            'articulo': l.descripcion, 'categoria': l.categoria.nombre if l.categoria else '—',
            'idCategoria': l.categoria_id, 'cantidad': 0, 'lotes': 0, 'vence': None})
        g['cantidad'] += l.stock
        g['lotes'] += 1
        if l.fecha_vencimiento and (g['vence'] is None or l.fecha_vencimiento < g['vence']):
            g['vence'] = l.fecha_vencimiento
    return sorted(grupos.values(), key=lambda g: (-g['cantidad'], g['articulo']))


def unidades_aptas():
    return sum(l.stock for l in lotes_aptos())


def unidades_no_aptas():
    return sum(l.stock for l in lotes_no_aptos())


# ── Compromisos (reservas) ───────────────────────────────────────────────────

def comprometido(donacion):
    """Unidades de este lote reservadas para solicitudes aprobadas que aún no se entregan."""
    return AsignacionStock.objects.filter(donacion=donacion, estado='reservada') \
        .aggregate(t=Sum('cantidad'))['t'] or 0


@transaction.atomic
def reservar(solicitud):
    """Descuenta del stock las unidades de la solicitud. Devuelve [(lote, cantidad)].

    Bloquea las filas con select_for_update: dos aprobaciones simultáneas no pueden
    reservar las mismas unidades. Lanza ValueError si ya no alcanza.
    """
    ids = [l.id for l in lotes_para(solicitud)]
    lotes = list(Donacion.objects.select_for_update().filter(id__in=ids))
    orden = {i: n for n, i in enumerate(ids)}
    lotes.sort(key=lambda l: orden[l.id])
    lotes = [l for l in lotes if l.stock > 0 and l.estado == 'aprobada' and razon_no_apto(l) is None]
    if sum(l.stock for l in lotes) < solicitud.cantidad:
        raise ValueError('El stock disponible ya no alcanza para esta solicitud.')
    restante, usados = solicitud.cantidad, []
    for lote in lotes:
        if restante <= 0:
            break
        tomar = min(lote.stock, restante)
        lote.stock -= tomar
        lote.save(update_fields=['stock'])
        AsignacionStock.objects.create(solicitud=solicitud, donacion=lote, cantidad=tomar)
        usados.append((lote, tomar))
        restante -= tomar
    return usados


@transaction.atomic
def liberar(solicitud):
    """Devuelve al stock las unidades reservadas (no las ya entregadas). Devuelve el total."""
    total = 0
    for a in AsignacionStock.objects.select_for_update().filter(solicitud=solicitud, estado='reservada') \
            .select_related('donacion'):
        lote = Donacion.objects.select_for_update().get(pk=a.donacion_id)
        lote.stock += a.cantidad
        lote.save(update_fields=['stock'])
        a.estado = 'liberada'
        a.save(update_fields=['estado'])
        total += a.cantidad
    return total


def entregar(solicitud, cantidad=None):
    """Marca como entregadas las unidades reservadas. Devuelve el total entregado.

    Si `cantidad` es menor que lo reservado (la persona se llevó solo una parte), las unidades que no
    se retiraron vuelven al stock y quedan anotadas como liberadas.
    """
    asignaciones = AsignacionStock.objects.filter(solicitud=solicitud, estado='reservada')
    total = asignaciones.aggregate(t=Sum('cantidad'))['t'] or 0
    if cantidad is None or cantidad >= total:
        asignaciones.update(estado='entregada')
        return total
    por_entregar = cantidad
    for a in asignaciones.select_for_update().order_by('id'):
        llevar = min(a.cantidad, por_entregar)
        por_entregar -= llevar
        sobrante = a.cantidad - llevar
        if sobrante:
            lote = Donacion.objects.select_for_update().get(pk=a.donacion_id)
            lote.stock += sobrante
            lote.save(update_fields=['stock'])
            AsignacionStock.objects.create(solicitud=solicitud, donacion=lote, cantidad=sobrante, estado='liberada')
        if llevar:
            a.cantidad, a.estado = llevar, 'entregada'
        else:
            a.estado = 'liberada'
        a.save(update_fields=['cantidad', 'estado'])
    return cantidad


def reservado(solicitud):
    return AsignacionStock.objects.filter(solicitud=solicitud, estado='reservada').aggregate(t=Sum('cantidad'))['t'] or 0


# ── Resúmenes y sincronización ───────────────────────────────────────────────

def inventario(busqueda='', categoria_id=None, orden=''):
    """Inventario APTO agrupado por artículo, con el mismo formato que usa el panel."""
    grupos = {}
    for l in lotes_aptos(categoria_id):
        if busqueda and normalizar(busqueda) not in normalizar(l.descripcion):
            continue
        g = grupos.setdefault((l.descripcion, l.categoria.nombre if l.categoria else None),
                              {'descripcion': l.descripcion, 'categoria__nombre': l.categoria.nombre if l.categoria else None,
                               'total_stock': 0, 'num_donaciones': 0})
        g['total_stock'] += l.stock
        g['num_donaciones'] += 1
    claves = {'az': lambda g: g['descripcion'].lower(), 'za': lambda g: g['descripcion'].lower()}
    datos = list(grupos.values())
    if orden in claves:
        datos.sort(key=claves[orden], reverse=(orden == 'za'))
    else:
        datos.sort(key=lambda g: (-g['total_stock'], g['descripcion'].lower()))
    return datos


@transaction.atomic
def sincronizar_aptitud():
    """Marca como no aptos los lotes vencidos o demasiado próximos a vencer.

    Devuelve la lista de lotes que cambiaron en esta pasada (para avisar al personal).
    """
    cambiados = []
    for lote in Donacion.objects.filter(estado='aprobada', apto=True, fecha_vencimiento__isnull=False,
                                        fecha_vencimiento__lt=limite_vigencia()):
        motivo = razon_no_apto(lote)
        if motivo:
            lote.apto, lote.motivo_no_apto = False, motivo
            lote.save(update_fields=['apto', 'motivo_no_apto'])
            cambiados.append(lote)
    return cambiados


def demanda_por_categoria():
    """{categoria_id: unidades pedidas por solicitudes pendientes}."""
    demanda = {}
    for s in Solicitud.objects.filter(estado='pendiente', categoria__isnull=False):
        demanda[s.categoria_id] = demanda.get(s.categoria_id, 0) + s.cantidad
    return demanda
