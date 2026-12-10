"""Sitio público."""

from django.shortcuts import render

from cuentas.models import Usuario
from donaciones.models import Donacion
from eventos.models import ESTADOS_EVENTO_ACTIVO, Evento


def index(request):
    contexto = {
        'statsUsuarios': Usuario.objects.filter(rol='donante').count(),
        'statsDonaciones': Donacion.objects.count(),
        'statsEventos': Evento.objects.filter(estado__in=ESTADOS_EVENTO_ACTIVO).count(),
    }
    return render(request, 'publico/index.html', contexto)


def terminos(request):
    return render(request, 'publico/terminos.html')


def ayuda(request):
    """Centro de ayuda público. Quien ya inició sesión lo ve dentro de su panel, con el mismo estilo."""
    from cuentas.utils import PANEL_POR_ROL, volver_al_panel
    if request.user.is_authenticated and request.user.rol in PANEL_POR_ROL:
        return volver_al_panel(request, 'centro-ayuda')
    from .ayuda import SECCIONES
    return render(request, 'publico/ayuda.html', {'secciones': SECCIONES})
