"""Rendimiento mensual de Donapp: indicadores, metas y un resumen redactado para quien decide."""

from datetime import datetime

from django.conf import settings
from django.db.models import Count, Sum
from django.utils import timezone

from donaciones.models import AsignacionStock, Donacion
from solicitudes.models import Solicitud

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre']

# (clave, nombre, unidad, "mayor es mejor")
INDICADORES = [
    ('tasa_resolucion', 'Solicitudes resueltas', '%', True),
    ('hogares_ayudados', 'Hogares ayudados', 'hogares', True),
    ('unidades_entregadas', 'Unidades entregadas', 'unidades', True),
    ('unidades_recibidas', 'Unidades donadas recibidas', 'unidades', True),
    ('antiguedad_max', 'Espera máxima de una solicitud pendiente', 'días', False),
]


def metas():
    base = {'tasa_resolucion': 70, 'hogares_ayudados': 50, 'unidades_entregadas': 200,
            'unidades_recibidas': 300, 'antiguedad_max': 15}
    base.update(getattr(settings, 'METAS_RENDIMIENTO', {}))
    return base


def rango_mes(anio, mes):
    inicio = timezone.make_aware(datetime(anio, mes, 1))
    fin = timezone.make_aware(datetime(anio + (mes == 12), mes % 12 + 1, 1))
    return inicio, fin


def mes_anterior(anio, mes):
    return (anio - 1, 12) if mes == 1 else (anio, mes - 1)


def calcular(anio, mes):
    inicio, fin = rango_mes(anio, mes)
    sol = Solicitud.objects.filter(fecha_creacion__gte=inicio, fecha_creacion__lt=fin)
    por_estado = dict(sol.values_list('estado').annotate(n=Count('id')))
    recibidas = sum(por_estado.values())
    canceladas = por_estado.get('cancelada', 0)
    completadas = por_estado.get('completada', 0)
    gestionables = recibidas - canceladas
    tasa = round(100 * completadas / gestionables, 1) if gestionables else 0

    entregas = AsignacionStock.objects.filter(estado='entregada', fecha__gte=inicio, fecha__lt=fin)
    hogares = set(entregas.values_list('solicitud__solicitante_id', flat=True))
    hogares |= set(sol.filter(estado='completada', solicitante__isnull=False).values_list('solicitante_id', flat=True))
    hogares.discard(None)

    don = Donacion.objects.filter(fecha_creacion__gte=inicio, fecha_creacion__lt=fin,
                                  estado__in=('aprobada', 'completada'))
    unidades_don = (don.aggregate(t=Sum('stock'))['t'] or 0) + (
        AsignacionStock.objects.filter(donacion__in=don).exclude(estado='liberada')
        .aggregate(t=Sum('cantidad'))['t'] or 0)

    pendientes = Solicitud.objects.filter(estado='pendiente')
    ahora = timezone.now()
    antiguedades = [(ahora - f).days for f in pendientes.values_list('fecha_creacion', flat=True)]
    por_ayudar = set(Solicitud.objects.filter(estado__in=('pendiente', 'aprobada'), solicitante__isnull=False)
                     .values_list('solicitante_id', flat=True))

    return {
        'anio': anio, 'mes': mes, 'nombre_mes': f'{MESES[mes - 1]} de {anio}',
        'solicitudes_recibidas': recibidas, 'solicitudes_completadas': completadas,
        'solicitudes_rechazadas': por_estado.get('rechazada', 0), 'solicitudes_canceladas': canceladas,
        'solicitudes_en_curso': por_estado.get('pendiente', 0) + por_estado.get('aprobada', 0),
        'tasa_resolucion': tasa, 'hogares_ayudados': len(hogares),
        'unidades_entregadas': entregas.aggregate(t=Sum('cantidad'))['t'] or 0,
        'donaciones_recibidas': don.count(), 'unidades_recibidas': unidades_don,
        'donaciones_rechazadas': Donacion.objects.filter(
            fecha_creacion__gte=inicio, fecha_creacion__lt=fin, estado='rechazada').count(),
        'pendientes': pendientes.count(),
        'unidades_pedidas': pendientes.aggregate(t=Sum('cantidad'))['t'] or 0,
        'hogares_por_ayudar': len(por_ayudar),
        'antiguedad_max': max(antiguedades, default=0),
        'antiguedad_media': round(sum(antiguedades) / len(antiguedades)) if antiguedades else 0,
        'mas_pedidas': list(sol.exclude(categoria__isnull=True).values('categoria__nombre')
                            .annotate(n=Count('id')).order_by('-n')[:5]),
    }


def evaluar(m, previo=None):
    """Compara cada indicador con su meta y con el mes anterior."""
    objetivo = metas()
    filas, cumplidas = [], 0
    for clave, nombre, unidad, mayor in INDICADORES:
        valor, meta = m[clave], objetivo[clave]
        ok = valor >= meta if mayor else valor <= meta
        if mayor:
            avance = min(150, round(100 * valor / meta)) if meta else 100
        else:
            avance = 100 if ok else max(0, round(100 * meta / valor)) if valor else 100
        cumplidas += ok
        cambio = None
        # La espera máxima es una foto de hoy, no del mes: compararla daría siempre 0.
        if previo is not None and clave != 'antiguedad_max':
            cambio = round(valor - previo[clave], 1)
        filas.append({'clave': clave, 'nombre': nombre, 'unidad': unidad, 'valor': valor, 'meta': meta,
                      'cumplida': ok, 'avance': avance, 'cambio': cambio, 'mayor': mayor})
    return filas, cumplidas


def _n(cantidad, uno, varios):
    """«1 hogar» / «2 hogares»: el resumen se lee como lo escribiría una persona."""
    return f'{cantidad:g} {uno if cantidad == 1 else varios}'


def redactar(m, filas, cumplidas):
    """Resumen en lenguaje natural, listo para leer o pegar en un informe."""
    o = metas()
    p = []
    p.append(
        f'Rendimiento de Donapp en {m["nombre_mes"]}: el aplicativo recibió '
        f'{_n(m["solicitudes_recibidas"], "solicitud", "solicitudes")} '
        f'y resolvió el {m["tasa_resolucion"]:g} % de las gestionables '
        f'({_n(m["solicitudes_completadas"], "completada", "completadas")}). '
        f'Ayudó a {_n(m["hogares_ayudados"], "hogar", "hogares")} y entregó '
        f'{_n(m["unidades_entregadas"], "unidad", "unidades")}.')
    p.append(
        f'Se recibieron {_n(m["donaciones_recibidas"], "donación aprobada o completada", "donaciones aprobadas o completadas")}, '
        f'con {_n(m["unidades_recibidas"], "unidad", "unidades")}. '
        f'Se rechazaron {_n(m["solicitudes_rechazadas"], "solicitud", "solicitudes")} y '
        f'{_n(m["donaciones_rechazadas"], "donación", "donaciones")}, y '
        f'{_n(m["solicitudes_canceladas"], "solicitud fue cancelada", "solicitudes fueron canceladas")}.')
    p.append(
        f'Hoy quedan por ayudar {_n(m["hogares_por_ayudar"], "hogar", "hogares")}: '
        f'{_n(m["pendientes"], "solicitud pendiente", "solicitudes pendientes")} para un total de '
        f'{_n(m["unidades_pedidas"], "unidad", "unidades")}. '
        f'La espera media es de {_n(m["antiguedad_media"], "día", "días")} y la más larga de '
        f'{_n(m["antiguedad_max"], "día", "días")} (meta: no superar {o["antiguedad_max"]}).')
    falladas = [f['nombre'].lower() for f in filas if not f['cumplida']]
    if m['solicitudes_recibidas'] == 0 and not m['unidades_entregadas']:
        p.append('Este mes no hay actividad registrada, por lo que las metas no son evaluables.')
    else:
        txt = f'Cumplimos {cumplidas} de {len(filas)} metas del mes.'
        if falladas:
            txt += ' Por mejorar: ' + ', '.join(falladas) + '.'
        else:
            txt += ' ¡Todas las metas se cumplieron!'
        p.append(txt)
    if m['mas_pedidas']:
        p.append('Lo más pedido: ' + ', '.join(f'{c["categoria__nombre"]} ({c["n"]})' for c in m['mas_pedidas']) + '.')
    return p
