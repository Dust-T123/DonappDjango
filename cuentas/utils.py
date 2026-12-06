"""Roles: qué panel le corresponde a cada uno y cómo volver a él."""

from django.urls import reverse

from core.vistas import a_panel


# Nombre de la ruta del panel de cada rol.
PANEL_POR_ROL = {
    'administrador': 'dashboard_administrador',
    'asistente': 'dashboard_asistente',
    'donante': 'dashboard_usuario',
}

PANEL_ADMIN = PANEL_POR_ROL['administrador']
PANEL_ASISTENTE = PANEL_POR_ROL['asistente']


def ruta_por_rol(usuario):
    """URL del panel que le corresponde al usuario según su rol."""
    return reverse(PANEL_POR_ROL.get(usuario.rol, 'dashboard_usuario'))


def volver_al_panel(request, tab):
    """Vuelve al panel del rol de quien hizo la acción, en la pestaña indicada."""
    return a_panel(PANEL_POR_ROL[request.user.rol], tab)
