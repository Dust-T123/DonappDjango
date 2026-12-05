from django.urls import path

from cuentas.decorators import rol_requerido
from . import views

# Las vistas de gestión compartidas admiten ambos roles; cada panel exige el suyo en su URL.
solo_asistente = rol_requerido('asistente')
solo_administrador = rol_requerido('administrador')

urlpatterns = [
    path('administrador/categorias/crear/', solo_administrador(views.categoria_crear), name='adm_categoria_crear'),
    path('administrador/categorias/<int:pk>/editar/', solo_administrador(views.categoria_editar), name='adm_categoria_editar'),
    path('administrador/categorias/<int:pk>/eliminar/', views.categoria_eliminar, name='adm_categoria_eliminar'),
    path('asistente/categorias/crear/', solo_asistente(views.categoria_crear), name='asis_categoria_crear'),
    path('asistente/categorias/<int:pk>/editar/', solo_asistente(views.categoria_editar), name='asis_categoria_editar'),
]
