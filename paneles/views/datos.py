"""Datos que el asistente y el administrador comparten en sus paneles."""

import json

from paneles.centro import stock
from paneles.views.inventario import datos_lotes
from django.db.models import Case, Count, IntegerField, Prefetch, Q, Sum, Value, When
from django.utils import timezone

from core.vistas import url_imagen
from paneles.paginacion import paginar
from cuentas.models import Usuario
from donaciones.models import Donacion, DonacionUsuario, ESTADOS_DONACION, MovimientoStock
from eventos.models import ESTADOS_EVENTO, Evento
from solicitudes.models import Solicitud
from visitas.models import ESTADOS_VISITA, VisitaDomiciliaria, VisitaObservacion


LIMITE_REPORTE = 2000  # filas más recientes que viajan al navegador para los reportes PDF
ORDEN_PRIORIDAD = {'urgente': 0, 'alta': 1, 'media': 2, 'baja': 3}


def _rank_prioridad(campo):
    """Orden urgente -> baja, con los que no tienen prioridad al final (FIELD(...) de MySQL)."""
    return Case(*[When(**{campo: k}, then=Value(v)) for k, v in ORDEN_PRIORIDAD.items()],
                default=Value(99), output_field=IntegerField())


def _etiquetas(estados):
    """[('en_curso', 'en_curso')] -> [('en_curso', 'En curso')] para los selectores."""
    return [(v, v.replace('_', ' ').capitalize()) for v, _ in estados]


def _entero(valor):
    return int(valor) if valor and valor.isdigit() and int(valor) > 0 else None


def _iso(valor):
    return valor.isoformat() if valor else ''


def datos_gestion(request):
    """Datos de las pestañas que el asistente y el administrador comparten:
    donaciones, solicitudes, stock, eventos, visitas y reportes (con sus filtros)."""
    g = request.GET
    # Donaciones
    registros = Prefetch('donantes', queryset=DonacionUsuario.objects.select_related('donante').order_by('id'),
                         to_attr='registros')
    donaciones = Donacion.objects.select_related('categoria').prefetch_related(registros)
    if g.get('don_search'):
        s = g['don_search']
        donaciones = donaciones.filter(Q(descripcion__icontains=s) | Q(donantes__donante__nombre__icontains=s))
    if g.get('don_estado'):
        donaciones = donaciones.filter(estado=g['don_estado'])
    if _entero(g.get('don_cat')):
        donaciones = donaciones.filter(categoria_id=_entero(g['don_cat']))
    pagina_donaciones = paginar(request, donaciones.distinct().order_by(
        {'az': 'descripcion', 'za': '-descripcion'}.get(g.get('don_sort'), '-id')), 'pag_don')
    donaciones = list(pagina_donaciones)
    for d in donaciones:
        primero = d.registros[0] if d.registros else None
        d.donante_nombre = primero.donante.nombre if primero and primero.donante else None
        d.id_donante = primero.donante_id if primero else None
        d.fecha = primero.fecha_creacion if primero else None
        d.json = json.dumps({
            'idDonacion': d.id, 'descripcion': d.descripcion, 'estado': d.estado, 'idDonante': d.id_donante,
            'observacion': d.observacion or '', 'donante': d.donante_nombre,
            'categoria': d.categoria.nombre if d.categoria else None, 'stock': d.stock,
            'fechaCreacion': _iso(d.fecha), 'imagen': url_imagen(d.imagen),
        }, ensure_ascii=False)

    # Inventario: donaciones aprobadas agrupadas por artículo
    inventario = Donacion.objects.filter(estado='aprobada')
    if g.get('inv_search'):
        inventario = inventario.filter(descripcion__icontains=g['inv_search'])
    if _entero(g.get('inv_cat')):
        inventario = inventario.filter(categoria_id=_entero(g['inv_cat']))
    inventario = list(
        inventario.values('descripcion', 'categoria__nombre')
        .annotate(total_stock=Sum('stock'), num_donaciones=Count('id'))
        .order_by(*{'az': ('descripcion',), 'za': ('-descripcion',)}.get(g.get('inv_sort'), ('-total_stock', 'descripcion'))))
    if not g.get('inv_search') and not _entero(g.get('inv_cat')):
        total_unidades = stock.unidades_aptas()
    else:
        total_unidades = sum(i['total_stock'] or 0 for i in inventario)
    for i in inventario:
        i['json'] = json.dumps({'articulo': i['descripcion'], 'categoria': i['categoria__nombre'] or '—',
                                'cantidad': i['total_stock'] or 0, 'donaciones': i['num_donaciones']}, ensure_ascii=False)

    # Solicitudes
    solicitudes = Solicitud.objects.select_related('categoria', 'solicitante', 'gestor')
    if g.get('sol_search'):
        s = g['sol_search']
        solicitudes = solicitudes.filter(Q(descripcion__icontains=s) | Q(solicitante__nombre__icontains=s))
    if g.get('sol_estado'):
        solicitudes = solicitudes.filter(estado=g['sol_estado'])
    if _entero(g.get('sol_cat')):
        solicitudes = solicitudes.filter(categoria_id=_entero(g['sol_cat']))
    if g.get('sol_sort') == 'prioridad':
        solicitudes = solicitudes.annotate(_r=_rank_prioridad('solicitante__prioridad')).order_by('_r', '-id')
    else:
        solicitudes = solicitudes.order_by('descripcion' if g.get('sol_sort') == 'az' else '-id')
    pagina_solicitudes = paginar(request, solicitudes, 'pag_sol')
    solicitudes = list(pagina_solicitudes)
    for s in solicitudes:
        s.json = json.dumps({
            'idSolicitud': s.id, 'descripcion': s.descripcion, 'estado': s.estado, 'idSolicitante': s.solicitante_id,
            'observacion': s.observacion or '', 'solicitante': s.solicitante.nombre if s.solicitante else None,
            'prioridad': s.solicitante.prioridad if s.solicitante else None,
            # el JS del administrador usa estas dos claves
            'nombre_solicitante': s.solicitante.nombre if s.solicitante else None,
            'nombre_gestor': s.gestor.nombre if s.gestor else None,
            'categoria': s.categoria.nombre if s.categoria else None,
            'fechaCreacion': s.fecha_creacion.date().isoformat(),
        }, ensure_ascii=False)

    # Eventos
    eventos = Evento.objects.all()
    if g.get('ev_search'):
        eventos = eventos.filter(nombre__icontains=g['ev_search'])
    if g.get('ev_estado'):
        eventos = eventos.filter(estado=g['ev_estado'])
    pagina_eventos = paginar(request, eventos.order_by({'az': 'nombre', 'za': '-nombre'}.get(g.get('ev_sort'), '-id')), 'pag_ev')
    eventos = list(pagina_eventos)
    for ev in eventos:
        ev.multidia = bool(ev.fecha_inicio and ev.fecha_fin and ev.fecha_inicio != ev.fecha_fin)
        ev.json = json.dumps({
            'idEvento': ev.id, 'Nombre': ev.nombre, 'estado': ev.estado,
            'fecha_inicio': _iso(ev.fecha_inicio), 'fecha_fin': _iso(ev.fecha_fin),
            'lugar_entrega': ev.lugar or '', 'titulo_pub': ev.nombre, 'contenido_pub': ev.contenido or '',
            'imagen': url_imagen(ev.imagen) or None,
        }, ensure_ascii=False)

    # Visitas domiciliarias
    visitas = VisitaDomiciliaria.objects.select_related('usuario', 'gestor').prefetch_related(
        Prefetch('observaciones', queryset=VisitaObservacion.objects.select_related('usuario').order_by('fecha', 'id')))
    if g.get('vis_estado'):
        visitas = visitas.filter(estado=g['vis_estado'])
    if g.get('vis_sort') == 'az':
        visitas = visitas.order_by('usuario__nombre', '-id')
    else:
        visitas = visitas.annotate(_p=Case(When(estado='pendiente', then=Value(0)), default=Value(1),
                                           output_field=IntegerField())).order_by('_p', '-id')
    pagina_visitas = paginar(request, visitas, 'pag_vis')
    visitas = list(pagina_visitas)
    for v in visitas:
        notas = list(v.observaciones.all())
        v.ultima_nota = notas[-1].texto if notas else None
        v.editable = v.estado in ('pendiente', 'aprobada')
        v.json = json.dumps({
            'idVisita': v.id, 'estado': v.estado, 'usuario': v.usuario.nombre if v.usuario else None,
            'editable': v.editable,
            # información completa para el detalle (el texto largo se recorta en la tabla)
            'direccion': v.direccion, 'motivo': v.motivo, 'observacion': v.observacion or '',
            'fechaPreferida': v.fecha_preferida.strftime('%d/%m/%Y') if v.fecha_preferida else None,
            'fechaSolicitud': timezone.localtime(v.fecha_solicitud).strftime('%d/%m/%Y %H:%M'),
            'fechaResolucion': (timezone.localtime(v.fecha_resolucion).strftime('%d/%m/%Y %H:%M')
                                if v.fecha_resolucion else None),
            'gestor': v.gestor.nombre if v.gestor else None,
            'historial': [{'autor': h.usuario.nombre if h.usuario else 'Sistema', 'texto': h.texto,
                           'fecha': timezone.localtime(h.fecha).strftime('%d/%m/%Y %H:%M')} for h in notas],
        }, ensure_ascii=False)

    # Datos para los reportes PDF (los filtra el JS en el navegador)
    reporte_donaciones = [{
        'idDonacion': d.id, 'descripcion': ' — '.join(filter(None, [d.descripcion, d.ficha])),
        'categoria': d.categoria.nombre if d.categoria else '—',
        'stock': d.stock, 'estado': d.estado, 'donante': d.donante_nombre or '—',
        'fechaCreacion': _iso(d.fecha) or None, 'observacion': d.observacion or '',
    } for d in Donacion.objects.select_related('categoria').prefetch_related(registros).order_by('-id')[:LIMITE_REPORTE]
        for d in [_con_primer_donante(d)]]
    reporte_solicitudes = [{
        'idSolicitud': s.id, 'descripcion': ' — '.join(filter(None, [s.descripcion, s.ficha])),
        'categoria': s.categoria.nombre if s.categoria else '—',
        'estado': s.estado, 'solicitante': s.solicitante.nombre if s.solicitante else '—',
        'fechaCreacion': s.fecha_creacion.date().isoformat(), 'observacion': s.observacion or '',
    } for s in Solicitud.objects.select_related('categoria', 'solicitante').order_by('-id')[:LIMITE_REPORTE]]

    return {
        'donaciones': donaciones, 'solicitudes': solicitudes,
        'pagina_eventos': pagina_eventos, 'pagina_visitas': pagina_visitas,
        'pagina_donaciones': pagina_donaciones, 'pagina_solicitudes': pagina_solicitudes, 'eventos': eventos, 'visitas': visitas,
        'inventario': inventario, 'total_unidades_inventario': total_unidades, 'total_unidades_no_aptas': stock.unidades_no_aptas(),
        'reporte_donaciones': reporte_donaciones, 'reporte_solicitudes': reporte_solicitudes,
        **datos_lotes(),
        'reportes_extra': reportes_extra(request.user), 'lotes_no_aptos': stock.lotes_no_aptos(),
        'estados_gestion': _etiquetas(ESTADOS_DONACION), 'estados_evento': _etiquetas(ESTADOS_EVENTO),
        'estados_visita': _etiquetas(ESTADOS_VISITA),
        # La pestaña interna "Solicitudes" se abre sola cuando se está filtrando por solicitudes.
        'ver_sol': bool(g.get('sol_search') or g.get('sol_estado')),
        'total_pendientes': Donacion.objects.filter(estado='pendiente').count()
                            + Solicitud.objects.filter(estado='pendiente').count(),
        'total_donaciones': Donacion.objects.count(), 'total_solicitudes': Solicitud.objects.count(),
        'total_aprobadas': Donacion.objects.filter(estado='aprobada').count(),
        'total_eventos': Evento.objects.count(),
        'total_visitas_pendientes': VisitaDomiciliaria.objects.filter(estado='pendiente').count(),
        'hoy': timezone.localdate(),
    }


def _con_primer_donante(d):
    primero = d.registros[0] if d.registros else None
    d.donante_nombre = primero.donante.nombre if primero and primero.donante else None
    d.fecha = primero.fecha_creacion if primero else None
    return d


def reportes_extra(actor):
    """Reportes tabulares: {clave: {titulo, columnas, filtros (columnas filtrables), fecha (columna dd/mm/aaaa), filas}}."""
    usuarios = Usuario.objects.all() if actor.rol == 'administrador' else Usuario.objects.filter(rol='donante')

    def dia(f):
        return f.strftime('%d/%m/%Y') if f else '—'

    def reporte(titulo, columnas, filtros, filas, fecha=None):
        return {'titulo': titulo, 'columnas': columnas, 'filtros': filtros, 'fecha': fecha, 'filas': filas}

    return {
        'usuarios': reporte('Usuarios', ['Nombre', 'Documento', 'Correo', 'Teléfono', 'Rol', 'Prioridad', 'Estado'], [4, 5, 6], [
            [f'{u.nombre} {u.apellido}'.strip(), f'{u.tipo_documento} {u.num_documento}', u.email, u.telefono,
             u.rol, (u.prioridad or 'sin asignar') if u.rol == 'donante' else 'no aplica', u.estado]
            for u in usuarios.order_by('nombre', 'id')]),
        'inventario': reporte('Inventario', ['Artículo', 'Categoría', 'Detalle', 'Unidades', 'Vence', 'Condición'], [1, 5], [
            [l.descripcion, l.categoria.nombre if l.categoria else '—', l.ficha or '—', l.stock, dia(l.fecha_vencimiento),
             'No apto' if stock.razon_no_apto(l) else 'Apto']
            for l in stock.lotes_aprobados().order_by('categoria__nombre', 'descripcion')], fecha=4),
        'visitas': reporte('Visitas domiciliarias', ['Persona', 'Dirección', 'Motivo', 'Solicitada', 'Estado', 'Prioridad'], [4, 5], [
            [v.usuario.nombre, v.direccion, v.motivo, dia(timezone.localtime(v.fecha_solicitud)), v.estado,
             v.prioridad_resultante or '—']
            for v in VisitaDomiciliaria.objects.select_related('usuario').order_by('-id')], fecha=3),
        'eventos': reporte('Eventos', ['Evento', 'Inicio', 'Fin', 'Lugar', 'Estado'], [4], [
            [e.nombre, dia(e.fecha_inicio), dia(e.fecha_fin), e.lugar or '—', e.estado.replace('_', ' ')]
            for e in Evento.objects.order_by('-fecha_inicio', '-id')], fecha=1),
        'movimientos': reporte('Movimientos de stock', ['Fecha', 'Quién', 'Acción', 'Artículo', 'Unidades', 'Motivo'], [1, 2], [
            [dia(timezone.localtime(m.fecha)), m.autor.nombre if m.autor else '—', m.accion.capitalize(), m.articulo,
             f'{m.unidades_antes} → {m.unidades_despues}', m.motivo]
            for m in MovimientoStock.objects.select_related('autor')[:2000]], fecha=0),
        'demanda': reporte('Demanda sin cubrir', ['Solicitante', 'Categoría', 'Pedido', 'Detalle', 'Cantidad', 'Stock apto', 'Situación'], [1, 6], [
            [s.solicitante.nombre if s.solicitante else '—', s.categoria.nombre if s.categoria else '—',
             s.articulo or s.descripcion, s.ficha or '—', s.cantidad, disponible,
             'Lista para aprobar' if disponible >= s.cantidad else 'Falta stock']
            for s in Solicitud.objects.filter(estado='pendiente').select_related('solicitante', 'categoria')
            for disponible in [stock.disponible_para(s)]]),
    }
