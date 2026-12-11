"""Rendimiento mensual de Donapp: indicadores, metas y un resumen redactado para quien decide."""

from datetime import datetime, timedelta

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
        'lotes_fundacion': Donacion.objects.filter(fecha_creacion__gte=inicio, fecha_creacion__lt=fin).exclude(origen='en_linea').count(),
        'pendientes': pendientes.count(),
        'unidades_pedidas': pendientes.aggregate(t=Sum('cantidad'))['t'] or 0,
        'hogares_por_ayudar': len(por_ayudar),
        'antiguedad_max': max(antiguedades, default=0),
        'antiguedad_media': round(sum(antiguedades) / len(antiguedades)) if antiguedades else 0,
        'items_entregados': list(entregas.values('donacion__categoria__nombre', 'donacion__descripcion')
                                 .annotate(n=Sum('cantidad')).order_by('-n')[:8]),
        'items_recibidos': list(don.values('categoria__nombre', 'descripcion').annotate(n=Sum('stock')).order_by('-n')[:8]),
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
                      'cumplida': ok, 'avance': avance, 'cambio': cambio, 'mayor': mayor,
                      'porque': _porque(clave, m, valor, meta, ok)})
    return filas, cumplidas


def _porque(clave, m, valor, meta, ok):
    """Explica la causa probable del resultado y qué hacer: todo número del informe lleva su «por qué»."""
    if m['solicitudes_recibidas'] == 0 and clave != 'antiguedad_max':
        return 'No hubo solicitudes este mes, así que no hay nada que medir todavía.'
    if clave == 'tasa_resolucion':
        if ok:
            return (f'Se completaron {m["solicitudes_completadas"]} de las solicitudes gestionables '
                    f'(las canceladas no cuentan): el equipo está respondiendo a tiempo.')
        pesa = 'rechazos' if m['solicitudes_rechazadas'] > m['solicitudes_en_curso'] else 'solicitudes aún en curso'
        return (f'Quedó por debajo de la meta ({valor:g} % frente a {meta:g} %). Lo que más pesa son los {pesa}: '
                f'{m["solicitudes_rechazadas"]} rechazadas y {m["solicitudes_en_curso"]} sin completar. '
                f'Conviene revisar pendientes y entregar las aprobadas.')
    if clave == 'hogares_ayudados':
        if ok:
            return 'Las entregas y solicitudes completadas llegaron a suficientes hogares distintos.'
        return (f'Solo {valor:g} hogares recibieron ayuda (meta {meta:g}). Causas típicas: poco stock aprobado '
                f'({m["unidades_recibidas"]} unidades recibidas) o aprobadas sin entregar ({m["solicitudes_en_curso"]} en curso).')
    if clave == 'unidades_entregadas':
        if ok:
            return 'Lo que llegó como donación se está entregando; el stock no se queda parado.'
        return (f'Se entregaron {valor:g} unidades (meta {meta:g}) y se recibieron {m["unidades_recibidas"]}. '
                f'Si hay stock disponible, el cuello de botella es la entrega; si no, faltan donaciones.')
    if clave == 'unidades_recibidas':
        if ok:
            return 'Las donaciones aprobadas del mes cubren la meta de abastecimiento.'
        return (f'Entraron {valor:g} unidades (meta {meta:g}); se rechazaron {m["donaciones_rechazadas"]} donaciones. '
                f'Falta campaña de donaciones o hay rechazos que se pueden evitar orientando a los donantes.')
    if clave == 'antiguedad_max':
        if ok:
            return 'Ninguna solicitud pendiente supera el tiempo máximo de espera acordado.'
        return (f'Hay una solicitud esperando {valor:g} días (la media es {m["antiguedad_media"]}). '
                f'Atiéndala primero: cada día extra de espera afecta a un hogar real.')
    return ''


def detalle(m):
    """Cifras de apoyo del informe, cada una con su explicación."""
    return [
        ('Solicitudes recibidas', m['solicitudes_recibidas'],
         'Es la demanda del mes: sirve para saber cuánta ayuda se pide frente a cuánta se puede dar.'),
        ('Solicitudes rechazadas', m['solicitudes_rechazadas'],
         'Se rechazan cuando no cumplen los requisitos o no hay stock apto. Muchas indican que hay que orientar mejor a quien pide.'),
        ('Solicitudes canceladas', m['solicitudes_canceladas'],
         'Las cancela la propia persona; no se cuentan contra la tasa de resolución porque no dependen del equipo.'),
        ('Donaciones recibidas', m['donaciones_recibidas'],
         'Solo cuentan las aprobadas o completadas: son las que realmente se convierten en ayuda.'),
        ('Donaciones rechazadas', m['donaciones_rechazadas'],
         'Se rechazan por estado, vencimiento o falta de datos. Si suben, hay que explicar mejor qué se puede donar.'),
        ('Lotes que ingresó la Fundación (compras y donaciones en la sede)', m['lotes_fundacion'],
         'Cuenta lo que entró al inventario sin pasar por la página; sirve para ver cuánto de la ayuda sale de compras o de personas que vienen a la sede.'),
        ('Solicitudes pendientes hoy', m['pendientes'],
         f'Son {m["unidades_pedidas"]} unidades por cubrir para {m["hogares_por_ayudar"]} hogares: el trabajo que queda por hacer.'),
        ('Espera media (días)', m['antiguedad_media'],
         'Promedio de días que llevan esperando las pendientes; si crece, la cola se está acumulando.'),
    ]


def operacion():
    """Vista operativa (equipo de apoyo): qué hay que hacer hoy y por qué importa."""
    ahora = timezone.now()
    pend = Solicitud.objects.filter(estado='pendiente')
    viejas = pend.filter(fecha_creacion__lt=ahora - timedelta(days=7)).count()
    aprobadas = Solicitud.objects.filter(estado='aprobada').count()
    por_aprobar = Donacion.objects.filter(estado='pendiente').count()
    fecha_vieja = pend.order_by('fecha_creacion').values_list('fecha_creacion', flat=True).first()
    dias = (ahora - fecha_vieja).days if fecha_vieja else 0
    sin_retirar = (AsignacionStock.objects.filter(estado='reservada', fecha__lt=ahora - timedelta(days=15))
                   .values('solicitud').distinct().count())
    return [
        ('Aprobadas hace más de 15 días sin retirar', sin_retirar,
         'Tienen unidades apartadas que nadie más puede usar. Contacta a la persona o cancela la solicitud para devolverlas al stock.' if sin_retirar else 'Nada apartado de más.'),
        ('Solicitudes por revisar', pend.count(),
         'Cada una es un hogar esperando respuesta. Revisarlas pronto evita que se acumulen.'),
        ('Pendientes hace más de 7 días', viejas,
         'Llevan una semana sin respuesta; son las primeras que conviene resolver.' if viejas else 'Nada se está quedando atrás.'),
        ('Espera de la más antigua (días)', dias,
         'Marca el peor caso de espera: si baja, la cola se está resolviendo bien.'),
        ('Aprobadas por entregar', aprobadas,
         'Ya tienen stock reservado: falta entregarlas para que la ayuda llegue y el stock se libere.' if aprobadas else 'No hay entregas atrasadas.'),
        ('Donaciones por revisar', por_aprobar,
         'Mientras no se aprueben no suman al stock, y las solicitudes no pueden cubrirse con ellas.'),
    ]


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
    if m['items_entregados']:
        p.append('Ítems entregados: ' + ', '.join(
            f'{i["n"]} {i["donacion__descripcion"]} ({i["donacion__categoria__nombre"] or "sin categoría"})'
            for i in m['items_entregados']) + '.')
    if m['items_recibidos']:
        p.append('Ítems recibidos en stock: ' + ', '.join(
            f'{i["n"]} {i["descripcion"]} ({i["categoria__nombre"] or "sin categoría"})' for i in m['items_recibidos']) + '.')
    if m['mas_pedidas']:
        p.append('Lo más pedido: ' + ', '.join(f'{c["categoria__nombre"]} ({c["n"]})' for c in m['mas_pedidas']) + '.')
    return p
