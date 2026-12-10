from django.urls import path

from paneles.views.rendimiento import rendimiento_view

urlpatterns = [
    path('rendimiento/', rendimiento_view, name='rendimiento'),
]
