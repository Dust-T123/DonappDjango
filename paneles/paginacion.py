"""Paginación en el servidor: cada tabla trae solo su página (25 filas) y no todo el historial."""

from django.core.paginator import Paginator

POR_PAGINA = 25


def paginar(request, consulta, clave, por=POR_PAGINA):
    """Devuelve la página pedida en ?<clave>=N (tolera valores inválidos o fuera de rango)."""
    return Paginator(consulta, por).get_page(request.GET.get(clave))
