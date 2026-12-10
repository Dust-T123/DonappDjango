"""Pruebas de paginación en el servidor y de la carga masiva en segundo plano."""

from unittest import mock

from django.urls import reverse

from donaciones.models import Donacion
from paneles.paginacion import POR_PAGINA
from paneles.tests.test_centro import Base, csv_file


class PaginacionTests(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from core.testing import crear_usuario
        for i in range(30):
            crear_usuario(f'masa{i}@x.co', nombre=f'Masa {i}', num_documento=f'7{i:07d}')
        Donacion.objects.bulk_create([Donacion(descripcion=f'Cosa {i}', stock=1, estado='pendiente') for i in range(30)])

    def test_administrador_recibe_solo_una_pagina_de_usuarios(self):
        self.entrar(self.admin)
        r = self.client.get(reverse('dashboard_administrador'))
        self.assertEqual(len(r.context['usuarios']), POR_PAGINA)
        self.assertGreater(r.context['pagina_usuarios'].paginator.count, POR_PAGINA)
        r2 = self.client.get(reverse('dashboard_administrador'), {'pag_usr': 2})
        self.assertEqual(r2.context['pagina_usuarios'].number, 2)
        self.assertFalse({u.id for u in r.context['usuarios']} & {u.id for u in r2.context['usuarios']})

    def test_pagina_invalida_o_fuera_de_rango_no_rompe(self):
        self.entrar(self.admin)
        for valor in ('abc', '-3', '9999', ''):
            r = self.client.get(reverse('dashboard_administrador'), {'pag_usr': valor})
            self.assertEqual(r.status_code, 200, valor)

    def test_asistente_pagina_donaciones(self):
        self.entrar(self.asis)
        r = self.client.get(reverse('dashboard_asistente'))
        self.assertEqual(len(r.context['donaciones']), POR_PAGINA)
        self.assertEqual(r.context['pagina_donaciones'].paginator.count, 30)

    def test_el_filtro_se_aplica_antes_de_paginar(self):
        self.entrar(self.asis)
        r = self.client.get(reverse('dashboard_asistente'), {'don_search': 'Cosa 7'})
        self.assertEqual([d.descripcion for d in r.context['donaciones']], ['Cosa 7'])


class CargaSegundoPlanoTests(Base):
    def setUp(self):
        self.entrar(self.asis)

    def iniciar(self, texto='nombre\nJuguetes\n'):
        with mock.patch('paneles.centro.trabajos.SINCRONO', True):
            return self.client.post(reverse('centro_carga'), {'archivo': csv_file(texto), 'tipo': 'categorias', 'simular': '1'})

    def test_devuelve_un_trabajo_y_luego_el_informe_una_sola_vez(self):
        r = self.iniciar()
        self.assertEqual(r.status_code, 200)
        url = reverse('centro_carga_estado', args=[r.json()['trabajo']])
        t = self.client.get(url).json()
        self.assertEqual((t['estado'], t['informe']['total_creadas']), ('terminado', 1))
        self.assertEqual(self.client.get(url).status_code, 404)  # ya entregado

    def test_trabajo_inexistente_responde_con_motivo(self):
        r = self.client.get(reverse('centro_carga_estado', args=['nada']))
        self.assertEqual(r.status_code, 404)
        self.assertIn('no existe', r.json()['error'])

    def test_otro_usuario_no_ve_el_resultado(self):
        trabajo = self.iniciar().json()['trabajo']
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('centro_carga_estado', args=[trabajo])).status_code, 404)

    def test_un_error_de_la_carga_llega_con_su_motivo(self):
        with mock.patch('paneles.centro.carga.importar', side_effect=RuntimeError('boom')):
            trabajo = self.iniciar().json()['trabajo']
        t = self.client.get(reverse('centro_carga_estado', args=[trabajo])).json()
        self.assertEqual(t['estado'], 'error')
        self.assertIn('problema del sistema', t['error'])
        self.assertNotIn('boom', t['error'])   # el detalle técnico queda en el registro, no en pantalla
