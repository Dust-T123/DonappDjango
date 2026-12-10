from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('publico.urls')),
    path('', include('cuentas.urls')),
    path('', include('paneles.urls')),
    path('', include('paneles.urls_rendimiento')),
    path('', include('categorias.urls')),
    path('', include('donaciones.urls')),
    path('', include('solicitudes.urls')),
    path('', include('eventos.urls')),
    path('', include('visitas.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)