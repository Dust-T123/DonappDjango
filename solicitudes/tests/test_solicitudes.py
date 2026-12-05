from django.test import TestCase

from categorias.models import Categoria
from core.testing import crear_usuario
from solicitudes.forms import SolicitudForm
from solicitudes.models import Solicitud


class SolicitudFormTests(TestCase):
    def setUp(self):
        self.cat = Categoria.objects.create(nombre='Alimentos')

    def form(self, **cambios):
        datos = {'descripcion': 'Necesito un mercado', 'idCategoria': self.cat.id}
        datos.update(cambios)
        return SolicitudForm(datos)

    def test_datos_validos(self):
        self.assertTrue(self.form().is_valid())

    def test_rechaza_descripcion_corta_o_larga_y_categoria_invalida(self):
        for cambios in ({'descripcion': 'ab'}, {'descripcion': 'a' * 301}, {'idCategoria': 99999}, {'idCategoria': ''}):
            self.assertFalse(self.form(**cambios).is_valid(), cambios)

    def test_acepta_exactamente_el_limite(self):
        self.assertTrue(self.form(descripcion='a' * 300).is_valid())


class SolicitudModelTests(TestCase):
    def test_estado_inicial_fecha_automatica_y_gestor_opcional(self):
        solicitud = Solicitud.objects.create(descripcion='Cobijas', solicitante=crear_usuario('ana@x.co'))
        self.assertEqual(solicitud.estado, 'pendiente')
        self.assertIsNotNone(solicitud.fecha_creacion)
        self.assertIsNone(solicitud.gestor)
