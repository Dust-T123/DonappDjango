from django.urls import path

from . import views
from .views import inventario

urlpatterns = [
    path('administrador/dashboard/', views.dashboard_administrador, name='dashboard_administrador'),
    path('asistente/dashboard/', views.dashboard_asistente, name='dashboard_asistente'),
    path('asistente/donantes/<int:pk>/historial/', views.donante_historial, name='asis_donante_historial'),
    path('usuario/dashboard/', views.dashboard_usuario, name='dashboard_usuario'),
    # Gestión de stock
    path('stock/masivo/<str:accion>/', inventario.stock_masivo, name='stock_masivo'),
    path('stock/agregar/', inventario.stock_agregar, name='stock_agregar'),
    path('stock/<int:pk>/<str:accion>/', inventario.stock_accion, name='stock_accion'),
    # Centro Donapp
    path('administrador/respaldo/', views.respaldo_descargar, name='adm_respaldo'),
    path('centro/resumen/', views.centro.resumen, name='centro_resumen'),
    path('centro/leer/', views.centro.leer, name='centro_leer'),
    path('centro/stock/', views.centro.stock_disponible, name='centro_stock'),
    path('centro/evaluar/<str:tipo>/<int:pk>/', views.centro.evaluar, name='centro_evaluar'),
    path('centro/bitacora/<int:pk>/', views.centro.bitacora, name='centro_bitacora'),
    path('centro/pendientes/', views.centro.pendientes, name='centro_pendientes'),
    path('centro/masivo/', views.centro.masivo, name='centro_masivo'),
    path('centro/automatizar/', views.centro.automatizar_ahora, name='centro_automatizar'),
    path('centro/analisis/', views.centro.analizar, name='centro_analisis'),
    path('centro/carga/', views.centro.cargar, name='centro_carga'),
    path('centro/carga/estado/<str:trabajo>/', views.centro.carga_estado, name='centro_carga_estado'),
    path('centro/plantilla/', views.centro.plantilla, name='centro_plantilla'),
    path('centro/exportar/<str:tipo>/', views.centro.exportar, name='centro_exportar'),
]
