"""Panel del asistente."""

import json

from django.db.models import Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from categorias.models import Categoria
from core.utils import fecha_hace_anios
from cuentas.decorators import rol_requerido
from cuentas.models import CorreccionDatos, Usuario
from cuentas.views.usuarios import _donante_o_404
from donaciones.models import Donacion, DonacionUsuario
from paneles.centro import prioridad
from paneles.paginacion import paginar
from paneles.views.rendimiento import contexto_rendimiento
from paneles.views.datos import _iso, _rank_prioridad, datos_gestion, ORDEN_PRIORIDAD
from solicitudes.models import Solicitud


# Nombres de URL que usan las plantillas y el JS compartidos con el administrador.
RUTAS_ASISTENTE = {
    'panel': 'dashboard_asistente', 'categoria_crear': 'asis_categoria_crear',
    'evento_crear': 'asis_evento_crear', 'evento_estado': 'asis_evento_estado',
    'perfil': 'asis_perfil', 'password_enviar': 'asis_password_enviar',
    'password_confirmar': 'asis_password_confirmar', 'perfil_correccion': 'asis_perfil_correccion',
}


@rol_requerido('asistente')
def dashboard_asistente(request):
    g = request.GET
    yo = request.user

    # Donantes / solicitantes
    donantes = Usuario.objects.filter(rol='donante')
    if g.get('cli_search'):
        s = g['cli_search']
        donantes = donantes.filter(Q(nombre__icontains=s) | Q(apellido__icontains=s) | Q(email__icontains=s))
    if g.get('cli_prioridad') in ORDEN_PRIORIDAD:
        donantes = donantes.filter(prioridad=g['cli_prioridad'])
    elif g.get('cli_prioridad') == 'sin':
        donantes = donantes.filter(prioridad__isnull=True)
    donantes = donantes.order_by(
        {'az': 'nombre', 'za': '-nombre'}.get(g.get('cli_sort'), '-id')
    ) if g.get('cli_sort') != 'prioridad' else donantes.annotate(_r=_rank_prioridad('prioridad')).order_by('_r', '-id')
    pagina_donantes = paginar(request, donantes, 'pag_cli')
    donantes = list(pagina_donantes)
    for c in donantes:
        c.estado_prioridad = prioridad.estado_prioridad(c)['texto']
        c.json = json.dumps({
            'idUsuario': c.id, 'nombre': c.nombre, 'apellido': c.apellido, 'tipoDocumento': c.tipo_documento,
            'numDocumento': c.num_documento, 'fechaNacimiento': _iso(c.fecha_nacimiento), 'email': c.email,
            'telefono': c.telefono, 'direccion': c.direccion, 'necesidad': c.necesidad or '',
            'prioridad': c.prioridad or '', 'observacion_visita': c.observacion_visita or '', 'estado': c.estado,
        }, ensure_ascii=False)
        c.json_hist = json.dumps({'idUsuario': c.id, 'nombre': c.nombre}, ensure_ascii=False)

    # Categorías
    categorias_filtradas = Categoria.objects.all()
    if g.get('cat_search'):
        categorias_filtradas = categorias_filtradas.filter(nombre__icontains=g['cat_search'])
    categorias_filtradas = list(categorias_filtradas.order_by('-nombre' if g.get('cat_sort') == 'za' else 'nombre'))
    for c in categorias_filtradas:
        c.json = json.dumps({'idCategoria': c.id, 'nombre': c.nombre}, ensure_ascii=False)
    todas_categorias = list(Categoria.objects.order_by('nombre'))

    contexto = datos_gestion(request)
    contexto |= {
        'yo': yo, 'donantes': donantes, 'pagina_donantes': pagina_donantes, 'categorias': categorias_filtradas, 'todas_categorias': todas_categorias,
        'total_donantes': Usuario.objects.filter(rol='donante').count(),
        'mis_correcciones': CorreccionDatos.objects.filter(solicitante=yo).select_related('usuario').order_by('-id'),
        'categorias_existentes': [{'id': c.id, 'nombre': c.nombre.strip().lower()} for c in todas_categorias],
        'edad_minima_nacimiento': fecha_hace_anios(14, timezone.localdate()),
        'ruta': RUTAS_ASISTENTE,
    }
    contexto.update(contexto_rendimiento(request, False))
    return render(request, 'paneles/dashboard_asistente.html', contexto)


@rol_requerido('asistente')
@require_GET
def donante_historial(request, pk):
    """JSON con las donaciones y solicitudes de un donante/solicitante (lo consume el modal de historial)."""
    donante = _donante_o_404(pk)
    donaciones = []
    for d in Donacion.objects.filter(donantes__donante=donante).select_related('categoria') \
            .prefetch_related(Prefetch('donantes', queryset=DonacionUsuario.objects.filter(donante=donante),
                                       to_attr='mios')).distinct().order_by('-id'):
        donaciones.append({
            'idDonacion': d.id, 'descripcion': d.descripcion, 'categoria': d.categoria.nombre if d.categoria else '—',
            'estado': d.estado, 'fecha': d.mios[0].fecha_creacion.strftime('%d/%m/%Y') if d.mios else '—'})
    solicitudes = [{
        'idSolicitud': s.id, 'descripcion': s.descripcion, 'categoria': s.categoria.nombre if s.categoria else '—',
        'estado': s.estado, 'fecha': s.fecha_creacion.strftime('%d/%m/%Y')}
        for s in Solicitud.objects.filter(solicitante=donante).select_related('categoria').order_by('-id')]
    return JsonResponse({'donaciones': donaciones, 'solicitudes': solicitudes})
