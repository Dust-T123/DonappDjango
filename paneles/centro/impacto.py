"""«Mi granito de arena»: el aporte personal de cada persona en el mes, en primera persona."""

from django.db.models import Sum

from donaciones.models import AsignacionStock, Donacion
from paneles.centro.rendimiento import MESES, rango_mes


def _n(c, uno, varios):
    return f'{c:g} {uno if c == 1 else varios}'


def _lista(items):
    return ', '.join(f'{i["cantidad"]} {i["descripcion"]}' for i in items[:6]) + (' y más' if len(items) > 6 else '')


def impacto(usuario, anio, mes):
    inicio, fin = rango_mes(anio, mes)
    mias = Donacion.objects.filter(donantes__donante=usuario, estado__in=('aprobada', 'completada'),
                                   fecha_creacion__gte=inicio, fecha_creacion__lt=fin).distinct()
    entregas_mias = AsignacionStock.objects.filter(estado='entregada', donacion__in=mias)
    donadas = (mias.aggregate(t=Sum('stock'))['t'] or 0) + (
        AsignacionStock.objects.filter(donacion__in=mias).exclude(estado='liberada').aggregate(t=Sum('cantidad'))['t'] or 0)
    familias = set(entregas_mias.values_list('solicitud__solicitante_id', flat=True))
    familias.discard(None)
    recibidas = (AsignacionStock.objects.filter(estado='entregada', solicitud__solicitante=usuario,
                                                fecha__gte=inicio, fecha__lt=fin).aggregate(t=Sum('cantidad'))['t'] or 0)
    items_donados = [{'descripcion': x.descripcion, 'categoria': x.categoria.nombre if x.categoria else 'Sin categoría',
                      'cantidad': x.stock + sum(a.cantidad for a in x.asignaciones.all() if a.estado != 'liberada'),
                      'entregado': sum(a.cantidad for a in x.asignaciones.all() if a.estado == 'entregada')}
                     for x in mias.select_related('categoria').prefetch_related('asignaciones')]
    items_recibidos = [{'descripcion': a.donacion.descripcion, 'cantidad': a.cantidad,
                        'categoria': a.donacion.categoria.nombre if a.donacion.categoria else 'Sin categoría'}
                       for a in AsignacionStock.objects.filter(estado='entregada', solicitud__solicitante=usuario,
                                                               fecha__gte=inicio, fecha__lt=fin)
                       .select_related('donacion__categoria')]
    d = {'items_donados': items_donados, 'items_recibidos': items_recibidos, 'nombre_mes': f'{MESES[mes - 1]} de {anio}', 'donaciones': mias.count(), 'unidades_donadas': donadas,
         'familias': len(familias), 'unidades_recibidas': recibidas}
    d['frases'] = frases(d)
    return d


def frases(d):
    f = []
    if d['donaciones']:
        txt = (f'En {d["nombre_mes"]} doné {_n(d["unidades_donadas"], "unidad", "unidades")} en '
               f'{_n(d["donaciones"], "donación", "donaciones")} ({_lista(d["items_donados"])})')
        txt += (f' y ayudé a {_n(d["familias"], "familia", "familias")}.' if d['familias']
                else '; cuando se entreguen, sabré a cuántas familias ayudé.')
        f.append(txt)
    if d['unidades_recibidas']:
        f.append(f'Gracias a Donapp y CES Waldorf conseguí {_n(d["unidades_recibidas"], "unidad", "unidades")} que necesitaba mi hogar ({_lista(d["items_recibidos"])}).')
    if not f:
        f.append(f'Aún no hay aportes ni ayudas registradas en {d["nombre_mes"]}. Cada donación, por pequeña que sea, cuenta.')
    return f
