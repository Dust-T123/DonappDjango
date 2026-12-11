"""Motor de decisiones de Donapp.

Antes de aprobar, rechazar, completar o cancelar CUALQUIER cosa, el sistema evalúa el caso y
responde con hallazgos de cuatro niveles:

- ``bloqueo``   : no se puede hacer (no hay stock, estado final, dato obligatorio...). Siempre incluye
                  "qué hacer" para destrabarlo.
- ``excepcion`` : regla estricta que solo un administrador puede saltarse, dejando una justificación
                  escrita que queda en la bitácora del donante (p. ej. prioridad sin visita).
- ``aviso``     : se puede hacer, pero hay que confirmar que se leyó (prioridad baja, hay solicitantes
                  más prioritarios esperando, stock que queda muy bajo...).
- ``info``      : contexto útil para decidir.

Las vistas llaman a ``evaluar_*`` + ``decidir`` y luego a ``aplicar_*``, que cambian el estado y
sincronizan el stock, la bitácora y las notificaciones en una sola transacción.
"""

import time
from dataclasses import dataclass, field
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from paneles.centro import avisos, prioridad, riesgo, stock
from donaciones.models import AsignacionStock, DonacionUsuario, Donacion
from cuentas.models import Bitacora, CorreccionDatos, Usuario
from eventos.models import Evento
from visitas.models import VisitaObservacion
from solicitudes.models import Solicitud
from visitas.models import VisitaDomiciliaria

CONFIRMACION_VIGENCIA_SEG = 10 * 60
MIN_JUSTIFICACION = 20
MIN_OBS_VISITA = 20
MIN_OBS_VISITA_ALTA = 40
DIAS_RECIBIO_RECIENTE = 30
DIAS_ESPERA_LARGA = 30
CANTIDAD_INUSUAL = 500

TRANSICIONES = {
    'pendiente': {'aprobada', 'rechazada', 'cancelada'},
    'aprobada': {'completada', 'pendiente', 'rechazada', 'cancelada'},
    'rechazada': set(),
    'completada': set(),
    'cancelada': set(),
}


# ── Estructuras ──────────────────────────────────────────────────────────────

@dataclass
class Evaluacion:
    tipo: str
    objeto_id: int
    accion: str
    hallazgos: list = field(default_factory=list)
    datos: dict = field(default_factory=dict)
    campos: dict = field(default_factory=dict)
    sin_cambio: bool = False

    def _agregar(self, nivel, codigo, mensaje, como=''):
        self.hallazgos.append({'nivel': nivel, 'codigo': codigo, 'mensaje': mensaje, 'como': como})

    def bloqueo(self, codigo, mensaje, como=''):
        self._agregar('bloqueo', codigo, mensaje, como)

    def excepcion(self, codigo, mensaje, como=''):
        self._agregar('excepcion', codigo, mensaje, como)

    def aviso(self, codigo, mensaje, como=''):
        self._agregar('aviso', codigo, mensaje, como)

    def info(self, codigo, mensaje, como=''):
        self._agregar('info', codigo, mensaje, como)

    def _nivel(self, nivel):
        return [h for h in self.hallazgos if h['nivel'] == nivel]

    @property
    def bloqueos(self):
        return self._nivel('bloqueo')

    @property
    def excepciones(self):
        return self._nivel('excepcion')

    @property
    def avisos(self):
        return self._nivel('aviso')

    @property
    def infos(self):
        return self._nivel('info')

    @property
    def clave(self):
        return f'{self.tipo}:{self.objeto_id}:{self.accion}'

    def to_dict(self):
        return {'tipo': self.tipo, 'id': self.objeto_id, 'accion': self.accion, 'sin_cambio': self.sin_cambio,
                'puede': not self.bloqueos, 'requiere_confirmacion': bool(self.avisos),
                'requiere_excepcion': bool(self.excepciones),
                'bloqueos': self.bloqueos, 'excepciones': self.excepciones,
                'avisos': self.avisos, 'infos': self.infos, 'datos': self.datos, 'campos': self.campos}


@dataclass
class Resultado:
    ok: bool
    mensaje: str = ''
    nivel: str = 'error'           # error | warning
    excepcion: str = ''            # justificación escrita, si se usó una excepción
    avisos_confirmados: list = field(default_factory=list)


# ── Bitácora del donante ─────────────────────────────────────────────────────

def anotar(donante, autor, tipo, texto):
    """Deja constancia en la bitácora de un donante."""
    if donante is None or donante.rol != 'donante':
        return None
    return Bitacora.objects.create(donante=donante, autor=autor, tipo=tipo, texto=texto[:500])


def bitacora_donante(donante, limite=40):
    """Línea de tiempo del donante: donaciones, solicitudes, visitas, notas, correcciones y decisiones."""
    eventos = []

    def agregar(fecha, tipo, texto, autor=''):
        if fecha is None:
            return
        if not hasattr(fecha, 'hour'):
            fecha = timezone.make_aware(timezone.datetime.combine(fecha, timezone.datetime.min.time()))
        eventos.append((fecha, {'fecha': timezone.localtime(fecha).strftime('%d/%m/%Y %H:%M'), 'tipo': tipo,
                                'texto': texto, 'autor': autor}))

    for r in DonacionUsuario.objects.filter(donante=donante).select_related('donacion'):
        d = r.donacion
        if d:
            agregar(r.fecha_creacion, 'donacion', f'Donó {d.stock}× «{d.descripcion}» (#{d.id}) — {d.estado}'
                                                  + (f'. {d.observacion}' if d.observacion else ''))
    for s in Solicitud.objects.filter(solicitante=donante):
        agregar(s.fecha_creacion, 'solicitud', f'Solicitó {s.cantidad}× «{s.descripcion}» (#{s.id}) — {s.estado}'
                                               + (f'. {s.observacion}' if s.observacion else ''))
    for v in VisitaDomiciliaria.objects.filter(usuario=donante).select_related('gestor'):
        extra = f' → prioridad {v.prioridad_resultante}' if v.prioridad_resultante else ''
        agregar(v.fecha_solicitud, 'visita', f'Visita #{v.id} — {v.estado}{extra}'
                                             + (' (creada automáticamente)' if v.automatica else ''),
                v.gestor.nombre if v.gestor else '')
    for n in VisitaObservacion.objects.filter(visita__usuario=donante).select_related('usuario'):
        agregar(n.fecha, 'nota', n.texto, n.usuario.nombre if n.usuario else 'Sistema')
    for c in CorreccionDatos.objects.filter(usuario=donante):
        agregar(c.fecha_solicitud, 'correccion', f'Corrección de {c.campo}: {c.estado}')
    for b in Bitacora.objects.filter(donante=donante).select_related('autor'):
        agregar(b.fecha, b.tipo, b.texto, b.autor.nombre if b.autor else 'Sistema')
    eventos.sort(key=lambda e: e[0], reverse=True)
    return [e[1] for e in eventos[:limite]]


def resumen_donante(donante):
    """Cifras clave del historial de un donante, con banderas para decidir."""
    if donante is None:
        return {}
    sols = Solicitud.objects.filter(solicitante=donante)
    dons = Donacion.objects.filter(donantes__donante=donante).distinct()
    vis = VisitaDomiciliaria.objects.filter(usuario=donante)
    p = prioridad.estado_prioridad(donante)
    hace_30 = timezone.now() - timedelta(days=DIAS_RECIBIO_RECIENTE)
    return {
        'nombre': donante.nombre, 'documento': donante.num_documento, 'estado': donante.estado,
        'prioridad': p['declarada'], 'prioridad_texto': p['texto'], 'prioridad_verificada': p['verificada'],
        'prioridad_dias_restantes': p['dias_restantes'],
        'donaciones': dons.count(), 'donaciones_aprobadas': dons.filter(estado='aprobada').count(),
        'donaciones_rechazadas': dons.filter(estado='rechazada').count(),
        'solicitudes': sols.count(), 'solicitudes_pendientes': sols.filter(estado='pendiente').count(),
        'solicitudes_aprobadas': sols.filter(estado='aprobada').count(),
        'solicitudes_completadas': sols.filter(estado='completada').count(),
        'solicitudes_rechazadas': sols.filter(estado='rechazada').count(),
        'recibidas_recientes': sols.filter(estado='completada', fecha_creacion__gte=hace_30).count(),
        'visitas_realizadas': vis.filter(estado='realizada').count(),
        'visita_activa': vis.filter(estado__in=('pendiente', 'aprobada')).exists(),
        'excepciones': Bitacora.objects.filter(donante=donante, tipo='excepcion').count(),
    }


def _datos_donante(donante):
    if donante is None:
        return None
    r = resumen_donante(donante)
    r['bitacora'] = bitacora_donante(donante, 8)
    return r


def _donante_de(donacion):
    reg = DonacionUsuario.objects.filter(donacion=donacion, donante__isnull=False) \
        .select_related('donante').order_by('id').first()
    return reg.donante if reg else None


# ── Utilidades de evaluación ─────────────────────────────────────────────────

def _transicion(ev, actual, nuevo, objeto):
    """Aplica la tabla de transiciones. Devuelve True si hay que seguir evaluando."""
    if nuevo == actual:
        ev.sin_cambio = True
        ev.info('sin_cambio', f'El estado sigue siendo «{actual}»: solo se guardará la observación.')
        return False
    if nuevo not in TRANSICIONES.get(actual, set()):
        permitidos = ', '.join(sorted(TRANSICIONES.get(actual, set()))) or 'ninguno (estado final)'
        ev.bloqueo('transicion', f'No se puede pasar {objeto} de «{actual}» a «{nuevo}».',
                   f'Desde «{actual}» solo se permite: {permitidos}.')
        return False
    return True


def _competidoras(solicitud, aptos):
    """Solicitudes pendientes de otras personas que compiten por los mismos lotes."""
    ids = {l.id for l in stock.lotes_para(solicitud, aptos)}
    if not ids:
        return []
    salida = []
    for o in Solicitud.objects.filter(estado='pendiente', categoria_id=solicitud.categoria_id) \
            .exclude(pk=solicitud.pk).select_related('solicitante'):
        if o.solicitante and o.solicitante.estado == 'activo' and o.solicitante_id != solicitud.solicitante_id \
                and ids & {l.id for l in stock.lotes_para(o, aptos)}:
            salida.append(o)
    return salida


# ── Evaluación: SOLICITUDES ──────────────────────────────────────────────────

def evaluar_solicitud(sol, nuevo, actor=None):
    ev = Evaluacion('solicitud', sol.id, nuevo)
    donante = sol.solicitante
    ev.datos['donante'] = _datos_donante(donante)
    aptos = stock.lotes_aptos(sol.categoria_id) if sol.categoria_id else []
    disp = stock.disponible_para(sol, aptos)
    ev.datos['stock'] = {'disponible': disp, 'pedido': sol.cantidad, 'reservado': stock.reservado(sol),
                         'no_aptas': stock.no_aptos_para(sol), 'articulo': sol.articulo or sol.descripcion}
    if not _transicion(ev, sol.estado, nuevo, 'la solicitud'):
        return ev
    p = prioridad.estado_prioridad(donante)

    if nuevo == 'aprobada':
        if donante is None:
            ev.bloqueo('sin_solicitante', 'La solicitud no tiene solicitante (su cuenta fue eliminada).',
                       'Recházala con una observación.')
            return ev
        if donante.estado != 'activo':
            ev.bloqueo('solicitante_inactivo', f'La cuenta de {donante.nombre} está inactiva.',
                       'Actívala en la pestaña de usuarios o rechaza la solicitud.')
        if sol.categoria_id is None:
            ev.bloqueo('sin_categoria', 'La solicitud no tiene categoría, no se puede cruzar con el stock.',
                       'Recházala y pide que la registre de nuevo.')
            return ev
        # 1) STOCK: sin existencias del ítem no hay respuesta posible
        if disp <= 0:
            extra = f' Hay {ev.datos["stock"]["no_aptas"]} unidad(es) no aptas (vencidas/por vencer).' \
                if ev.datos['stock']['no_aptas'] else ''
            ev.bloqueo('sin_stock', f'No hay stock apto del ítem «{sol.articulo or sol.descripcion}» en la categoría '
                                    f'{sol.categoria.nombre}.{extra}',
                       'Déjala en «pendiente»: el sistema avisará cuando entre stock. También puedes crear un '
                       'evento de recolección o rechazarla explicando el motivo.')
        elif disp < sol.cantidad:
            ev.bloqueo('stock_insuficiente', f'Hay {disp} unidad(es) aptas y la solicitud pide {sol.cantidad}.',
                       'Espera más donaciones, o pide al solicitante que ajuste la cantidad.')
        # Talla/artículo: avisar si se cubre con algo parecido o si hay parecidos que no aceptó
        parecidos = stock.parecidos_para(sol, aptos)
        if parecidos:
            detalle = ', '.join(sorted({f'«{l.descripcion}»' + (f' ({l.ficha})' if l.ficha else '') for l in parecidos}))[:250]
            if not sol.acepta_similar:
                ev.info('hay_similar', f'Hay opciones parecidas que no coinciden del todo: {detalle}.',
                        'La persona no marcó que acepta similares: contáctala antes de ofrecérselas.')
            elif stock.exactas_para(sol, aptos) < sol.cantidad and disp >= sol.cantidad:
                ev.aviso('entrega_similar', f'No alcanza lo exacto; se completará con algo similar: {detalle}.',
                         'La persona aceptó recibir un bien similar. Confírmale la talla o el artículo.')
        # 2) PRIORIDAD: estricta, depende de la visita domiciliaria
        if not p['verificada']:
            motivo = ('su verificación venció' if p['verificada_en'] else
                      ('tiene una prioridad declarada pero ninguna visita la verificó' if p['declarada']
                       else 'no tiene prioridad asignada'))
            sin_visita, detalle_riesgo = riesgo.evaluar(sol, donante)
            if sin_visita:
                ev.aviso('aprobacion_sin_visita', detalle_riesgo,
                         'Caso de bajo riesgo: si estás de acuerdo, confirma. Quedará en la bitácora con esta justificación.')
            else:
                ev.excepcion('prioridad_sin_verificar',
                         f'{donante.nombre} {motivo}: la prioridad solo vale si una visita domiciliaria la confirma. '
                         f'No aplica la aprobación sin visita porque {"; ".join(detalle_riesgo)}.',
                         'Aprueba y realiza una visita domiciliaria (pestaña Visitas) y asigna la prioridad que observes. '
                         'Solo un administrador puede autorizar una excepción, con justificación escrita.')
        else:
            if p['declarada'] == 'baja':
                ev.aviso('prioridad_baja', f'{donante.nombre} tiene prioridad BAJA verificada.',
                         'Confirma que no hay solicitantes con mayor prioridad esperando este mismo ítem.')
            elif p['declarada'] == 'media':
                ev.info('prioridad_media', f'Prioridad media verificada ({p["dias_restantes"]} días de vigencia).')
            else:
                ev.info('prioridad_alta', f'Prioridad {p["declarada"].upper()} verificada por visita domiciliaria.')
            if p['por_vencer']:
                ev.aviso('verificacion_por_vencer',
                         f'La verificación de prioridad vence en {p["dias_restantes"]} día(s).',
                         'Programa una nueva visita para renovarla.')
        # 3) Competencia y reparto según cantidad de usuarios
        if disp >= sol.cantidad and disp > 0:
            comp = _competidoras(sol, aptos)
            mejores = [o for o in comp if prioridad.rango(o.solicitante) < p['rango']]
            necesarias = sum(o.cantidad for o in mejores)
            if mejores and disp - sol.cantidad < necesarias:
                nombres = ', '.join(f'{o.solicitante.nombre} ({prioridad.etiqueta(o.solicitante)})' for o in mejores[:4])
                ev.aviso('hay_mas_prioritarios',
                         f'Hay {len(mejores)} solicitante(s) con MAYOR prioridad esperando este ítem '
                         f'({necesarias} unidades en total): {nombres}. Si apruebas esta, quedarían {disp - sol.cantidad}.',
                         'Atiende primero a quien tiene mayor prioridad o confirma que esta entrega no los perjudica.')
            esperando = {o.solicitante_id for o in comp}
            equitativo = max(1, disp // (len(esperando) + 1))
            if esperando and sol.cantidad > equitativo and p['rango'] > 1:
                ev.aviso('reparto',
                         f'Hay {len(esperando)} persona(s) más esperando este ítem y quedan {disp} unidades: '
                         f'un reparto equitativo sería de {equitativo} por persona y esta pide {sol.cantidad}.',
                         'Confirma que la cantidad es justificada por la necesidad observada.')
            resto = disp - sol.cantidad
            if resto == 0:
                ev.aviso('agota_stock', 'Esta entrega agota por completo el stock de este ítem.',
                         'Considera crear un evento de recolección para reponerlo.')
            elif resto <= stock.STOCK_BAJO:
                ev.info('stock_bajo', f'Tras esta entrega quedarían solo {resto} unidad(es) de este ítem.',
                        'Programa una campaña de donación para reponerlo: el sistema avisará al personal.')
            else:
                ev.info('stock_ok', f'Stock suficiente: quedarían {resto} unidad(es) después de entregar.')
        # 4) Historial del solicitante
        resumen = ev.datos['donante'] or {}
        if resumen.get('solicitudes_aprobadas', 0) > 0:
            ev.aviso('aprobadas_sin_retirar',
                     f'{donante.nombre} ya tiene {resumen["solicitudes_aprobadas"]} solicitud(es) aprobada(s) sin '
                     'marcar como entregada(s).', 'Verifica si ya retiró antes de aprobar otra.')
        if resumen.get('recibidas_recientes', 0) > 0:
            ev.aviso('recibio_reciente',
                     f'{donante.nombre} recibió una entrega hace menos de {DIAS_RECIBIO_RECIENTE} días.',
                     'Revisa la bitácora para evitar entregas repetidas.')
        if resumen.get('solicitudes_rechazadas', 0) >= 2:
            ev.aviso('rechazos_previos', f'Acumula {resumen["solicitudes_rechazadas"]} solicitudes rechazadas.',
                     'Lee la bitácora para entender los motivos.')
        espera = (timezone.now() - sol.fecha_creacion).days
        if espera >= DIAS_ESPERA_LARGA:
            ev.info('espera_larga', f'Esta solicitud lleva {espera} días esperando.')
        ev.info('entrega', f'Al aprobar se reservan las unidades. Entrega: no especificado.')

    elif nuevo == 'rechazada':
        ev.campos['observacion_obligatoria'] = True
        if sol.estado == 'aprobada':
            ev.info('libera_stock', f'Se devolverán al stock {stock.reservado(sol)} unidad(es) reservadas.')
        if disp >= sol.cantidad and p['verificada'] and p['declarada'] in ('urgente', 'alta'):
            ev.aviso('rechazo_prioritario',
                     f'Hay stock suficiente y {donante.nombre if donante else "el solicitante"} tiene prioridad '
                     f'{p["declarada"].upper()} verificada.',
                     'Rechaza solo si hay una razón de peso y déjala escrita en la observación.')
    elif nuevo == 'completada':
        reservado = stock.reservado(sol)
        if sol.estado != 'aprobada':
            ev.bloqueo('sin_reserva', 'Solo se puede completar una solicitud que ya fue aprobada.',
                       'Apruébala primero para que el sistema reserve el stock.')
        elif reservado <= 0:      # aprobada antes de que el stock estuviera sincronizado (datos anteriores)
            ev.aviso('aprobada_sin_reserva', 'Esta solicitud se aprobó antes de sincronizar el stock: no tiene unidades '
                                             'reservadas y no descontará nada del inventario.',
                     'Confirma que la entrega se hizo y, si corresponde, ajusta el inventario manualmente.')
        else:
            ev.info('entrega', f'Se registrará la entrega de {reservado} unidad(es) a {donante.nombre if donante else "—"}.')
    elif nuevo in ('cancelada', 'pendiente'):
        if sol.estado == 'aprobada':
            ev.aviso('libera_stock', f'Se devolverán al stock {stock.reservado(sol)} unidad(es) reservadas.',
                     'La persona será notificada del cambio.')
        if nuevo == 'cancelada':
            ev.aviso('final', 'Una solicitud cancelada queda como constancia y no se puede reabrir.')
    return ev


# ── Evaluación: DONACIONES ───────────────────────────────────────────────────

def evaluar_donacion(don, nuevo, actor=None, fecha_vencimiento=None):
    ev = Evaluacion('donacion', don.id, nuevo)
    donante = _donante_de(don)
    ev.datos['donante'] = _datos_donante(donante)
    venc = fecha_vencimiento or don.fecha_vencimiento
    exige = bool(don.categoria and don.categoria.exige_vencimiento)
    ev.campos['pide_vencimiento'] = exige and not don.fecha_vencimiento and nuevo == 'aprobada'
    comprometido = stock.comprometido(don)
    ev.datos['stock'] = {'unidades': don.stock, 'comprometido': comprometido, 'vencimiento': venc.isoformat() if venc else None,
                         'apto': stock.razon_no_apto(don) is None}
    if not _transicion(ev, don.estado, nuevo, 'la donación'):
        return ev
    p = prioridad.estado_prioridad(donante)

    if nuevo == 'aprobada':
        if don.stock <= 0:
            ev.bloqueo('sin_unidades', 'La donación no tiene unidades para ingresar al stock.',
                       'Recházala o pídele al donante que la registre con una cantidad válida.')
        if don.categoria_id is None:
            ev.bloqueo('sin_categoria', 'La donación no tiene categoría: no se puede ubicar en el inventario.',
                       'Recházala y pide que la registre de nuevo.')
        if donante is not None and donante.estado != 'activo':
            ev.aviso('donante_inactivo', f'La cuenta de {donante.nombre} está inactiva.')
        error, apto, motivo = stock.validar_lote(don.categoria, venc)
        if error:
            ev.bloqueo('vencimiento', error,
                       'Escribe la fecha de vencimiento del empaque en el campo que aparece abajo, '
                       'o rechaza la donación si no se puede verificar.')
        elif not apto:
            ev.aviso('no_apto', f'{motivo} Entrará DIRECTO a la lista de productos no aptos y no se podrá entregar.',
                     'Si prefieres no recibirlo, rechaza la donación explicando el motivo.')
        elif venc:
            ev.info('vence', f'Vence el {venc:%d/%m/%Y} ({(venc - stock.hoy()).days} días de vigencia).')
        if donante is not None:
            if p['verificada'] and p['declarada'] == 'baja':
                ev.aviso('donante_prioridad_baja', f'{donante.nombre} tiene prioridad BAJA verificada.',
                         'Puedes aprobarla igual: la prioridad pesa en las entregas, no en las donaciones.')
            elif not p['verificada']:
                ev.info('donante_sin_verificar', f'{donante.nombre} no tiene prioridad verificada por visita '
                                                 '(no afecta esta donación, sí sus futuras solicitudes).')
        if don.stock >= CANTIDAD_INUSUAL:
            ev.aviso('cantidad_inusual', f'Cantidad muy alta ({don.stock} unidades).',
                     'Verifica el lote físicamente antes de aprobar.')
        repetida = Donacion.objects.filter(donantes__donante=donante, descripcion__iexact=don.descripcion,
                                           estado__in=('pendiente', 'aprobada')).exclude(pk=don.pk).count() if donante else 0
        if repetida:
            ev.aviso('repetida', f'{donante.nombre} ya registró «{don.descripcion}» {repetida} vez/veces.',
                     'Revisa que no sea un registro duplicado.')
        if not don.imagen and exige:
            ev.info('sin_foto', 'Es un producto perecedero y no tiene fotografía del empaque.',
                    'Verifica la fecha de vencimiento físicamente al recibirlo.')
        pendientes = [s for s in Solicitud.objects.filter(estado='pendiente', categoria_id=don.categoria_id)
                      if stock.coincide(don, s)]
        if pendientes:
            ev.info('desbloquea', f'Al aprobarla se desbloquean {len(pendientes)} solicitud(es) en espera '
                                  f'({sum(s.cantidad for s in pendientes)} unidades pedidas).')
        if don.origen == 'en_linea' and not don.recibida_en:
            ev.info('recepcion_fisica', 'Aprobar significa que el objeto YA está en la Fundación y fue revisado: desde ese momento se puede reservar para otras personas.',
                    'Si todavía no llegó, deja la donación pendiente; si llegó en mal estado, recházala con una observación.')
        ev.info('stock_resultante', f'El inventario recibirá {don.stock} unidad(es) de «{don.descripcion}».')
    elif nuevo == 'rechazada':
        ev.campos['observacion_obligatoria'] = True
        ev.info('final', 'Rechazada es un estado final: después no podrás modificarla.')
        if don.estado == 'aprobada':
            _bloquear_si_comprometido(ev, don, comprometido, 'rechazar')
    elif nuevo in ('completada', 'cancelada', 'pendiente'):
        if don.estado == 'aprobada':
            _bloquear_si_comprometido(ev, don, comprometido, {'completada': 'completar', 'cancelada': 'cancelar',
                                                              'pendiente': 'devolver a pendiente'}[nuevo])
            ev.aviso('sale_del_stock', f'Las {don.stock} unidad(es) restantes saldrán del inventario disponible.')
        if nuevo == 'cancelada':
            ev.aviso('final', 'Una donación cancelada queda como constancia y no se puede reabrir.')
        if nuevo == 'completada':
            ev.aviso('final', 'Una donación completada no se puede reabrir.')
    return ev


def _bloquear_si_comprometido(ev, don, comprometido, verbo):
    if comprometido > 0:
        ev.bloqueo('stock_comprometido',
                   f'No se puede {verbo} esta donación: {comprometido} unidad(es) ya están reservadas para solicitudes aprobadas.',
                   'Completa, rechaza o cancela primero esas solicitudes para liberar las unidades.')


# ── Evaluación: VISITAS ──────────────────────────────────────────────────────

def evaluar_visita(visita, nuevo, actor=None, prioridad_nueva='', observacion=''):
    ev = Evaluacion('visita', visita.id, nuevo)
    donante = visita.usuario
    ev.datos['donante'] = _datos_donante(donante)
    ev.campos['pide_prioridad'] = nuevo == 'realizada'
    if visita.estado in ('rechazada', 'realizada', 'cancelada'):
        ev.bloqueo('visita_final', f'La visita ya está «{visita.estado}» y queda como constancia.',
                   'Solo puedes agregar notas a la bitácora.')
        return ev
    if nuevo == visita.estado:
        ev.sin_cambio = True
        return ev
    pendientes = Solicitud.objects.filter(solicitante=donante, estado='pendiente').count()
    if nuevo == 'aprobada':
        if donante.estado != 'activo':
            ev.bloqueo('inactivo', f'La cuenta de {donante.nombre} está inactiva.', 'Actívala antes de programar la visita.')
        if visita.fecha_preferida and visita.fecha_preferida < stock.hoy():
            ev.aviso('fecha_pasada', f'La fecha preferida ({visita.fecha_preferida:%d/%m/%Y}) ya pasó.',
                     'Coordina otra fecha con la persona y déjala en una nota.')
        if pendientes:
            ev.info('desbloquea', f'Esta visita permitirá evaluar {pendientes} solicitud(es) pendiente(s) de {donante.nombre}.')
        ev.info('siguiente', 'Después de ir al domicilio ciérrala como «realizada» y asigna la prioridad observada.')
    elif nuevo == 'realizada':
        obs = (observacion or '').strip()
        if prioridad_nueva not in prioridad.RANGO:
            ev.bloqueo('prioridad_requerida', 'Para cerrar la visita debes asignar la prioridad que observaste.',
                       'Elige urgente, alta, media o baja según la situación real del hogar.')
        if len(obs) < MIN_OBS_VISITA:
            ev.bloqueo('observacion_visita', f'La observación de la visita es obligatoria (mínimo {MIN_OBS_VISITA} caracteres).',
                       'Describe lo que viste: condiciones de la vivienda, personas a cargo, ingresos, evidencias.')
        elif prioridad_nueva in ('urgente', 'alta') and len(obs) < MIN_OBS_VISITA_ALTA:
            ev.bloqueo('observacion_alta', f'Una prioridad {prioridad_nueva.upper()} exige una observación más completa '
                                           f'(mínimo {MIN_OBS_VISITA_ALTA} caracteres).',
                       'Justifica con hechos concretos por qué esta persona tiene prioridad alta.')
        if visita.estado == 'pendiente':
            ev.aviso('sin_programar', 'Esta visita nunca fue aprobada/programada.',
                     'Confirma que realmente fuiste al domicilio.')
        if prioridad_nueva in ('urgente', 'alta'):
            ev.aviso('prioridad_alta', f'Vas a asignar prioridad {prioridad_nueva.upper()}: pasará por delante de otros '
                                       'solicitantes cuando haya stock limitado.', 'Confirma que lo observado lo justifica.')
        ev.info('efecto', f'Quedará verificada por {prioridad.vigencia_dias()} días. '
                          f'Se habilitará la evaluación de {pendientes} solicitud(es) pendiente(s).')
    elif nuevo in ('rechazada', 'cancelada'):
        if nuevo == 'rechazada' and len((observacion or '').strip()) < 10:
            ev.bloqueo('motivo_rechazo', 'Explica el motivo del rechazo (mínimo 10 caracteres).')
        if pendientes:
            ev.aviso('solicitudes_bloqueadas', f'{donante.nombre} tiene {pendientes} solicitud(es) pendiente(s) que '
                                               'seguirán sin poder aprobarse sin una visita verificada.',
                     'Programa otra visita o avisa a la persona.')
    return ev


# ── Evaluación: CORRECCIONES, EVENTOS, USUARIOS ──────────────────────────────

def evaluar_correccion(corr, actor):
    ev = Evaluacion('correccion', corr.id, 'aprobar')
    ev.datos['donante'] = _datos_donante(corr.usuario) if corr.usuario.rol == 'donante' else None
    if corr.estado != 'pendiente':
        ev.bloqueo('resuelta', f'La corrección ya está «{corr.estado}».')
        return ev
    if actor is not None and corr.solicitante_id == actor.id:
        ev.bloqueo('doble_control', 'No puedes aprobar una corrección que tú mismo solicitaste.',
                   'Otro administrador debe revisarla (doble control).')
    if corr.campo == 'numDocumento' and Usuario.objects.filter(num_documento__iexact=corr.valor_nuevo) \
            .exclude(pk=corr.usuario_id).exists():
        ev.bloqueo('documento_duplicado', 'Ese número de documento ya pertenece a otra cuenta.',
                   'Rechaza la corrección y verifica la identidad de ambas personas.')
    if corr.usuario.rol == 'donante':
        activas = Solicitud.objects.filter(solicitante=corr.usuario, estado__in=('pendiente', 'aprobada')).count()
        if activas and corr.campo in ('numDocumento', 'tipoDocumento', 'nombre', 'apellido'):
            ev.aviso('solicitudes_activas', f'La persona tiene {activas} solicitud(es) activa(s): el cambio de identidad '
                                            'afecta las entregas.', 'Verifica el soporte contra el documento original.')
    ev.info('soporte', 'Revisa el soporte adjunto antes de aprobar: el archivo se elimina al resolver.')
    return ev


def evaluar_evento(evento, nuevo, actor=None):
    ev = Evaluacion('evento', evento.id if evento else 0, nuevo)
    if nuevo in ('publicado', 'en_curso'):
        if evento.fecha_fin and evento.fecha_fin < stock.hoy():
            ev.aviso('evento_pasado', 'La fecha de fin del evento ya pasó.',
                     'Publícalo solo como registro histórico; si es una nueva jornada, edita primero las fechas.')
        elif evento.fecha_inicio and evento.fecha_inicio < stock.hoy() and nuevo == 'publicado':
            ev.aviso('ya_inicio', 'El evento ya comenzó.', 'Considera marcarlo «en curso».')
        aprobadas = Solicitud.objects.filter(estado='aprobada').count()
        ev.info('entregas', f'Hay {aprobadas} solicitud(es) aprobada(s) esperando entrega: este evento puede usarse para entregarlas.')
        if stock.unidades_aptas() == 0:
            ev.aviso('sin_stock', 'No hay stock apto para entregar en este evento.',
                     'Úsalo como jornada de recolección y explícalo en el contenido.')
    elif nuevo == 'cancelado':
        ev.aviso('cancelar', 'Quienes lo vieron publicado dejarán de verlo.', 'Publica un aviso con la nueva fecha si aplica.')
    return ev


def evaluar_usuario(objetivo, actor, nuevo_estado=None, nuevo_rol=None):
    """Desactivar o cambiar de rol a una cuenta."""
    ev = Evaluacion('usuario', objetivo.id, nuevo_estado or nuevo_rol or 'editar')
    quita_admin = objetivo.rol == 'administrador' and (nuevo_estado == 'inactivo' or (nuevo_rol and nuevo_rol != 'administrador'))
    if quita_admin:
        activos = Usuario.objects.filter(rol='administrador', estado='activo').exclude(pk=objetivo.pk).count()
        if activos == 0:
            ev.bloqueo('ultimo_admin', 'Es el único administrador activo: el sistema quedaría sin quien lo gestione.',
                       'Crea o activa otro administrador antes de continuar.')
        else:
            ev.info('admins', f'Quedarían {activos} administrador(es) activo(s).')
    if objetivo.rol == 'donante' and (nuevo_estado == 'inactivo' or (nuevo_rol and nuevo_rol != 'donante')):
        aprobadas = Solicitud.objects.filter(solicitante=objetivo, estado='aprobada').count()
        pendientes = Solicitud.objects.filter(solicitante=objetivo, estado='pendiente').count()
        if aprobadas:
            ev.aviso('entregas_pendientes', f'Tiene {aprobadas} solicitud(es) aprobada(s) con stock reservado.',
                     'Complétalas o cancélalas para liberar las unidades.')
        if pendientes:
            ev.aviso('solicitudes_pendientes', f'Tiene {pendientes} solicitud(es) pendiente(s) que quedarán sin atender.')
        donaciones = Donacion.objects.filter(donantes__donante=objetivo, estado='pendiente').count()
        if donaciones:
            ev.aviso('donaciones_pendientes', f'Tiene {donaciones} donación(es) pendiente(s) de revisar.')
    return ev


# ── Decisión (qué pasa con los hallazgos) ────────────────────────────────────

def _texto_hallazgos(hallazgos):
    lineas = []
    for n, h in enumerate(hallazgos, 1):
        lineas.append(f'{n}) {h["mensaje"]}' + (f' → {h["como"]}' if h.get('como') else ''))
    return ' '.join(lineas)


def decidir(request, ev):
    """Traduce una evaluación en permiso. Exige confirmación para avisos y justificación para excepciones."""
    if ev.sin_cambio:
        return Resultado(True)
    if ev.bloqueos:
        return Resultado(False, 'No se puede continuar. ' + _texto_hallazgos(ev.bloqueos), 'error')
    actor = request.user
    justificacion = (request.POST.get('justificacion_excepcion') or '').strip()
    usada = ''
    if ev.excepciones:
        if actor.rol != 'administrador':
            return Resultado(False, 'Se necesita autorización de un administrador. ' + _texto_hallazgos(ev.excepciones), 'error')
        if len(justificacion) < MIN_JUSTIFICACION:
            return Resultado(False, f'Como administrador puedes autorizar una excepción, pero debes escribir una '
                                    f'justificación de al menos {MIN_JUSTIFICACION} caracteres. '
                                    + _texto_hallazgos(ev.excepciones), 'error')
        usada = justificacion[:300]
    if ev.avisos:
        pendientes = request.session.get('donapp_confirmar', {})
        ahora = time.time()
        pendientes = {k: t for k, t in pendientes.items() if ahora - t < CONFIRMACION_VIGENCIA_SEG}
        confirmado = request.POST.get('confirmar') in ('1', 'on', 'true') or ev.clave in pendientes
        if not confirmado:
            pendientes[ev.clave] = ahora
            request.session['donapp_confirmar'] = pendientes
            return Resultado(False, 'Antes de continuar, revisa: ' + _texto_hallazgos(ev.avisos)
                             + ' — Si estás de acuerdo, presiona Guardar otra vez para confirmar.', 'warning')
        pendientes.pop(ev.clave, None)
        request.session['donapp_confirmar'] = pendientes
    return Resultado(True, excepcion=usada, avisos_confirmados=[h['mensaje'] for h in ev.avisos])


def resumen_decision(ev, resultado, actor):
    partes = []
    if resultado.avisos_confirmados:
        partes.append('avisos confirmados: ' + ' | '.join(resultado.avisos_confirmados))
    if resultado.excepcion:
        partes.append(f'EXCEPCIÓN autorizada por {actor.nombre}: {resultado.excepcion}')
    return '; '.join(partes)


# ── Acciones que sincronizan estado, stock, bitácora y avisos ────────────────

def _correo(usuario, objeto, estado, observacion):
    from core.notificaciones import notificar_estado
    try:
        notificar_estado(usuario, objeto, estado, observacion or '')
    except Exception:       # el correo nunca debe impedir la decisión
        pass


@transaction.atomic
def aplicar_donacion(don, nuevo, observacion, actor, resultado=None, fecha_vencimiento=None):
    anterior = don.estado
    obs_anterior = don.observacion
    if fecha_vencimiento and not don.fecha_vencimiento:
        don.fecha_vencimiento = fecha_vencimiento
    if nuevo == 'aprobada' and anterior != 'aprobada':
        _, apto, motivo = stock.validar_lote(don.categoria, don.fecha_vencimiento)
        don.apto, don.motivo_no_apto = apto, motivo
    if nuevo == 'aprobada' and not don.recibida_en:
        don.recibida_en = timezone.now()
    don.estado = nuevo
    don.observacion = observacion or None
    don.save()
    donante = _donante_de(don)
    if nuevo == anterior and observacion and observacion != obs_anterior and donante:
        avisos.notificar(donante, 'Mensaje sobre tu donación', observacion, 'info', 'donaciones')
    if nuevo != anterior:
        nota = f'Donación #{don.id} «{don.descripcion}»: {anterior} → {nuevo} por {actor.nombre}.'
        if observacion:
            nota += f' Observación: {observacion}.'
        extra = resumen_decision(None, resultado, actor) if resultado else ''
        anotar(donante, actor, 'excepcion' if resultado and resultado.excepcion else 'decision',
               nota + (f' ({extra})' if extra else ''))
        if donante:
            sufijo = ''
            if nuevo == 'aprobada':
                sufijo = 'Ya forma parte del inventario.' if don.apto else f'Pero fue enviada a la lista de no aptos: {don.motivo_no_apto}'
            avisos.estado_cambiado(donante, 'donación', nuevo, observacion or '', 'donaciones', sufijo)
            _correo(donante, 'donación', nuevo, observacion)
        if nuevo == 'aprobada' and don.apto:
            avisos.stock_nuevo(don)
    return don


@transaction.atomic
def aplicar_solicitud(sol, nuevo, observacion, actor, resultado=None, entregadas=None):
    anterior = sol.estado
    detalle = ''
    obs_anterior = sol.observacion
    if nuevo != anterior:
        if nuevo == 'aprobada':
            try:
                usados = stock.reservar(sol)
            except ValueError as e:
                raise ErrorDeDecision(str(e))
            detalle = 'Reservadas ' + ', '.join(f'{c} de lote #{l.id}' for l, c in usados) + '.'
        elif anterior == 'aprobada' and nuevo in ('pendiente', 'rechazada', 'cancelada'):
            detalle = f'Devueltas al stock {stock.liberar(sol)} unidad(es).'
        elif nuevo == 'completada':
            reservadas = stock.reservado(sol)
            entregadas_n = stock.entregar(sol, entregadas)
            detalle = f'Entregadas {entregadas_n} unidad(es).'
            if entregadas_n < reservadas:
                detalle += f' Las {reservadas - entregadas_n} restantes no se retiraron y volvieron al stock.'
    sol.estado, sol.observacion, sol.gestor = nuevo, observacion or None, actor
    sol.save(update_fields=['estado', 'observacion', 'gestor'])
    if nuevo == anterior and observacion and observacion != obs_anterior and sol.solicitante:
        avisos.notificar(sol.solicitante, 'Mensaje sobre tu solicitud', observacion, 'info', 'solicitudes')
    if nuevo != anterior:
        nota = f'Solicitud #{sol.id} «{sol.descripcion}» ×{sol.cantidad}: {anterior} → {nuevo} por {actor.nombre}. {detalle}'
        if observacion:
            nota += f' Observación: {observacion}.'
        extra = resumen_decision(None, resultado, actor) if resultado else ''
        sin_visita = bool(resultado and any(m.startswith(riesgo.PREFIJO) for m in resultado.avisos_confirmados))
        anotar(sol.solicitante, actor,
               'excepcion' if resultado and resultado.excepcion else (riesgo.TIPO_BITACORA if sin_visita else 'decision'),
               nota + (f' ({extra})' if extra else ''))
        if sol.solicitante:
            texto = ''
            if nuevo == 'aprobada':
                texto = f'Se reservaron {sol.cantidad} unidad(es) para ti. Retira en el centro asignado.'
            avisos.estado_cambiado(sol.solicitante, 'solicitud', nuevo, observacion or '', 'solicitudes', texto)
            _correo(sol.solicitante, 'solicitud', nuevo, observacion)
        if nuevo in ('aprobada', 'rechazada', 'cancelada') or anterior == 'aprobada':
            _alertar_stock_bajo(sol.categoria_id)
    return sol


def _alertar_stock_bajo(categoria_id):
    if categoria_id is None:
        return
    total = sum(l.stock for l in stock.lotes_aptos(categoria_id))
    if total <= stock.STOCK_BAJO:
        from categorias.models import Categoria
        nombre = Categoria.objects.filter(pk=categoria_id).values_list('nombre', flat=True).first() or '—'
        avisos.notificar_staff('Stock bajo', f'Quedan {total} unidad(es) aptas en la categoría «{nombre}».',
                               'alerta' if total == 0 else 'aviso', 'stock', clave=f'stock-bajo-{categoria_id}')


@transaction.atomic
def aplicar_visita(visita, nuevo, observacion, actor, prioridad_nueva='', resultado=None):
    donante = visita.usuario
    visita.estado, visita.gestor, visita.fecha_resolucion = nuevo, actor, timezone.now()
    campos = ['estado', 'gestor', 'fecha_resolucion']
    if nuevo == 'realizada':
        visita.prioridad_resultante = prioridad_nueva
        campos.append('prioridad_resultante')
    visita.save(update_fields=campos)
    if observacion:
        VisitaObservacion.objects.create(visita=visita, usuario=actor, texto=observacion)
        if donante.rol == 'donante':
            donante.observacion_visita = observacion[:500]
            donante.save(update_fields=['observacion_visita'])
    desbloqueadas = 0
    if nuevo == 'realizada' and donante.rol == 'donante':
        donante.prioridad, donante.prioridad_verificada_en = prioridad_nueva, timezone.now()
        donante.save(update_fields=['prioridad', 'prioridad_verificada_en'])
        desbloqueadas = Solicitud.objects.filter(solicitante=donante, estado='pendiente').count()
        anotar(donante, actor, 'prioridad', f'Visita #{visita.id} realizada por {actor.nombre}: prioridad '
                                           f'{prioridad_nueva.upper()} verificada. {observacion or ""}')
        if desbloqueadas:
            avisos.notificar_staff('Prioridad verificada', f'{donante.nombre} ya tiene prioridad {prioridad_nueva.upper()} '
                                   f'verificada: se pueden evaluar sus {desbloqueadas} solicitud(es) pendiente(s).',
                                   'aviso', 'donapp', clave=f'prio-ok-{visita.id}')
    else:
        anotar(donante, actor, 'decision', f'Visita #{visita.id}: {nuevo} por {actor.nombre}. {observacion or ""}')
    extra = f'Tu prioridad quedó en {prioridad_nueva.upper()}.' if nuevo == 'realizada' else ''
    avisos.estado_cambiado(donante, 'visita domiciliaria', nuevo, observacion or '', 'visitas', extra)
    _correo(donante, 'visita domiciliaria', nuevo, observacion)
    return visita


class ErrorDeDecision(Exception):
    """Falló una regla al aplicar (p. ej. el stock cambió entre la evaluación y la aprobación)."""
