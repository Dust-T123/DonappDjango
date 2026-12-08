from django.urls import path

from cuentas.decorators import rol_requerido
from . import views

# Las vistas de gestión compartidas admiten ambos roles; cada panel exige el suyo en su URL.
solo_asistente = rol_requerido('asistente')
solo_administrador = rol_requerido('administrador')

urlpatterns = [
    path('administrador/visitas/<int:pk>/estado/', solo_administrador(views.visita_estado), name='adm_visita_estado'),
    path('administrador/visitas/<int:pk>/nota/', solo_administrador(views.visita_nota_personal), name='adm_visita_nota'),
    path('asistente/visitas/<int:pk>/estado/', solo_asistente(views.visita_estado), name='asis_visita_estado'),
    path('asistente/visitas/<int:pk>/nota/', solo_asistente(views.visita_nota_personal), name='asis_visita_nota'),
    path('usuario/visitas/crear/', views.visita_crear, name='usuario_visita_crear'),
    path('usuario/visitas/<int:pk>/cancelar/', views.visita_cancelar, name='usuario_visita_cancelar'),
    path('usuario/visitas/<int:pk>/nota/', views.visita_nota_donante, name='usuario_visita_nota'),
]
