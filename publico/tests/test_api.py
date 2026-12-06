from django.test import TestCase

from core.testing import crear_usuario_con_clave as crear_usuario
from donaciones.models import Donacion
from eventos.models import Evento


class ApiTests(TestCase):
    def setUp(self):
        Evento.objects.create(nombre='Activo', estado='publicado')
        Evento.objects.create(nombre='Borrador', estado='borrador')

    def test_estadisticas(self):
        crear_usuario()
        Donacion.objects.create(descripcion='x', stock=1)
        d = self.client.get('/api/estadisticas').json()
        self.assertTrue(d['success'])
        self.assertEqual(d['data']['total_donantes'], 1)
        self.assertEqual(d['data']['eventos_activos'], 1)

    def test_eventos_solo_activos(self):
        d = self.client.get('/api/eventos').json()
        self.assertEqual(d['total'], 1)
        self.assertEqual(d['data'][0]['nombre'], 'Activo')

    def test_evento_inactivo_404(self):
        borrador = Evento.objects.get(nombre='Borrador')
        self.assertEqual(self.client.get(f'/api/eventos/{borrador.pk}').status_code, 404)

    def test_index_carga(self):
        self.assertEqual(self.client.get('/').status_code, 200)
