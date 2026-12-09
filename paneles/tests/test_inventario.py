"""Gestión manual del stock con constancia."""

from django.test import TestCase
from django.urls import reverse

from categorias.models import Categoria
from cuentas.tests.test_acceso import crear_usuario
from donaciones.models import Donacion, MovimientoStock


class InventarioTests(TestCase):
    def setUp(self):
        self.asis = crear_usuario('asis@x.co', rol='asistente')
        self.cat = Categoria.objects.create(nombre='Hogar')
        self.client.force_login(self.asis)

    def accion(self, lote, accion, **datos):
        return self.client.post(reverse('stock_accion', args=[lote.id, accion]), datos)

    def test_ingreso_separacion_y_baja_dejan_constancia(self):
        self.client.post(reverse('stock_agregar'), {
            'descripcion': 'Olla grande', 'categoria': self.cat.id, 'cantidad': '5', 'motivo': 'Entrega en sede'})
        lote = Donacion.objects.get()
        self.accion(lote, 'no_apto', cantidad='2', motivo='Llegaron abolladas')
        lote.refresh_from_db()
        self.assertEqual(lote.stock, 3)
        self.assertEqual(Donacion.objects.get(apto=False).stock, 2)
        self.accion(lote, 'baja', motivo='Retiro por inventario')
        lote.refresh_from_db()
        self.assertEqual((lote.stock, lote.estado), (0, 'completada'))
        self.assertEqual(MovimientoStock.objects.count(), 4)

    def test_sin_motivo_no_cambia(self):
        lote = Donacion.objects.create(descripcion='Olla grande', categoria=self.cat, stock=1, estado='aprobada')
        self.accion(lote, 'baja', motivo='')
        lote.refresh_from_db()
        self.assertEqual(lote.estado, 'aprobada')
        r = self.client.get(reverse('dashboard_asistente'), {'tab': 'stock'})
        self.assertContains(r, 'Gestionar lotes')
        self.assertContains(r, 'Olla grande')

    def test_accion_en_bloque(self):
        lotes = [Donacion.objects.create(descripcion=f'Olla {n}', categoria=self.cat, stock=2, estado='aprobada')
                 for n in ('uno', 'dos')]
        self.client.post(reverse('stock_masivo', args=['no_apto']),
                         {'ids': [l.id for l in lotes], 'motivo': 'Bodega inundada'})
        self.assertEqual(Donacion.objects.filter(apto=False).count(), 2)
        self.assertEqual(MovimientoStock.objects.count(), 2)

    def test_reportes_traen_filtros_combinables(self):
        r = self.client.get(reverse('dashboard_asistente'), {'tab': 'reportes'})
        reportes = r.context['reportes_extra']
        self.assertIn('movimientos', reportes)
        self.assertGreaterEqual(len(reportes['inventario']['filtros']), 2)
        self.assertEqual(reportes['visitas']['fecha'], 3)
