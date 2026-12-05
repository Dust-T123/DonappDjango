"""Eventos de la fundación."""

from django.db import models

from core.utils import opciones


ESTADOS_EVENTO = opciones('borrador', 'publicado', 'en_curso', 'finalizado', 'cancelado')

LUGAR_ENTREGA = 'Transversal 73 H Bis #75B 46 Sur, Barrio Sierra Morena V Sector'


class Evento(models.Model):
    nombre = models.CharField(max_length=150)
    contenido = models.TextField(null=True, blank=True)
    imagen = models.ImageField(upload_to='eventos/', null=True, blank=True)
    fecha_publicacion = models.DateField(null=True, blank=True)
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_fin = models.DateField(null=True, blank=True)
    lugar = models.CharField(max_length=255, null=True, blank=True, default=LUGAR_ENTREGA)
    estado = models.CharField(max_length=15, choices=ESTADOS_EVENTO, default='borrador')

    class Meta:
        db_table = 'core_evento'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(fecha_inicio__isnull=True)
                    | models.Q(fecha_fin__isnull=True)
                    | models.Q(fecha_fin__gte=models.F('fecha_inicio'))
                ),
                name='chk_evento_rango_fechas',
            )
        ]

    def __str__(self):
        return self.nombre


ESTADOS_EVENTO_ACTIVO = ('publicado', 'en_curso')
