"""Aprobación sin visita domiciliaria para casos de BAJO riesgo.

La visita verifica la prioridad de quien pide ayuda. Cuando lo pedido es sencillo y sobra stock, exigirla
retrasa la ayuda sin proteger nada. Se puede aprobar sin visita si se cumplen TODAS estas condiciones
(los valores se ajustan en `APROBACION_SIN_VISITA`, config/settings.py):

- la persona no declara prioridad alta ni urgente;
- pide pocas unidades (`cantidad_max`);
- después de entregarle quedarían al menos `holgura_min` unidades y alcanza para todas las solicitudes en espera;
- nadie con mayor prioridad espera ese ítem;
- no recibió ese tipo de ítem en los últimos 30 días;
- no tuvo ya `tope` aprobaciones sin visita en los últimos `dias` días.

La aprobación queda en la bitácora con su justificación; la prioridad sigue «sin verificar», por lo que no da
turno en la cola de escasez.
"""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from cuentas.models import Bitacora
from donaciones.models import AsignacionStock
from paneles.centro import prioridad, stock

PREFIJO = 'Aprobación sin visita:'
TIPO_BITACORA = 'sin_visita'
DIAS_DESCANSO = 30


def reglas():
    base = {'cantidad_max': 3, 'holgura_min': 10, 'tope': 2, 'dias': 90}
    base.update(getattr(settings, 'APROBACION_SIN_VISITA', {}))
    return base


def evaluar(sol, donante=None):
    """Devuelve (True, justificación) si puede aprobarse sin visita, o (False, [motivos])."""
    from paneles.centro.decisiones import _competidoras      # import tardío: evita ciclos
    donante = donante or sol.solicitante
    r, motivos = reglas(), []
    if donante is None or donante.rol != 'donante' or sol.categoria_id is None:
        return False, ['la solicitud no tiene solicitante o categoría válidos']
    p = prioridad.estado_prioridad(donante)
    if p['declarada'] in ('urgente', 'alta'):
        motivos.append(f'declara prioridad {p["declarada"]}: esos casos se verifican con visita')
    if sol.cantidad > r['cantidad_max']:
        motivos.append(f'pide {sol.cantidad} unidades (el máximo sin visita es {r["cantidad_max"]})')
    aptos = stock.lotes_aptos(sol.categoria_id)
    disp = stock.disponible_para(sol, aptos)
    if disp - sol.cantidad < r['holgura_min']:
        motivos.append(f'no sobra suficiente stock (quedarían {max(disp - sol.cantidad, 0)}; se piden al menos {r["holgura_min"]})')
    comp = _competidoras(sol, aptos)
    if any(prioridad.rango(o.solicitante) < p['rango'] for o in comp):
        motivos.append('hay personas con mayor prioridad esperando este ítem')
    if sol.cantidad + sum(o.cantidad for o in comp) > disp:
        motivos.append('el stock no alcanza para todas las solicitudes en espera')
    ahora = timezone.now()
    if AsignacionStock.objects.filter(estado='entregada', solicitud__solicitante=donante,
                                      solicitud__categoria_id=sol.categoria_id,
                                      fecha__gte=ahora - timedelta(days=DIAS_DESCANSO)).exists():
        motivos.append(f'ya recibió este tipo de ítem en los últimos {DIAS_DESCANSO} días')
    previas = Bitacora.objects.filter(donante=donante, tipo=TIPO_BITACORA,
                                      fecha__gte=ahora - timedelta(days=r['dias'])).count()
    if previas >= r['tope']:
        motivos.append(f'ya tuvo {previas} aprobaciones sin visita en {r["dias"]} días')
    if motivos:
        return False, motivos
    necesidad = {'baja': 'baja', 'media': 'media'}.get(p['declarada'], 'sin prioridad asignada')
    return True, (f'{PREFIJO} necesidad {necesidad}, pide {sol.cantidad} unidad(es), hay {disp} en stock '
                  f'(quedarían {disp - sol.cantidad}) y nadie con mayor prioridad espera. Retira en la Fundación '
                  'desde hoy; su prioridad sigue sin verificar.')


def recientes(limite=20):
    """Últimas aprobaciones sin visita, para que el equipo las revise."""
    return list(Bitacora.objects.filter(tipo=TIPO_BITACORA).select_related('donante', 'autor').order_by('-fecha')[:limite])
