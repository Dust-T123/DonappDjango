"""Donaciones y su relación con el donante."""

from django.core.exceptions import ValidationError
from django.db import models

from categorias import atributos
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
    fecha_vencimiento = models.DateField(null=True, blank=True)
    apto = models.BooleanField(default=True, db_default=True)
    motivo_no_apto = models.CharField(max_length=200, null=True, blank=True)
    # Datos propios de la categoría (talla, estado, tiempo de uso...). Ver categorias/atributos.py
    atributos = models.JSONField(null=True, blank=True)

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

    @property
    def ficha(self):
        return atributos.resumen(self.atributos)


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


class AsignacionStock(models.Model):
    """Unidades de un lote (donación aprobada) reservadas para una solicitud aprobada."""
    ESTADOS = opciones('reservada', 'entregada', 'liberada')
    solicitud = models.ForeignKey('solicitudes.Solicitud', on_delete=models.CASCADE, related_name='asignaciones')
    donacion = models.ForeignKey(Donacion, on_delete=models.CASCADE, related_name='asignaciones')
    cantidad = models.PositiveIntegerField()
    estado = models.CharField(max_length=10, choices=ESTADOS, default='reservada')
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_asignacionstock'
        verbose_name_plural = 'asignaciones de stock'


class MovimientoStock(models.Model):
    """Constancia de cada cambio hecho a mano en el inventario. No se edita ni se borra."""
    donacion = models.ForeignKey(Donacion, null=True, blank=True, on_delete=models.SET_NULL, related_name='movimientos')
    articulo = models.CharField(max_length=200)
    autor = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='movimientos_stock')
    accion = models.CharField(max_length=20)
    motivo = models.CharField(max_length=200)
    detalle = models.CharField(max_length=300, blank=True, default='')
    unidades_antes = models.PositiveIntegerField(default=0)
    unidades_despues = models.PositiveIntegerField(default=0)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_movimientostock'
        ordering = ['-id']
        verbose_name_plural = 'movimientos de stock'
