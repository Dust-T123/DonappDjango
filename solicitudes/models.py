"""Solicitudes de ayuda."""

from django.core.exceptions import ValidationError
from django.db import models

from categorias import atributos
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
    prioridad_verificada_en = models.DateTimeField(null=True, blank=True)
    cantidad = models.PositiveIntegerField(default=1, db_default=1)
    articulo = models.CharField(max_length=200, blank=True, default='', db_default='')
    atributos = models.JSONField(null=True, blank=True)
    acepta_similar = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = 'core_solicitud'
        verbose_name_plural = 'solicitudes'
        constraints = [
            models.CheckConstraint(condition=models.Q(cantidad__gte=1), name='chk_solicitud_cantidad_positiva'),
        ]

    def clean(self):
        if self.solicitante and self.solicitante.rol != 'donante':
            raise ValidationError('Solo los usuarios con rol donante pueden crear solicitudes.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    @property
    def ficha(self):
        texto = atributos.resumen(self.atributos)
        if self.acepta_similar:
            texto = ' · '.join(filter(None, [texto, 'Acepta similar']))
        return texto

    def __str__(self):
        return self.descripcion
