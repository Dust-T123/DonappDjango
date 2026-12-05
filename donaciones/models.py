"""Donaciones y su relación con el donante."""

from django.core.exceptions import ValidationError
from django.db import models

from categorias.models import Categoria
from core.utils import opciones
from cuentas.models import Usuario


ESTADOS_DONACION = opciones('pendiente', 'aprobada', 'cancelada', 'completada', 'rechazada')


class Donacion(models.Model):
    descripcion = models.CharField(max_length=200)
    imagen = models.ImageField(upload_to='donaciones/', null=True, blank=True)
    estado = models.CharField(max_length=15, choices=ESTADOS_DONACION, default='pendiente')
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    observacion = models.CharField(max_length=200, null=True, blank=True)
    stock = models.IntegerField(default=0)
    categoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.SET_NULL, related_name='donaciones'
    )

    class Meta:
        db_table = 'core_donacion'
        verbose_name_plural = 'donaciones'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(stock__gte=0),
                name='chk_donacion_stock_no_negativo',
            )
        ]

    def __str__(self):
        return self.descripcion


class DonacionUsuario(models.Model):
    fecha_creacion = models.DateField(auto_now_add=True)
    donante = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='donaciones_realizadas', limit_choices_to={'rol': 'donante'},
    )
    donacion = models.ForeignKey(
        Donacion, null=True, blank=True, on_delete=models.SET_NULL, related_name='donantes'
    )

    class Meta:
        db_table = 'core_donacionusuario'

    def clean(self):
        if self.donante and self.donante.rol != 'donante':
            raise ValidationError('Solo los usuarios con rol donante pueden realizar donaciones.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)
