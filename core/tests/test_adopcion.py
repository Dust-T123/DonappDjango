from io import StringIO

from django.core.management import CommandError, call_command
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.test import TestCase

APPS_NUEVAS = ['cuentas', 'categorias', 'donaciones', 'solicitudes', 'eventos', 'visitas']


class AdoptarMigracionesCoreTests(TestCase):
    """El comando que pasa una BD creada con la app única `core` a la estructura por apps."""

    def setUp(self):
        self.registro = MigrationRecorder(connection)
        self.Migracion = self.registro.Migration

    def simular_base_vieja(self, core=('0001_initial', '0002_estados_solicitud_constraints', '0003_normalizar_hashes_laravel')):
        """Deja django_migrations como la dejó el código anterior: historial de `core` y ninguna app nueva."""
        self.Migracion.objects.filter(app__in=APPS_NUEVAS + ['core']).delete()
        for nombre in core:
            self.registro.record_applied('core', nombre)

    def correr(self, *args):
        salida = StringIO()
        call_command('adoptar_migraciones_core', *args, stdout=salida)
        return salida.getvalue()

    def nuevas_registradas(self):
        return set(self.Migracion.objects.filter(app__in=APPS_NUEVAS, name='0001_initial').values_list('app', flat=True))

    def test_adopta_una_base_vieja_y_es_idempotente(self):
        self.simular_base_vieja()
        self.assertEqual(self.nuevas_registradas(), set())
        self.assertTrue('Listo' in self.correr())
        self.assertEqual(self.nuevas_registradas(), set(APPS_NUEVAS))
        self.assertTrue('Ya está adoptada' in self.correr())
        self.assertEqual(self.Migracion.objects.filter(app__in=APPS_NUEVAS, name='0001_initial').count(), len(APPS_NUEVAS))

    def test_dry_run_no_modifica_nada(self):
        self.simular_base_vieja()
        texto = self.correr('--dry-run')
        self.assertTrue('Se registrarán' in texto and 'no se modificó' in texto)
        self.assertEqual(self.nuevas_registradas(), set())

    def test_no_exige_la_0003_vieja_porque_la_repite_cuentas(self):
        self.simular_base_vieja(core=('0001_initial', '0002_estados_solicitud_constraints'))
        self.correr()
        self.assertEqual(self.nuevas_registradas(), set(APPS_NUEVAS))

    def test_se_niega_si_a_la_base_le_faltan_migraciones_viejas(self):
        self.simular_base_vieja(core=('0001_initial',))
        with self.assertRaisesMessage(CommandError, '0002_estados_solicitud_constraints'):
            self.correr()
        self.assertEqual(self.nuevas_registradas(), set(), 'no debe registrar nada si no cumple los requisitos')

    def test_se_niega_si_el_estado_es_mixto(self):
        self.simular_base_vieja()
        self.registro.record_applied('cuentas', '0001_initial')
        with self.assertRaisesMessage(CommandError, 'Estado mixto'):
            self.correr()

    def test_se_niega_en_una_base_vacia_o_ajena(self):
        self.Migracion.objects.filter(app__in=APPS_NUEVAS + ['core']).delete()
        with self.assertRaisesMessage(CommandError, 'base vacía o ajena'):
            self.correr()

    def test_en_una_base_nueva_dice_que_no_hay_nada_que_adoptar(self):
        self.assertTrue('Ya está adoptada' in self.correr())   # la base de pruebas se creó con migrate
