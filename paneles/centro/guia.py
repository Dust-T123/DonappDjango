"""Guía contextual: le dice a cada usuario QUÉ debe hacer ahora y CÓMO hacerlo.

Cada sugerencia es un dict: ``nivel`` (critico | aviso | info | ok), ``titulo``, ``detalle``,
``como`` (pasos), ``tab`` (pestaña del panel donde se hace) y, opcionalmente, ``accion``.
Se calcula con los datos reales de la base, así que cambia sola a medida que cambia el sistema.
"""

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from paneles.centro import prioridad, stock
from cuentas.models import CorreccionDatos, Usuario
from donaciones.models import Donacion
from eventos.models import Evento
from solicitudes.models import Solicitud
from visitas.models import VisitaDomiciliaria

ORDEN_NIVEL = {'critico': 0, 'aviso': 1, 'info': 2, 'ok': 3}


def _item(nivel, titulo, detalle, como='', tab='', accion=''):
    return {'nivel': nivel, 'titulo': titulo, 'detalle': detalle, 'como': como, 'tab': tab, 'accion': accion}


def guia(usuario):
    items = _guia_donante(usuario) if usuario.rol == 'donante' else _guia_staff(usuario)
    items.sort(key=lambda i: ORDEN_NIVEL[i['nivel']])
    return items


# ── Donante ──────────────────────────────────────────────────────────────────

def _guia_donante(u):
    items = []
    p = prioridad.estado_prioridad(u)
    sols = list(Solicitud.objects.filter(solicitante=u).select_related('categoria'))
    pendientes = [s for s in sols if s.estado == 'pendiente']
    aprobadas = [s for s in sols if s.estado == 'aprobada']
    visita = VisitaDomiciliaria.objects.filter(usuario=u, estado__in=('pendiente', 'aprobada')).first()

    for s in aprobadas:
        items.append(_item('critico', f'Tienes una entrega lista: «{s.descripcion}»',
                           f'Se reservaron {s.cantidad} unidad(es) para ti.',
                           f'Retira en el centro asignado. Lleva tu documento de identidad.', 'solicitudes'))
    if not p['verificada']:
        if visita:
            items.append(_item('info', 'Tu visita domiciliaria está en trámite',
                               f'Estado: {visita.estado}. Con ella se verifica tu prioridad.',
                               'No tienes que hacer nada más: un asistente se comunicará contigo.', 'visitas'))
        else:
            items.append(_item('aviso' if not pendientes else 'critico', 'Verifica tu prioridad con una visita domiciliaria',
                               'Sin visita verificada tus solicitudes no pueden aprobarse.' if pendientes else
                               'Para recibir ayuda, un asistente debe confirmar tu situación en tu domicilio.',
                               'Ve a «Visitas» → «Solicitar visita», confirma tu dirección y cuéntanos tu situación.', 'visitas'))
    elif p['por_vencer']:
        items.append(_item('aviso', 'Tu verificación de prioridad vence pronto',
                           f'Quedan {p["dias_restantes"]} día(s).', 'Solicita una nueva visita para renovarla.', 'visitas'))
    aptos = stock.lotes_aptos()
    for s in pendientes:
        disp = stock.disponible_para(s, aptos)
        if disp < s.cantidad:
            items.append(_item('info', f'Tu solicitud «{s.descripcion[:40]}» espera stock',
                               'Todavía no hay unidades aptas de ese artículo.',
                               'Te avisaremos apenas entre stock. Mientras tanto puedes cancelarla o cambiarla por otro artículo.',
                               'solicitudes'))
    if not sols:
        items.append(_item('info', '¿Necesitas ayuda?', 'Aún no has hecho solicitudes.',
                           'En «Solicitudes» elige la categoría y el artículo: verás qué hay disponible en este momento.',
                           'solicitudes'))
    for d in Donacion.objects.filter(donantes__donante=u, estado='rechazada').order_by('-id')[:2]:
        items.append(_item('aviso', f'Tu donación «{d.descripcion[:40]}» fue rechazada',
                           d.observacion or 'Sin motivo registrado.',
                           'Corrige lo indicado y vuelve a registrarla desde «Donaciones».', 'donaciones'))
    for d in Donacion.objects.filter(donantes__donante=u, estado='pendiente'):
        if d.categoria and d.categoria.exige_vencimiento and not d.fecha_vencimiento:
            items.append(_item('aviso', f'A tu donación «{d.descripcion[:40]}» le falta la fecha de vencimiento',
                               'Es obligatoria para alimentos y medicinas.', 'Edítala y agrega la fecha del empaque.', 'donaciones'))
    proximos = Evento.objects.filter(estado__in=('publicado', 'en_curso'), fecha_fin__gte=stock.hoy()).order_by('fecha_inicio')[:1]
    for e in proximos:
        items.append(_item('info', f'Próximo evento: {e.nombre}', f'{e.fecha_inicio:%d/%m/%Y} · {e.lugar or 'por confirmar'}',
                           'Puedes llevar tus donaciones o retirar lo aprobado.', 'eventos'))
    if not items:
        items.append(_item('ok', 'Todo en orden', 'No tienes nada pendiente.', '', 'inicio'))
    return items


# ── Asistente / Administrador ────────────────────────────────────────────────

def _guia_staff(u):
    items = []
    aptos = stock.lotes_aptos()
    listas, sin_stock, sin_verif = [], [], []
    for s in Solicitud.objects.filter(estado='pendiente').select_related('solicitante', 'categoria'):
        if stock.disponible_para(s, aptos) < s.cantidad:
            sin_stock.append(s)
        elif not prioridad.estado_prioridad(s.solicitante)['verificada']:
            sin_verif.append(s)
        else:
            listas.append(s)
    listas.sort(key=lambda s: (prioridad.rango(s.solicitante), s.fecha_creacion))
    if listas:
        primera = listas[0]
        items.append(_item('critico', f'{len(listas)} solicitud(es) listas para decidir',
                           f'Tienen stock y prioridad verificada. La más prioritaria: #{primera.id} de '
                           f'{primera.solicitante.nombre} ({prioridad.etiqueta(primera.solicitante)}).',
                           'Ábrelas en «Donaciones y Solicitudes» (ordenadas por prioridad) o usa «Aprobar lo seguro» '
                           'en el Centro para procesarlas todas de una vez.', 'donapp', 'masivo'))
    if sin_verif:
        items.append(_item('aviso', f'{len(sin_verif)} solicitud(es) con stock pero sin prioridad verificada',
                           'No pueden aprobarse hasta que una visita domiciliaria confirme la situación.',
                           'Ve a «Visitas»: el sistema ya creó las visitas de verificación pendientes. Apruébalas, '
                           'realízalas y asigna la prioridad observada.', 'visitas'))
    if sin_stock:
        nombres = ', '.join(sorted({(s.articulo or s.descripcion)[:30] for s in sin_stock})[:4])
        items.append(_item('aviso', f'{len(sin_stock)} solicitud(es) sin stock del ítem',
                           f'Artículos: {nombres}. No se pueden aprobar sin existencias.',
                           'Crea un evento de recolección en «Eventos» o espera nuevas donaciones: el sistema avisará solo.',
                           'eventos'))
    don_pend = list(Donacion.objects.filter(estado='pendiente').select_related('categoria'))
    if don_pend:
        sin_fecha = [d for d in don_pend if d.categoria and d.categoria.exige_vencimiento and not d.fecha_vencimiento]
        items.append(_item('aviso' if sin_fecha else 'info', f'{len(don_pend)} donación(es) pendientes de revisar',
                           (f'{len(sin_fecha)} perecedera(s) sin fecha de vencimiento: no se pueden aprobar. ' if sin_fecha else '')
                           + 'Cada una aprobada suma stock y puede desbloquear solicitudes.',
                           'Revísalas en «Donaciones y Solicitudes». El sistema te mostrará vencimiento y prioridad del donante.',
                           'donapp'))
    no_aptos = stock.lotes_no_aptos()
    if no_aptos:
        items.append(_item('critico', f'{sum(l.stock for l in no_aptos)} unidad(es) no aptas en el almacén',
                           f'{len(no_aptos)} lote(s) vencidos o demasiado próximos a vencer.',
                           'Revísalos en «Stock» → «No aptos», retíralos físicamente y deja constancia.', 'stock'))
    pronto = [l for l in aptos if l.fecha_vencimiento and l.fecha_vencimiento <= stock.hoy() + timedelta(days=15)]
    if pronto:
        items.append(_item('aviso', f'{len(pronto)} lote(s) vencen en menos de 15 días',
                           ', '.join(f'«{l.descripcion[:25]}» ({l.fecha_vencimiento:%d/%m})' for l in pronto[:3]),
                           'Priorízalos al aprobar solicitudes: el sistema ya entrega primero lo que vence antes.', 'stock'))
    vis_pend = VisitaDomiciliaria.objects.filter(estado='pendiente').count()
    vis_aprob = VisitaDomiciliaria.objects.filter(estado='aprobada').count()
    if vis_pend:
        items.append(_item('aviso', f'{vis_pend} visita(s) por aprobar', 'Cada visita realizada verifica una prioridad.',
                           'Apruébalas y coordina la fecha con la persona.', 'visitas'))
    if vis_aprob:
        items.append(_item('info', f'{vis_aprob} visita(s) programadas sin realizar',
                           'Al realizarlas debes asignar la prioridad y describir lo observado.',
                           'Ciérralas como «realizada» con la prioridad y una observación detallada.', 'visitas'))
    entregas = Solicitud.objects.filter(estado='aprobada').count()
    if entregas:
        items.append(_item('info', f'{entregas} entrega(s) aprobadas esperando retiro',
                           'El stock ya está reservado para ellas.',
                           'Cuando la persona retire, marca la solicitud como «completada».', 'donapp'))
    bajos = []
    demanda = stock.demanda_por_categoria()
    from categorias.models import Categoria
    for c in Categoria.objects.all():
        total = sum(l.stock for l in aptos if l.categoria_id == c.id)
        if total <= stock.STOCK_BAJO and (demanda.get(c.id) or total == 0 and c.donaciones.exists()):
            bajos.append(f'{c.nombre} ({total})')
    if bajos:
        items.append(_item('aviso', 'Stock bajo en categorías con demanda', ', '.join(bajos[:5]),
                           'Planea una campaña o evento de recolección.', 'eventos'))
    if u.rol == 'administrador':
        corr = CorreccionDatos.objects.filter(estado='pendiente').exclude(solicitante=u).count()
        if corr:
            items.append(_item('aviso', f'{corr} corrección(es) de datos por aprobar',
                               'El doble control exige que las revise un administrador distinto a quien las pidió.',
                               'Revisa el soporte adjunto y aprueba o rechaza con un motivo.', 'usuarios'))
        if Usuario.objects.filter(rol='administrador', estado='activo').count() == 1:
            items.append(_item('aviso', 'Solo hay un administrador activo',
                               'Si esa cuenta falla, nadie podrá gestionar el sistema.',
                               'Crea un segundo administrador en «Usuarios».', 'usuarios'))
    if not Evento.objects.filter(estado__in=('publicado', 'en_curso'), fecha_fin__gte=stock.hoy()).exists():
        items.append(_item('info', 'No hay eventos publicados', 'Los donantes no ven ninguna jornada próxima.',
                           'Publica un evento en «Eventos» para recibir donaciones y hacer entregas.', 'eventos'))
    if not items:
        items.append(_item('ok', 'Todo al día', 'No hay pendientes ni alertas.', '', 'inicio'))
    return items
