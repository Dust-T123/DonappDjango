"""Categorías con las que se clasifican donaciones y solicitudes."""

from django.db import models

from cuentas.models import Usuario


PALABRAS_PERECEDERAS = ('aliment', 'comida', 'mercado', 'bebida', 'lacte', 'lácte', 'perecedero', 'fruta',
                        'verdura', 'carne', 'granos', 'abarrote', 'medicin', 'droga',
                        'enlatad', 'aceite', 'leche', 'suplemento')


class Categoria(models.Model):
    nombre = models.CharField(max_length=100)
    requiere_vencimiento = models.BooleanField(default=False, db_default=False)
    creado_por = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='categorias_creadas'
    )

    class Meta:
        db_table = 'core_categoria'

    def __str__(self):
        return self.nombre

    @property
    def exige_vencimiento(self):
        """Marcada a mano o detectada por el nombre (alimentos, bebidas, medicinas...)."""
        nombre = (self.nombre or '').lower()
        return self.requiere_vencimiento or any(p in nombre for p in PALABRAS_PERECEDERAS)
