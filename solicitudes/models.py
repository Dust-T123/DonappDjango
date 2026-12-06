"""Solicitudes de ayuda."""

from django.core.exceptions import ValidationError
from django.db import models

from categorias.models import Categoria
from core.utils import opciones
from cuentas.models import Usuario


ESTADOS_SOLICITUD = opciones('pendiente', 'aprobada', 'rechazada', 'cancelada', 'completada')


class Solicitud(models.Model):
    descripcion = models.CharField(max_length=300)
    estado = models.CharField(max_length=15, choices=ESTADOS_SOLICITUD, default='pendiente')
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    observacion = models.CharField(max_length=300, null=True, blank=True)
    solicitante = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='solicitudes', limit_choices_to={'rol': 'donante'},
    )
    categoria = models.ForeignKey(
        Categoria, null=True, blank=True, on_delete=models.SET_NULL, related_name='solicitudes'
    )
    gestor = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='solicitudes_gestionadas'
    )

    class Meta:
        db_table = 'core_solicitud'
        verbose_name_plural = 'solicitudes'

    def clean(self):
        if self.solicitante and self.solicitante.rol != 'donante':
            raise ValidationError('Solo los usuarios con rol donante pueden crear solicitudes.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.descripcion
