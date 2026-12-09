from django.db import IntegrityError, transaction
from django.test import TestCase

from categorias.models import Categoria
from core.testing import PNG, archivo, crear_usuario
from donaciones.forms import DonacionForm
from donaciones.models import Donacion, DonacionUsuario


class DonacionFormTests(TestCase):
    def setUp(self):
        self.cat = Categoria.objects.create(nombre='Ropa')

    def form(self, archivos=None, **cambios):
        datos = {'descripcion': 'Camisas talla M', 'idCategoria': self.cat.id, 'stock': 3,
                 'attr_talla': 'M', 'attr_condicion': 'Nuevo'}
        datos.update(cambios)
        return DonacionForm(datos, archivos or {})

    def test_datos_validos(self):
        form = self.form()
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['idCategoria'], self.cat)

    def test_rechaza_descripcion_corta_stock_fuera_de_rango_y_categoria_inexistente(self):
        for cambios in ({'descripcion': 'ab'}, {'stock': 0}, {'stock': 10000}, {'stock': ''}, {'idCategoria': 99999}, {'idCategoria': ''}):
            self.assertFalse(self.form(**cambios).is_valid(), cambios)

    def test_la_imagen_es_opcional_pero_debe_ser_una_imagen_de_verdad(self):
        self.assertTrue(self.form(archivos={'imagen': archivo('a.png', PNG)}).is_valid())
        falsa = self.form(archivos={'imagen': archivo('a.png', b'<?php echo 1;', 'image/png')})
        self.assertFalse(falsa.is_valid())
        self.assertIn('imagen', falsa.errors)


class DonacionModelTests(TestCase):
    def setUp(self):
        self.cat = Categoria.objects.create(nombre='Ropa')

    def test_estado_inicial_pendiente(self):
        self.assertEqual(Donacion.objects.create(descripcion='Mesa', categoria=self.cat).estado, 'pendiente')

    def test_la_base_de_datos_rechaza_un_stock_negativo(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Donacion.objects.create(descripcion='Mesa', categoria=self.cat, stock=-1)

    def test_una_donacion_puede_tener_varios_donantes_y_un_donante_varias_donaciones(self):
        ana, beto = crear_usuario('ana@x.co'), crear_usuario('beto@x.co')
        d1 = Donacion.objects.create(descripcion='Mesa', categoria=self.cat)
        d2 = Donacion.objects.create(descripcion='Silla', categoria=self.cat)
        for donante, donacion in ((ana, d1), (beto, d1), (ana, d2)):
            DonacionUsuario.objects.create(donante=donante, donacion=donacion)
        self.assertEqual(Donacion.objects.filter(donantes__donante=ana).count(), 2)
        self.assertEqual(DonacionUsuario.objects.filter(donacion=d1).count(), 2)

    def test_al_borrar_una_categoria_la_donacion_se_conserva_sin_categoria(self):
        donacion = Donacion.objects.create(descripcion='Mesa', categoria=self.cat)
        self.cat.delete()
        donacion.refresh_from_db()
        self.assertIsNone(donacion.categoria)
