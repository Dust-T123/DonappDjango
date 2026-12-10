from django.urls import path

from . import api, views

urlpatterns = [
    path('', views.index, name='index'),
    path('terminos/', views.terminos, name='terminos'),
    path('ayuda/', views.ayuda, name='ayuda'),
    path('api/estadisticas', api.api_estadisticas, name='api_estadisticas'),
    path('api/eventos', api.api_eventos, name='api_eventos'),
    path('api/eventos/<int:pk>', api.api_evento, name='api_evento'),
]
