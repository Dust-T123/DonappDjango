"""Requisitos por categoría, bienes similares y estados finales."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from categorias import atributos
from categorias.models import Categoria
from cuentas.tests.test_acceso import crear_usuario
from donaciones.models import Donacion
from eventos.models import Evento
from paneles.centro import stock
from solicitudes.models import Solicitud


class RequisitosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = crear_usuario('ana@x.co', nombre='Ana')
        cls.asis = crear_usuario('asis@x.co', rol='asistente')
        cls.ninos = Categoria.objects.create(nombre='Ropa para Niños y Niñas')

    def test_la_talla_es_obligatoria(self):
        self.assertEqual(atributos.leer(self.ninos, {}, 'solicitud')[0], {})
        self.assertIn('talla', atributos.leer(self.ninos, {}, 'solicitud')[1])
        self.assertEqual(atributos.leer(self.ninos, {'attr_talla': '10'}, 'solicitud'), ({'talla': '10'}, None))

    def test_similar_solo_si_se_acepta_y_a_un_paso(self):
        doce = Donacion.objects.create(descripcion='Camiseta infantil', categoria=self.ninos, stock=2,
                                       estado='aprobada', atributos={'talla': '12'})
        pedido = Solicitud.objects.create(descripcion='Camiseta infantil', solicitante=self.ana,
                                          categoria=self.ninos, atributos={'talla': '10'})
        self.assertFalse(stock.coincide(doce, pedido))
        pedido.acepta_similar = True
        self.assertTrue(stock.coincide(doce, pedido))
        pedido.atributos = {'talla': '6'}
        self.assertFalse(stock.coincide(doce, pedido))

    def test_estados_finales_no_cambian(self):
        self.client.force_login(self.asis)
        d = Donacion.objects.create(descripcion='Balón', stock=1, estado='completada')
        self.client.post(reverse('asis_donacion_estado', args=[d.id]), {'estado': 'pendiente'})
        d.refresh_from_db()
        self.assertEqual(d.estado, 'completada')
        hoy = timezone.localdate()
        e = Evento.objects.create(nombre='Jornada', estado='finalizado', fecha_inicio=hoy - timedelta(days=2),
                                  fecha_fin=hoy - timedelta(days=1))
        self.client.post(reverse('asis_evento_estado', args=[e.id]), {'estado': 'publicado', 'confirmar': '1'})
        e.refresh_from_db()
        self.assertEqual(e.estado, 'finalizado')
