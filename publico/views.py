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
