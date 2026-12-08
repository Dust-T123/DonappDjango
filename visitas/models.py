"""Visitas domiciliarias y su bitácora."""

from django.db import models

from core.utils import opciones
from cuentas.models import PRIORIDADES, Usuario


ESTADOS_VISITA = opciones('pendiente', 'aprobada', 'rechazada', 'realizada', 'cancelada')


class VisitaDomiciliaria(models.Model):
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='visitas')
    gestor = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='visitas_gestionadas'
    )
    direccion = models.CharField(max_length=255)
    motivo = models.CharField(max_length=300)
    fecha_preferida = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=15, choices=ESTADOS_VISITA, default='pendiente')
    observacion = models.CharField(max_length=300, null=True, blank=True)
    fecha_solicitud = models.DateTimeField(auto_now_add=True)
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    prioridad_resultante = models.CharField(max_length=10, choices=PRIORIDADES, null=True, blank=True)
    automatica = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = 'core_visitadomiciliaria'
        verbose_name_plural = 'visitas domiciliarias'
        indexes = [models.Index(fields=['usuario', 'estado'])]


class VisitaObservacion(models.Model):
    visita = models.ForeignKey(VisitaDomiciliaria, on_delete=models.CASCADE, related_name='observaciones')
    usuario = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='observaciones_escritas'
    )
    texto = models.CharField(max_length=500)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_visitaobservacion'
        verbose_name_plural = 'observaciones de visita'


ESTADOS_ACTIVOS_VISITA = ('pendiente', 'aprobada')

ESTADOS_FINALES_VISITA = ('rechazada', 'realizada', 'cancelada')
