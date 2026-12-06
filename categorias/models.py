"""Categorías con las que se clasifican donaciones y solicitudes."""

from django.db import models

from cuentas.models import Usuario


class Categoria(models.Model):
    nombre = models.CharField(max_length=100)
    creado_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='categorias_creadas'
    )

    class Meta:
        db_table = 'core_categoria'

    def __str__(self):
        return self.nombre
