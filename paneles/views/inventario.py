"""Gestión manual del inventario por el personal, siempre con motivo y constancia."""

import json

from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from categorias import atributos
from categorias.models import Categoria
from cuentas.models import Usuario
from core.vistas import a_panel
from cuentas.decorators import rol_requerido
from donaciones.models import DonacionUsuario, Donacion, MovimientoStock
from paneles.centro import stock

STAFF = rol_requerido('asistente', 'administrador')
MOTIVO_MIN = 5
DIAS_PRONTO = 30
EN_BLOQUE = ('no_apto', 'reactivar', 'baja')


class Rechazo(Exception):
    """Regla de inventario incumplida: se muestra tal cual a la persona."""


def _texto(datos, campo, etiqueta, minimo, maximo=200):
    valor = ' '.join((datos.get(campo) or '').split())
    if not minimo <= len(valor) <= maximo:
        raise Rechazo(f'{etiqueta}: escribe entre {minimo} y {maximo} caracteres.')
    return valor


def _cantidad(datos, maximo=9999, minimo=1):
    valor = (datos.get('cantidad') or '').strip()
    if not valor.isdecimal() or not minimo <= int(valor) <= maximo:
        raise Rechazo(f'La cantidad debe ser un número entre {minimo} y {maximo}.')
    return int(valor)


def _vencimiento(datos, categoria):
    crudo = (datos.get('fecha_vencimiento') or '').strip()
    try:
        fecha = parse_date(crudo) if crudo else None
    except ValueError:
        fecha = None
    if crudo and fecha is None:
        raise Rechazo('La fecha de vencimiento no es válida.')
    if categoria is not None and categoria.exige_vencimiento and not fecha:
        raise Rechazo(f'La categoría «{categoria.nombre}» exige fecha de vencimiento.')
    return fecha


def _atributos(categoria, datos):
    valores, error = atributos.leer(categoria, datos, 'donacion')
    if error:
        raise Rechazo(error)
    return valores or None


def _anotar(lote, actor, accion, motivo, antes, detalle=''):
    MovimientoStock.objects.create(donacion=lote, articulo=lote.descripcion, autor=actor, accion=accion,
                                   motivo=motivo, detalle=detalle[:300], unidades_antes=antes,
                                   unidades_despues=lote.stock)


def _sin_reservas(lote):
    reservadas = stock.comprometido(lote)
    if reservadas:
        raise Rechazo(f'Hay {reservadas} unidad(es) de este lote reservadas para solicitudes aprobadas. '
                      'Completa o cancela esas solicitudes primero.')


def _agregar(datos, actor):
    pk = datos.get('categoria') or ''
    categoria = Categoria.objects.filter(pk=pk).first() if pk.isdecimal() else None
    if categoria is None:
        raise Rechazo('Selecciona una categoría.')
    descripcion = _texto(datos, 'descripcion', 'Artículo', 5)
    cantidad = _cantidad(datos)
    motivo = _texto(datos, 'motivo', 'Origen o motivo', MOTIVO_MIN)
    origen = datos.get('origen') or 'fundacion'
    if origen not in ('presencial', 'compra', 'fundacion'):
        raise Rechazo('Elige de dónde viene el artículo.')
    donante = None
    correo = (datos.get('donante_correo') or '').strip().lower()
    if correo:
        donante = Usuario.objects.filter(email__iexact=correo, rol='donante').first()
        if donante is None:
            raise Rechazo('No hay ninguna cuenta con ese correo. Regístrala primero o deja el campo vacío.')
    vence = _vencimiento(datos, categoria)
    error, apto, razon = stock.validar_lote(categoria, vence)
    if error:
        raise Rechazo(error)
    lote = Donacion.objects.create(
        descripcion=descripcion, categoria=categoria, stock=cantidad, estado='aprobada', observacion=motivo,
        fecha_vencimiento=vence, apto=apto, motivo_no_apto=razon, atributos=_atributos(categoria, datos),
        origen=origen, recibida_en=timezone.now())
    if donante:
        DonacionUsuario.objects.create(donante=donante, donacion=lote)    # la persona queda con su aporte registrado
    _anotar(lote, actor, 'ingreso', motivo, 0, '' if apto else f'Entró como no apto: {razon}')
    return f'«{descripcion}» ingresó al inventario.' if apto else f'Ingresó como NO APTO: {razon}'


def _editar(lote, datos, actor):
    motivo = _texto(datos, 'motivo', 'Motivo del cambio', MOTIVO_MIN)
    nuevo = {
        'descripcion': _texto(datos, 'descripcion', 'Artículo', 5),
        'stock': _cantidad(datos, minimo=0),
        'fecha_vencimiento': _vencimiento(datos, lote.categoria),
        'atributos': _atributos(lote.categoria, datos),
    }
    nombres = {'descripcion': 'artículo', 'stock': 'unidades', 'fecha_vencimiento': 'vencimiento', 'atributos': 'detalles'}
    cambios = [f'{nombres[c]}: {getattr(lote, c) or "—"} → {v or "—"}' for c, v in nuevo.items() if getattr(lote, c) != v]
    if not cambios:
        raise Rechazo('No cambiaste ningún dato.')
    antes = lote.stock
    # Si estaba retenido solo por la fecha y la fecha se corrigió, vuelve a evaluarse.
    if not lote.apto and (lote.motivo_no_apto or '').startswith(('Vence', 'Vencido')) \
            and nuevo['fecha_vencimiento'] != lote.fecha_vencimiento:
        lote.apto, lote.motivo_no_apto = True, None
    for campo, valor in nuevo.items():
        setattr(lote, campo, valor)
    lote.save()
    _anotar(lote, actor, 'edición', motivo, antes, '; '.join(cambios))
    return 'Lote actualizado.'


def _no_apto(lote, datos, actor):
    motivo = _texto(datos, 'motivo', 'Motivo', MOTIVO_MIN)
    if not lote.apto:
        raise Rechazo('Este lote ya está marcado como no apto.')
    antes = lote.stock
    cantidad = _cantidad(datos, maximo=antes)
    if cantidad == antes:
        _sin_reservas(lote)
        lote.apto, lote.motivo_no_apto = False, motivo
        lote.save(update_fields=['apto', 'motivo_no_apto'])
        _anotar(lote, actor, 'no apto', motivo, antes)
    else:
        # Solo una parte está dañada: se separa en un lote retenido.
        lote.stock -= cantidad
        lote.save(update_fields=['stock'])
        aparte = Donacion.objects.create(
            descripcion=lote.descripcion, categoria=lote.categoria, stock=cantidad, estado='aprobada',
            fecha_vencimiento=lote.fecha_vencimiento, atributos=lote.atributos, apto=False,
            motivo_no_apto=motivo, observacion=f'Separado del lote #{lote.pk}.')
        _anotar(lote, actor, 'separación', motivo, antes, f'{cantidad} unidad(es) pasaron al lote #{aparte.pk}.')
        _anotar(aparte, actor, 'no apto', motivo, 0, f'Separado del lote #{lote.pk}.')
    return f'{cantidad} unidad(es) marcadas como no aptas.'


def _reactivar(lote, datos, actor):
    motivo = _texto(datos, 'motivo', 'Motivo', MOTIVO_MIN)
    lote.apto, lote.motivo_no_apto = True, None
    razon = stock.razon_no_apto(lote)
    if razon:
        raise Rechazo(f'No se puede reactivar: {razon}')
    lote.save(update_fields=['apto', 'motivo_no_apto'])
    _anotar(lote, actor, 'reactivado', motivo, lote.stock)
    return 'El lote volvió a estar disponible.'


def _baja(lote, datos, actor):
    motivo = _texto(datos, 'motivo', 'Motivo de la baja', MOTIVO_MIN)
    _sin_reservas(lote)
    antes = lote.stock
    # No se borra: se cierra el lote y queda en el historial.
    lote.stock, lote.estado, lote.observacion = 0, 'completada', f'Baja de inventario: {motivo}'[:200]
    lote.save(update_fields=['stock', 'estado', 'observacion'])
    _anotar(lote, actor, 'baja', motivo, antes)
    return 'Lote dado de baja. Queda registrado en el historial.'


ACCIONES = {'editar': _editar, 'no_apto': _no_apto, 'reactivar': _reactivar, 'baja': _baja}


def datos_lotes():
    """Lotes, historial y campos por categoría para la pestaña Stock."""
    lotes = list(Donacion.objects.filter(estado='aprobada').select_related('categoria')
                 .order_by('categoria__nombre', 'descripcion', 'id'))
    for lote in lotes:
        lote.razon = stock.razon_no_apto(lote)
        lote.reservadas = stock.comprometido(lote)
        lote.pronto = bool(not lote.razon and lote.fecha_vencimiento
                           and (lote.fecha_vencimiento - stock.hoy()).days <= DIAS_PRONTO)
        lote.json = json.dumps({
            'id': lote.id, 'descripcion': lote.descripcion, 'stock': lote.stock, 'categoria': lote.categoria_id,
            'vence': lote.fecha_vencimiento.isoformat() if lote.fecha_vencimiento else '',
            'atributos': lote.atributos or {},
        }, ensure_ascii=False)
    return {
        'lotes': lotes,
        'movimientos': MovimientoStock.objects.select_related('autor')[:100],
        'campos_stock': {c.id: {'vence': c.exige_vencimiento, 'campos': atributos.esquema(c)}
                         for c in Categoria.objects.all()},
    }


def _volver(request):
    return a_panel(f'dashboard_{request.user.rol}', 'stock', vista='lotes')


@STAFF
@require_POST
def stock_agregar(request):
    try:
        with transaction.atomic():
            messages.success(request, _agregar(request.POST, request.user))
    except Rechazo as e:
        messages.error(request, str(e))
    return _volver(request)


@STAFF
@require_POST
def stock_accion(request, pk, accion):
    try:
        with transaction.atomic():
            lote = get_object_or_404(Donacion.objects.select_for_update(), pk=pk, estado='aprobada')
            if accion not in ACCIONES:
                raise Rechazo('Acción no reconocida.')
            messages.success(request, ACCIONES[accion](lote, request.POST, request.user))
    except Rechazo as e:
        messages.error(request, str(e))
    return _volver(request)


@STAFF
@require_POST
def stock_masivo(request, accion):
    """La misma acción y motivo para varios lotes; cada uno se valida por separado."""
    ids = [int(i) for i in request.POST.getlist('ids') if i.isdecimal()][:200]
    if accion not in EN_BLOQUE or not ids:
        messages.error(request, 'Selecciona al menos un lote y una acción válida.')
        return _volver(request)
    hechos, fallos = 0, []
    for pk in ids:
        try:
            with transaction.atomic():
                lote = Donacion.objects.select_for_update().filter(pk=pk, estado='aprobada').first()
                if lote is None:
                    raise Rechazo('ya no está en el inventario.')
                datos = {'motivo': request.POST.get('motivo'), 'cantidad': str(lote.stock)}
                ACCIONES[accion](lote, datos, request.user)
            hechos += 1
        except Rechazo as e:
            fallos.append(f'#{pk}: {e}')
    resumen = f'{hechos} lote(s) actualizados.'
    if fallos:
        resumen += f' Sin cambios en {len(fallos)}: ' + ' '.join(fallos[:5])
    (messages.success if hechos else messages.error)(request, resumen)
    return _volver(request)
