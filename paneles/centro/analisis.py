"""Consultas estadísticas con filtros multicriterio para apoyar la toma de decisiones."""

import csv
import io
from collections import Counter
from datetime import date, datetime

from django.utils import timezone

from paneles.centro import prioridad, stock
from categorias.models import Categoria
from donaciones.models import Donacion, DonacionUsuario
from solicitudes.models import Solicitud
from visitas.models import VisitaDomiciliaria

TIPOS = ('solicitudes', 'donaciones', 'visitas', 'stock')
LIMITE_FILAS = 300


def _fecha(valor):
    try:
        return datetime.strptime(valor, '%Y-%m-%d').date() if valor else None
    except ValueError:
        return None


def _entero(valor):
    return int(valor) if str(valor or '').isdigit() and int(valor) > 0 else None


def _en_rango(fecha, desde, hasta):
    if hasattr(fecha, 'date'):
        fecha = timezone.localtime(fecha).date()
    return (not desde or fecha >= desde) and (not hasta or fecha <= hasta)


def _pasa_prioridad(usuario, filtro):
    if not filtro:
        return True
    p = prioridad.estado_prioridad(usuario)
    if filtro == 'sin_verificar':
        return not p['verificada']
    return p['verificada'] and p['declarada'] == filtro


def consultar(g):
    """`g` es un dict de parámetros (request.GET). Devuelve filas, resumen y recomendaciones."""
    tipo = g.get('tipo') if g.get('tipo') in TIPOS else 'solicitudes'
    estado, cat = g.get('estado') or '', _entero(g.get('categoria'))
    desde, hasta = _fecha(g.get('desde')), _fecha(g.get('hasta'))
    prio, q = g.get('prioridad') or '', stock.normalizar(g.get('q'))
    filas = []

    if tipo == 'solicitudes':
        qs = Solicitud.objects.select_related('solicitante', 'categoria', 'gestor')
        if estado:
            qs = qs.filter(estado=estado)
        if cat:
            qs = qs.filter(categoria_id=cat)
        aptos = stock.lotes_aptos()
        for s in qs.order_by('-id'):
            if not _en_rango(s.fecha_creacion, desde, hasta) or not _pasa_prioridad(s.solicitante, prio):
                continue
            if q and q not in stock.normalizar(f'{s.descripcion} {s.solicitante.nombre if s.solicitante else ""}'):
                continue
            filas.append({'id': s.id, 'fecha': timezone.localtime(s.fecha_creacion).strftime('%Y-%m-%d'),
                          'descripcion': s.descripcion, 'categoria': s.categoria.nombre if s.categoria else '—',
                          'cantidad': s.cantidad, 'estado': s.estado,
                          'persona': s.solicitante.nombre if s.solicitante else '—',
                          'prioridad': prioridad.etiqueta(s.solicitante) if s.solicitante else '—',
                          'stock_disponible': stock.disponible_para(s, aptos) if s.estado == 'pendiente' else ''})
    elif tipo == 'donaciones':
        qs = Donacion.objects.select_related('categoria')
        if estado:
            qs = qs.filter(estado=estado)
        if cat:
            qs = qs.filter(categoria_id=cat)
        for d in qs.order_by('-id'):
            reg = DonacionUsuario.objects.filter(donacion=d, donante__isnull=False).select_related('donante').first()
            fecha = reg.fecha_creacion if reg else None
            if not (fecha is None and not (desde or hasta)) and fecha is not None and not _en_rango(fecha, desde, hasta):
                continue
            if fecha is None and (desde or hasta):
                continue
            if not _pasa_prioridad(reg.donante if reg else None, prio):
                continue
            if q and q not in stock.normalizar(f'{d.descripcion} {reg.donante.nombre if reg else ""}'):
                continue
            filas.append({'id': d.id, 'fecha': fecha.isoformat() if fecha else '', 'descripcion': d.descripcion,
                          'categoria': d.categoria.nombre if d.categoria else '—', 'cantidad': d.stock,
                          'estado': d.estado, 'persona': reg.donante.nombre if reg else 'Inventario inicial',
                          'prioridad': prioridad.etiqueta(reg.donante) if reg else '—',
                          'vencimiento': d.fecha_vencimiento.isoformat() if d.fecha_vencimiento else '',
                          'apto': 'sí' if stock.razon_no_apto(d) is None else 'NO'})
    elif tipo == 'visitas':
        qs = VisitaDomiciliaria.objects.select_related('usuario', 'gestor')
        if estado:
            qs = qs.filter(estado=estado)
        for v in qs.order_by('-id'):
            if not _en_rango(v.fecha_solicitud, desde, hasta) or not _pasa_prioridad(v.usuario, prio):
                continue
            if q and q not in stock.normalizar(f'{v.usuario.nombre} {v.motivo}'):
                continue
            filas.append({'id': v.id, 'fecha': timezone.localtime(v.fecha_solicitud).strftime('%Y-%m-%d'),
                          'descripcion': v.motivo, 'estado': v.estado, 'persona': v.usuario.nombre,
                          'prioridad': v.prioridad_resultante or prioridad.etiqueta(v.usuario),
                          'gestor': v.gestor.nombre if v.gestor else '—', 'automatica': 'sí' if v.automatica else ''})
    else:  # stock
        for l in stock.lotes_aprobados():
            if cat and l.categoria_id != cat:
                continue
            motivo = stock.razon_no_apto(l)
            if estado == 'apto' and motivo or estado == 'no_apto' and not motivo:
                continue
            if q and q not in stock.normalizar(l.descripcion):
                continue
            filas.append({'id': l.id, 'descripcion': l.descripcion, 'categoria': l.categoria.nombre if l.categoria else '—',
                          'cantidad': l.stock, 'vencimiento': l.fecha_vencimiento.isoformat() if l.fecha_vencimiento else '',
                          'estado': 'NO APTO' if motivo else 'apto', 'motivo': motivo or '',
                          'reservado': stock.comprometido(l)})

    resumen = {'total': len(filas), 'por_estado': dict(Counter(f['estado'] for f in filas)),
               'por_categoria': dict(Counter(f.get('categoria', '—') for f in filas)),
               'unidades': sum(int(f['cantidad']) for f in filas if str(f.get('cantidad', '')).isdigit())}
    if tipo in ('solicitudes', 'donaciones'):
        resueltas = [f for f in filas if f['estado'] in ('aprobada', 'completada', 'rechazada')]
        ok = [f for f in resueltas if f['estado'] in ('aprobada', 'completada')]
        resumen['tasa_aprobacion'] = round(100 * len(ok) / len(resueltas)) if resueltas else None
    if tipo in ('solicitudes', 'visitas'):
        resumen['por_prioridad'] = dict(Counter(f['prioridad'] for f in filas))
    return {'tipo': tipo, 'filas': filas[:LIMITE_FILAS], 'truncado': len(filas) > LIMITE_FILAS,
            'resumen': resumen, 'demanda_vs_stock': demanda_vs_stock(), 'recomendaciones': recomendaciones()}


def demanda_vs_stock():
    demanda = stock.demanda_por_categoria()
    aptos = stock.lotes_aptos()
    salida = []
    for c in Categoria.objects.order_by('nombre'):
        disp = sum(l.stock for l in aptos if l.categoria_id == c.id)
        pedido = demanda.get(c.id, 0)
        if disp or pedido:
            salida.append({'categoria': c.nombre, 'stock_apto': disp, 'demanda_pendiente': pedido,
                           'deficit': max(0, pedido - disp)})
    return sorted(salida, key=lambda x: -x['deficit'])


def recomendaciones():
    """Decisiones sugeridas a partir de los datos actuales."""
    r = []
    for d in demanda_vs_stock():
        if d['deficit']:
            r.append(f'Falta stock en «{d["categoria"]}»: se piden {d["demanda_pendiente"]} y hay {d["stock_apto"]}. '
                     'Organiza una campaña de recolección.')
    no_aptos = stock.unidades_no_aptas()
    if no_aptos:
        r.append(f'Hay {no_aptos} unidad(es) no aptas en el almacén: retíralas y revisa por qué se vencieron.')
    sin_verif = sum(1 for s in Solicitud.objects.filter(estado='pendiente').select_related('solicitante')
                    if not prioridad.estado_prioridad(s.solicitante)['verificada'])
    if sin_verif:
        r.append(f'{sin_verif} solicitud(es) pendientes no tienen prioridad verificada: agiliza las visitas domiciliarias.')
    if not r:
        r.append('Sin alertas: la demanda está cubierta y el stock es apto.')
    return r


def a_csv(resultado):
    filas = resultado['filas']
    salida = io.StringIO()
    if filas:
        columnas = list(filas[0].keys())
        w = csv.DictWriter(salida, fieldnames=columnas, extrasaction='ignore')
        w.writeheader()
        w.writerows(filas)
    return '\ufeff' + salida.getvalue()
