"""Ayudantes para vistas, compartidos por todas las apps."""

from urllib.parse import urlencode

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.shortcuts import redirect
from django.urls import reverse


def almacen_privado():
    """Disco privado: los documentos de identidad NO deben quedar en MEDIA_ROOT (público)."""
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT)


def primer_error(form):
    """Igual que en Laravel: se muestra solo el primer error de validación."""
    return next(iter(form.errors.values()))[0]


def a_panel(nombre_url, tab, **extra):
    """Redirige al panel conservando la pestaña activa (?tab=...)."""
    return redirect(f"{reverse(nombre_url)}?{urlencode({'tab': tab, **extra})}")


def url_imagen(campo):
    return campo.url if campo else ''
