from django.urls import path

from cuentas.decorators import rol_requerido
from . import views

# Las vistas de gestión compartidas admiten ambos roles; cada panel exige el suyo en su URL.
solo_asistente = rol_requerido('asistente')
solo_administrador = rol_requerido('administrador')

urlpatterns = [
    path('administrador/eventos/crear/', solo_administrador(views.evento_crear), name='adm_evento_crear'),
    path('administrador/eventos/<int:pk>/editar/', solo_administrador(views.evento_editar), name='adm_evento_editar'),
    path('administrador/eventos/<int:pk>/estado/', solo_administrador(views.evento_estado), name='adm_evento_estado'),
    path('administrador/eventos/<int:pk>/eliminar/', views.evento_eliminar, name='adm_evento_eliminar'),
    path('asistente/eventos/crear/', solo_asistente(views.evento_crear), name='asis_evento_crear'),
    path('asistente/eventos/<int:pk>/editar/', solo_asistente(views.evento_editar), name='asis_evento_editar'),
    path('asistente/eventos/<int:pk>/estado/', solo_asistente(views.evento_estado), name='asis_evento_estado'),
]
