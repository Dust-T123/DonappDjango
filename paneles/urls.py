from django.urls import path

from . import views

urlpatterns = [
    path('administrador/dashboard/', views.dashboard_administrador, name='dashboard_administrador'),
    path('asistente/dashboard/', views.dashboard_asistente, name='dashboard_asistente'),
    path('asistente/donantes/<int:pk>/historial/', views.donante_historial, name='asis_donante_historial'),
    path('usuario/dashboard/', views.dashboard_usuario, name='dashboard_usuario'),
]
