from django.urls import path

from cuentas.decorators import rol_requerido
from . import views

# Las vistas de gestión compartidas admiten ambos roles; cada panel exige el suyo en su URL.
solo_asistente = rol_requerido('asistente')
solo_administrador = rol_requerido('administrador')

urlpatterns = [
    path('administrador/solicitudes/<int:pk>/estado/', solo_administrador(views.solicitud_estado), name='adm_solicitud_estado'),
    path('asistente/solicitudes/<int:pk>/estado/', solo_asistente(views.solicitud_estado), name='asis_solicitud_estado'),
    path('usuario/solicitudes/crear/', views.solicitud_crear, name='usuario_solicitud_crear'),
    path('usuario/solicitudes/<int:pk>/editar/', views.solicitud_editar, name='usuario_solicitud_editar'),
    path('usuario/solicitudes/<int:pk>/cancelar/', views.solicitud_cancelar, name='usuario_solicitud_cancelar'),
]
