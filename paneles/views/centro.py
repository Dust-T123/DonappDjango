"""Centro Donapp: guía de decisiones, avisos, evaluaciones previas, gestión masiva, análisis y cargas.

Es la capa JSON que alimenta el panel flotante («Centro Donapp») de los tres roles. Las reglas
no viven aquí: están en decisiones.py, stock.py, prioridad.py, guia.py, carga.py y analisis.py.
"""

import json

from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.timesince import timesince
from django.views.decorators.http import require_GET, require_POST

from paneles.centro import trabajos
from paneles.centro import analisis, automatizacion, carga, decisiones, guia, prioridad, stock
from cuentas.decorators import rol_requerido
from categorias.models import Categoria
from cuentas.models import CorreccionDatos, Notificacion, Usuario
from donaciones.models import Donacion
from eventos.models import Evento
from solicitudes.models import Solicitud
from visitas.models import VisitaDomiciliaria

TODOS = rol_requerido('donante', 'asistente', 'administrador')
STAFF = rol_requerido('asistente', 'administrador')


def _notificacion(n):
    return {'id': n.id, 'nivel': n.nivel, 'titulo': n.titulo, 'mensaje': n.mensaje, 'enlace': n.enlace,
            'leida': n.leida, 'hace': timesince(n.creada).split(',')[0]}


# ── Todos los roles ──────────────────────────────────────────────────────────

@TODOS
@require_GET
def resumen(request):
    """Guía de decisiones + avisos. Para el personal, además corre las automatizaciones (con freno)."""
    informe = automatizacion.automatizar_si_toca() if request.user.rol in ('asistente', 'administrador') else None
    items = guia.guia(request.user)
    notas = Notificacion.objects.filter(usuario=request.user)
    return JsonResponse({
        'rol': request.user.rol, 'nombre': request.user.nombre,
        'guia': items, 'criticos': sum(1 for i in items if i['nivel'] == 'critico'),
        'avisos': {'no_leidas': notas.filter(leida=False).count(), 'items': [_notificacion(n) for n in notas[:30]]},
        'automatizacion': informe,
        'categorias': ([{'id': c.id, 'nombre': c.nombre} for c in Categoria.objects.order_by('nombre')]
                       if request.user.rol != 'donante' else []),
        'prioridad': prioridad.estado_prioridad(request.user)['texto'] if request.user.rol == 'donante' else None,
    })


@TODOS
@require_POST
def leer(request):
    notas = Notificacion.objects.filter(usuario=request.user, leida=False)
    ids = [int(i) for i in request.POST.getlist('ids') if i.isdigit()]
    if not request.POST.get('todas'):
        notas = notas.filter(id__in=ids)
    notas.update(leida=True)
    return JsonResponse({'ok': True, 'no_leidas': Notificacion.objects.filter(usuario=request.user, leida=False).count()})


@TODOS
@require_GET
def stock_disponible(request):
    """Lo que hay APTO en una categoría (para que el solicitante elija un ítem real) y si exige vencimiento."""
    cat = Categoria.objects.filter(pk=request.GET.get('categoria', 0) if str(request.GET.get('categoria', '')).isdigit() else 0).first()
    articulos = [{'articulo': a['articulo'], 'cantidad': a['cantidad'],
                  'vence': a['vence'].isoformat() if a['vence'] else None}
                 for a in stock.articulos_disponibles(cat.id if cat else None)] if cat else []
    return JsonResponse({'categoria': cat.nombre if cat else None,
                         'exige_vencimiento': bool(cat and cat.exige_vencimiento), 'margen_dias': stock.margen_dias(),
                         'articulos': articulos})


# ── Personal ─────────────────────────────────────────────────────────────────

@STAFF
@require_GET
def evaluar(request, tipo, pk):
    """Evalúa una acción ANTES de ejecutarla, para mostrar bloqueos, avisos y contexto en el modal."""
    g = request.GET
    estado = g.get('estado', '')
    if tipo == 'donacion':
        ev = decisiones.evaluar_donacion(get_object_or_404(Donacion.objects.select_related('categoria'), pk=pk),
                                         estado, request.user, _fecha(g.get('fecha_vencimiento')))
    elif tipo == 'solicitud':
        ev = decisiones.evaluar_solicitud(get_object_or_404(Solicitud.objects.select_related('solicitante', 'categoria'), pk=pk),
                                          estado, request.user)
    elif tipo == 'visita':
        ev = decisiones.evaluar_visita(get_object_or_404(VisitaDomiciliaria.objects.select_related('usuario'), pk=pk),
                                       estado, request.user, g.get('prioridad', ''), g.get('observacion', ''))
    elif tipo == 'correccion':
        ev = decisiones.evaluar_correccion(get_object_or_404(CorreccionDatos.objects.select_related('usuario'), pk=pk), request.user)
    elif tipo == 'evento':
        ev = decisiones.evaluar_evento(get_object_or_404(Evento, pk=pk), estado, request.user)
    elif tipo == 'usuario':
        ev = decisiones.evaluar_usuario(get_object_or_404(Usuario, pk=pk), request.user, g.get('estado') or None, g.get('rol') or None)
    else:
        return JsonResponse({'error': 'Tipo no válido.'}, status=400)
    datos = ev.to_dict()
    datos['es_admin'] = request.user.rol == 'administrador'
    return JsonResponse(datos)


def _fecha(valor):
    from datetime import datetime
    try:
        return datetime.strptime(valor, '%Y-%m-%d').date() if valor else None
    except ValueError:
        return None


@STAFF
@require_GET
def bitacora(request, pk):
    donante = get_object_or_404(Usuario, pk=pk, rol='donante')
    return JsonResponse({'donante': decisiones.resumen_donante(donante),
                         'linea_de_tiempo': decisiones.bitacora_donante(donante, 60)})


def _pendiente(tipo, obj, ev):
    base = {'tipo': tipo, 'id': obj.id, 'estado': 'lista'}
    if ev.bloqueos:
        base['estado'] = 'bloqueada'
    elif ev.excepciones:
        base['estado'] = 'excepcion'
    elif ev.avisos:
        base['estado'] = 'aviso'
    razones = ev.bloqueos + ev.excepciones + ev.avisos
    base['razones'] = [h['mensaje'] for h in razones[:3]]
    base['como'] = (razones[0]['como'] if razones else '')
    return base


@STAFF
@require_GET
def pendientes(request):
    """Todo lo pendiente, con su evaluación, ordenado por prioridad del beneficiario."""
    aptos = stock.lotes_aptos()
    sols = []
    for s in Solicitud.objects.filter(estado='pendiente').select_related('solicitante', 'categoria'):
        ev = decisiones.evaluar_solicitud(s, 'aprobada', request.user)
        d = _pendiente('solicitud', s, ev)
        d.update({'titulo': f'{s.cantidad}× {s.descripcion[:60]}', 'persona': s.solicitante.nombre if s.solicitante else '—',
                  'prioridad': prioridad.etiqueta(s.solicitante), 'rango': prioridad.rango(s.solicitante),
                  'stock': stock.disponible_para(s, aptos), 'fecha': s.fecha_creacion.isoformat()})
        sols.append(d)
    sols.sort(key=lambda d: (d['rango'], d['fecha']))
    dons = []
    for don in Donacion.objects.filter(estado='pendiente').select_related('categoria'):
        ev = decisiones.evaluar_donacion(don, 'aprobada', request.user)
        d = _pendiente('donacion', don, ev)
        donante = decisiones._donante_de(don)
        d.update({'titulo': f'{don.stock}× {don.descripcion[:60]}', 'persona': donante.nombre if donante else '—',
                  'prioridad': prioridad.etiqueta(donante) if donante else '—', 'rango': 0,
                  'vence': don.fecha_vencimiento.isoformat() if don.fecha_vencimiento else None})
        dons.append(d)
    vis = []
    for v in VisitaDomiciliaria.objects.filter(estado='pendiente').select_related('usuario'):
        ev = decisiones.evaluar_visita(v, 'aprobada', request.user)
        d = _pendiente('visita', v, ev)
        d.update({'titulo': v.motivo[:70], 'persona': v.usuario.nombre, 'prioridad': prioridad.etiqueta(v.usuario),
                  'rango': prioridad.rango(v.usuario), 'automatica': v.automatica})
        vis.append(d)
    vis.sort(key=lambda d: d['rango'])
    return JsonResponse({'solicitudes': sols, 'donaciones': dons, 'visitas': vis,
                         'seguras': sum(1 for d in sols + dons + vis if d['estado'] == 'lista')})


def _objeto(tipo, pk):
    modelo = {'solicitud': Solicitud, 'donacion': Donacion, 'visita': VisitaDomiciliaria}[tipo]
    return modelo.objects.filter(pk=pk).first()


class _Peticion:
    """Adaptador mínimo para reutilizar `decidir` fuera de una vista de formulario."""

    def __init__(self, request, confirmar):
        self.user, self.session = request.user, request.session
        self.POST = {'confirmar': '1' if confirmar else '', 'justificacion_excepcion': request.POST.get('justificacion_excepcion', '')}


@STAFF
@require_POST
def masivo(request):
    """Aplica una acción a varias solicitudes/donaciones/visitas, validando CADA una con las mismas reglas."""
    tipo, accion, modo = request.POST.get('tipo'), request.POST.get('accion', 'aprobada'), request.POST.get('modo', 'seleccion')
    if tipo not in ('solicitud', 'donacion', 'visita'):
        return JsonResponse({'error': 'Tipo no válido.'}, status=400)
    if accion not in ('aprobada', 'rechazada', 'cancelada'):
        return JsonResponse({'error': 'Acción no válida.'}, status=400)
    observacion = (request.POST.get('observacion') or '').strip()[:200]
    if accion == 'rechazada' and len(observacion) < 5:
        return JsonResponse({'error': 'Para rechazar en lote escribe el motivo (mínimo 5 caracteres).'}, status=400)
    confirmar = request.POST.get('confirmar') == '1'
    if modo == 'seguras':
        accion, confirmar = 'aprobada', False
        ids = [o.id for o in {'solicitud': Solicitud, 'donacion': Donacion, 'visita': VisitaDomiciliaria}[tipo]
               .objects.filter(estado='pendiente').order_by('id')]
        if tipo == 'solicitud':
            ids.sort(key=lambda i: (prioridad.rango(Solicitud.objects.get(pk=i).solicitante),
                                    Solicitud.objects.get(pk=i).fecha_creacion))
    else:
        ids = [int(i) for i in request.POST.getlist('ids') if i.isdigit()][:100]
    if not ids:
        return JsonResponse({'error': 'No hay elementos para procesar.'}, status=400)

    aplicadas, omitidas = [], []
    for pk in ids:
        obj = _objeto(tipo, pk)
        if obj is None:
            omitidas.append({'id': pk, 'motivo': 'Ya no existe.'})
            continue
        if tipo == 'solicitud':
            ev = decisiones.evaluar_solicitud(obj, accion, request.user)
        elif tipo == 'donacion':
            ev = decisiones.evaluar_donacion(obj, accion, request.user)
        else:
            if accion == 'aprobada':
                ev = decisiones.evaluar_visita(obj, accion, request.user)
            else:
                ev = decisiones.evaluar_visita(obj, accion, request.user, '', observacion)
        resultado = decisiones.decidir(_Peticion(request, confirmar), ev)
        if not resultado.ok:
            primero = (ev.bloqueos + ev.excepciones + ev.avisos or [{'mensaje': resultado.mensaje}])[0]
            omitidas.append({'id': pk, 'motivo': primero['mensaje'] + (f' → {primero["como"]}' if primero.get('como') else '')})
            continue
        try:
            with transaction.atomic():
                if tipo == 'solicitud':
                    decisiones.aplicar_solicitud(obj, accion, observacion or obj.observacion, request.user, resultado)
                elif tipo == 'donacion':
                    decisiones.aplicar_donacion(obj, accion, observacion or obj.observacion, request.user, resultado)
                else:
                    decisiones.aplicar_visita(obj, accion, observacion, request.user, '', resultado)
            aplicadas.append(pk)
        except decisiones.ErrorDeDecision as e:
            omitidas.append({'id': pk, 'motivo': str(e)})
    # Los avisos pendientes de confirmar en lote no deben quedar en sesión
    request.session.pop('donapp_confirmar', None)
    return JsonResponse({'aplicadas': aplicadas, 'omitidas': omitidas, 'accion': accion, 'tipo': tipo})


@STAFF
@require_POST
def automatizar_ahora(request):
    return JsonResponse({'informe': automatizacion.automatizar()})


@STAFF
@require_GET
def analizar(request):
    resultado = analisis.consultar(request.GET)
    if request.GET.get('formato') == 'csv':
        r = HttpResponse(analisis.a_csv(resultado), content_type='text/csv; charset=utf-8')
        r['Content-Disposition'] = f'attachment; filename="analisis_{resultado["tipo"]}.csv"'
        return r
    return JsonResponse(resultado)


@STAFF
@require_POST
def cargar(request):
    archivo = request.FILES.get('archivo')
    if not archivo:
        return JsonResponse({'error': 'Selecciona un archivo .xlsx, .csv o .pdf.'}, status=400)
    simular = request.POST.get('simular', '1') != '0'
    try:
        hojas = carga.leer_archivo(archivo, request.POST.get('tipo', ''))
    except carga.ErrorDeCarga as e:
        return JsonResponse({'error': str(e)}, status=400)
    return JsonResponse({'trabajo': trabajos.iniciar(hojas, request.user, simular)})


@STAFF
@require_GET
def carga_estado(request, trabajo):
    t = trabajos.estado(trabajo, request.user)
    if t is None:
        return JsonResponse({'error': 'La carga no existe o ya fue entregada.'}, status=404)
    return JsonResponse(t)


@STAFF
@require_GET
def plantilla(request):
    try:
        contenido = carga.plantilla_xlsx()
    except carga.ErrorDeCarga as e:
        return JsonResponse({'error': str(e)}, status=400)
    r = HttpResponse(contenido, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    r['Content-Disposition'] = 'attachment; filename="plantilla_carga_donapp.xlsx"'
    return r


@STAFF
@require_GET
def exportar(request, tipo):
    try:
        solo = request.user.rol != 'administrador'
        if request.GET.get('formato') == 'csv':
            r = HttpResponse(carga.exportar_csv(tipo, solo), content_type='text/csv; charset=utf-8')
            r['Content-Disposition'] = f'attachment; filename="donapp_{tipo}.csv"'
        else:
            r = HttpResponse(carga.exportar_xlsx(tipo, solo),
                             content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            r['Content-Disposition'] = f'attachment; filename="donapp_{tipo}.xlsx"'
    except carga.ErrorDeCarga as e:
        return JsonResponse({'error': str(e)}, status=400)
    return r
