"""Panel del donante."""

import json

from django.db.models import Count, Prefetch, Q
from django.shortcuts import render
from django.utils import timezone

from categorias import atributos
from categorias.models import Categoria
from core.vistas import url_imagen
from cuentas.decorators import rol_requerido
from cuentas.models import CorreccionDatos
from donaciones.models import Donacion, DonacionUsuario
from eventos.models import Evento
from solicitudes.models import Solicitud
from visitas.models import ESTADOS_ACTIVOS_VISITA, VisitaDomiciliaria, VisitaObservacion


from paneles.centro import impacto

TABS = ('inicio', 'donaciones', 'solicitudes', 'visitas', 'eventos', 'perfil', 'centro-ayuda', 'ayuda-contacto', 'granito')

ESTADOS_FILTRO = [('pendiente', 'Pendiente'), ('aprobada', 'Aprobada'), ('rechazada', 'Rechazada'),
                  ('completada', 'Completada'), ('cancelada', 'Cancelada')]


def _filtrar(queryset, request, prefijo):
    """Filtros de búsqueda / estado / categoría / orden, idénticos a los del controlador original."""
    g = request.GET
    if g.get(f'{prefijo}_buscar'):
        queryset = queryset.filter(descripcion__icontains=g[f'{prefijo}_buscar'])
    if g.get(f'{prefijo}_estado'):
        queryset = queryset.filter(estado=g[f'{prefijo}_estado'])
    cat = g.get(f'{prefijo}_cat', '')
    if cat.isdigit() and int(cat) > 0:
        queryset = queryset.filter(categoria_id=int(cat))
    orden = {'az': 'descripcion', 'za': '-descripcion'}.get(g.get(f'{prefijo}_sort'), '-id')
    return queryset.order_by(orden)


@rol_requerido('donante')
def dashboard_usuario(request):
    usuario = request.user
    tab = request.GET.get('tab', 'inicio')
    if tab not in TABS:
        tab = 'inicio'

    registro_donante = Prefetch('donantes', queryset=DonacionUsuario.objects.filter(donante=usuario),
                                to_attr='mi_registro')
    mis_donaciones = list(
        _filtrar(Donacion.objects.filter(donantes__donante=usuario).select_related('categoria')
                 .prefetch_related(registro_donante).distinct(), request, 'don'))
    for d in mis_donaciones:
        d.fecha = d.mi_registro[0].fecha_creacion if d.mi_registro else None
        d.json = json.dumps({
            'idDonacion': d.id, 'descripcion': d.descripcion,
            'categoria': d.categoria.nombre if d.categoria else '—', 'stock': d.stock,
            'estado': d.estado, 'fechaCreacion': d.fecha.isoformat() if d.fecha else '',
            'observacion': d.observacion or '', 'imagen': url_imagen(d.imagen),
            'idCategoria': d.categoria_id, 'atributos': d.atributos or {},
            'fechaVencimiento': d.fecha_vencimiento.isoformat() if d.fecha_vencimiento else '', 'ficha': d.ficha,
        }, ensure_ascii=False)

    mis_solicitudes = list(_filtrar(
        Solicitud.objects.filter(solicitante=usuario).select_related('categoria'), request, 'sol'))
    for s in mis_solicitudes:
        s.json = json.dumps({
            'idSolicitud': s.id, 'descripcion': s.descripcion,
            'categoria': s.categoria.nombre if s.categoria else '—', 'estado': s.estado,
            'fechaCreacion': s.fecha_creacion.date().isoformat(), 'observacion': s.observacion or '',
            'idCategoria': s.categoria_id, 'atributos': s.atributos or {}, 'cantidad': s.cantidad,
            'articulo': s.articulo, 'aceptaSimilar': s.acepta_similar, 'ficha': s.ficha,
        }, ensure_ascii=False)

    eventos = list(Evento.objects.filter(estado__in=('publicado', 'en_curso')).order_by('-id'))
    for ev in eventos:
        ev.multidia = bool(ev.fecha_inicio and ev.fecha_fin and ev.fecha_inicio != ev.fecha_fin)
        ev.json = json.dumps({
            'nombre': ev.nombre, 'contenido': ev.contenido, 'imagen': url_imagen(ev.imagen),
            'fechaInicio': ev.fecha_inicio.isoformat() if ev.fecha_inicio else None,
            'fechaFin': ev.fecha_fin.isoformat() if ev.fecha_fin else None,
            'lugar': ev.lugar,
            'fechaPublicacion': ev.fecha_publicacion.isoformat() if ev.fecha_publicacion else None,
        }, ensure_ascii=False)

    mis_visitas = list(
        VisitaDomiciliaria.objects.filter(usuario=usuario).select_related('gestor')
        .prefetch_related(Prefetch('observaciones',
                                   queryset=VisitaObservacion.objects.select_related('usuario').order_by('fecha')))
        .order_by('-id'))
    for v in mis_visitas:
        v.json = json.dumps({
            'idVisita': v.id, 'direccion': v.direccion,
            'historial': [{
                'autor': h.usuario.nombre if h.usuario else 'Sistema', 'texto': h.texto,
                'fecha': timezone.localtime(h.fecha).strftime('%d/%m/%Y %H:%M'),
            } for h in v.observaciones.all()],
        }, ensure_ascii=False)
    visita_activa = next((v for v in mis_visitas if v.estado in ESTADOS_ACTIVOS_VISITA), None)

    # Estadísticas en 2 consultas (en Laravel eran 6 COUNT separados).
    d = Donacion.objects.filter(donantes__donante=usuario).aggregate(
        total=Count('id', distinct=True),
        pend=Count('id', filter=Q(estado='pendiente'), distinct=True),
        apro=Count('id', filter=Q(estado='aprobada'), distinct=True))
    s = Solicitud.objects.filter(solicitante=usuario).aggregate(
        total=Count('id'), pend=Count('id', filter=Q(estado='pendiente')),
        apro=Count('id', filter=Q(estado='aprobada')))
    stats = {'total_don': d['total'], 'don_pendientes': d['pend'], 'don_aprobadas': d['apro'],
             'total_sol': s['total'], 'sol_pendientes': s['pend'], 'sol_aprobadas': s['apro']}

    categorias = list(Categoria.objects.order_by('nombre'))
    campos_categoria = {c.id: {'donacion': atributos.esquema(c, 'donacion'),
                               'solicitud': atributos.esquema(c, 'solicitud')} for c in categorias}

    return render(request, 'paneles/dashboard_usuario.html', {
        'campos_categoria': campos_categoria,
        'usuario': usuario, 'primer_nombre': usuario.nombre.split(' ')[0], 'tab_activo': tab,
        'mis_donaciones': mis_donaciones, 'mis_solicitudes': mis_solicitudes,
        'categorias': categorias, 'eventos': eventos,
        'mis_visitas': mis_visitas, 'visita_activa': visita_activa, 'stats': stats,
        'mis_correcciones': CorreccionDatos.objects.filter(solicitante=usuario).order_by('-id'),
        'impacto': impacto.impacto(usuario, timezone.localdate().year, timezone.localdate().month),
        'estados_filtro': ESTADOS_FILTRO, 'hoy': timezone.localdate(),
    })
