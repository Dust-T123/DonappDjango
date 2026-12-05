from django.urls import path

from cuentas.decorators import rol_requerido
from . import views

# Las vistas de gestión compartidas admiten ambos roles; cada panel exige el suyo en su URL.
solo_asistente = rol_requerido('asistente')
solo_administrador = rol_requerido('administrador')

urlpatterns = [
    path('administrador/donaciones/<int:pk>/estado/', solo_administrador(views.donacion_estado), name='adm_donacion_estado'),
    path('asistente/donaciones/<int:pk>/estado/', solo_asistente(views.donacion_estado), name='asis_donacion_estado'),
    path('usuario/donaciones/crear/', views.donacion_crear, name='usuario_donacion_crear'),
    path('usuario/donaciones/<int:pk>/editar/', views.donacion_editar, name='usuario_donacion_editar'),
    path('usuario/donaciones/<int:pk>/cancelar/', views.donacion_cancelar, name='usuario_donacion_cancelar'),
]
