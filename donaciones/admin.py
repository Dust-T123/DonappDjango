from django.contrib import admin

from donaciones.models import Donacion, DonacionUsuario

admin.site.register(Donacion)
admin.site.register(DonacionUsuario)
