"""Panel del administrador."""

import json

from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone

from categorias.models import Categoria
from core.utils import fecha_hace_anios
from cuentas.decorators import rol_requerido
from cuentas.models import CorreccionDatos, Usuario
from paneles.centro import respaldo_aviso
from paneles.paginacion import paginar
from paneles.views.rendimiento import contexto_rendimiento
from paneles.views.datos import _iso, _rank_prioridad, datos_gestion, ORDEN_PRIORIDAD


# Nombres de URL que usan las plantillas y el JS compartidos con el asistente.
RUTAS_ADMIN = {
    'panel': 'dashboard_administrador', 'categoria_crear': 'adm_categoria_crear',
    'evento_crear': 'adm_evento_crear', 'evento_estado': 'adm_evento_estado',
    'perfil': 'adm_perfil', 'password_enviar': 'adm_password_enviar',
    'password_confirmar': 'adm_password_confirmar', 'perfil_correccion': 'adm_perfil_correccion',
}


@rol_requerido('administrador')
def dashboard_administrador(request):
    g = request.GET
    yo = request.user

    usuarios = Usuario.objects.all()
    if g.get('search'):
        s = g['search']
        usuarios = usuarios.filter(Q(nombre__icontains=s) | Q(apellido__icontains=s) | Q(email__icontains=s))
    if g.get('rol') in ('administrador', 'asistente', 'donante'):
        usuarios = usuarios.filter(rol=g['rol'])
    if g.get('prioridad') in ORDEN_PRIORIDAD:
        usuarios = usuarios.filter(prioridad=g['prioridad'])
    elif g.get('prioridad') == 'sin':
        usuarios = usuarios.filter(rol='donante', prioridad__isnull=True)
    if g.get('sort') == 'prioridad':
        usuarios = usuarios.annotate(_r=_rank_prioridad('prioridad')).order_by('_r', '-id')
    else:
        usuarios = usuarios.order_by(*{'az': ('nombre', 'id'), 'za': ('-nombre', 'id')}.get(g.get('sort'), ('-id',)))
    pagina_usuarios = paginar(request, usuarios, 'pag_usr')
    usuarios = list(pagina_usuarios)
    for u in usuarios:
        u.json = json.dumps({
            'idUsuario': u.id, 'nombre': u.nombre, 'apellido': u.apellido, 'tipoDocumento': u.tipo_documento,
            'numDocumento': u.num_documento, 'fechaNacimiento': _iso(u.fecha_nacimiento),
            'direccion': u.direccion, 'email': u.email, 'telefono': u.telefono, 'necesidad': u.necesidad or '',
            'rol': u.rol, 'estado': u.estado, 'prioridad': u.prioridad or '',
            'observacion_visita': u.observacion_visita or '',
        }, ensure_ascii=False)

    categorias = Categoria.objects.select_related('creado_por').annotate(
        donaciones_count=Count('donaciones', distinct=True), solicitudes_count=Count('solicitudes', distinct=True))
    if g.get('cat_search'):
        categorias = categorias.filter(nombre__icontains=g['cat_search'])
    categorias = list(categorias.order_by('-nombre' if g.get('cat_sort') == 'za' else 'nombre'))
    for c in categorias:
        c.json = json.dumps({'idCategoria': c.id, 'nombre': c.nombre}, ensure_ascii=False)
        c.eliminable = c.donaciones_count == 0 and c.solicitudes_count == 0

    contexto = datos_gestion(request)
    contexto |= {
        'yo': yo, 'usuarios': usuarios, 'pagina_usuarios': pagina_usuarios, 'categorias': categorias,
        'todas_categorias': list(Categoria.objects.order_by('nombre')),
        'correcciones': CorreccionDatos.objects.filter(estado='pendiente')
                        .select_related('usuario', 'solicitante').order_by('-id'),
        'total_usuarios': Usuario.objects.count(), 'total_categorias': Categoria.objects.count(),
        'categorias_existentes': [{'id': c.id, 'nombre': c.nombre.strip().lower()} for c in categorias] if not
        g.get('cat_search') else [{'id': c.id, 'nombre': c.nombre.strip().lower()}
                                  for c in Categoria.objects.all()],
        'edad_minima_nacimiento': fecha_hace_anios(14, timezone.localdate()),
        'ruta': RUTAS_ADMIN,
    }
    contexto.update(contexto_rendimiento(request, True))
    contexto['aviso_respaldo'] = respaldo_aviso.avisar(request.user)
    return render(request, 'paneles/dashboard_administrador.html', contexto)
