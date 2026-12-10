"""Rendimiento mensual y turno justo ante la escasez."""

from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from categorias.models import Categoria
from core.testing import crear_usuario
from donaciones.models import AsignacionStock, Donacion
from paneles.centro import escasez, rendimiento
from solicitudes.models import Solicitud


def donante(correo, prioridad=None, verificada=True, doc=None):
    extra = {'num_documento': doc} if doc else {}
    u = crear_usuario(correo, nombre=correo.split('@')[0], **extra)
    if prioridad:
        u.prioridad = prioridad
        u.prioridad_verificada_en = timezone.now() if verificada else None
        u.save()
    return u


class RendimientoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cat = Categoria.objects.create(nombre='Cobijas')
        cls.a, cls.b, cls.c = donante('a@x.co', doc='1001'), donante('b@x.co', doc='1002'), donante('c@x.co', doc='1003')
        cls.lote = Donacion.objects.create(descripcion='Cobija', stock=10, estado='aprobada', categoria=cls.cat)
        cls.s1 = Solicitud.objects.create(descripcion='Cobija', solicitante=cls.a, categoria=cls.cat, cantidad=2, estado='completada')
        cls.s2 = Solicitud.objects.create(descripcion='Cobija', solicitante=cls.b, categoria=cls.cat, cantidad=1, estado='rechazada')
        cls.s3 = Solicitud.objects.create(descripcion='Cobija', solicitante=cls.c, categoria=cls.cat, cantidad=3, estado='pendiente')
        AsignacionStock.objects.create(solicitud=cls.s1, donacion=cls.lote, cantidad=2, estado='entregada')

    def test_indicadores_del_mes(self):
        hoy = timezone.localdate()
        m = rendimiento.calcular(hoy.year, hoy.month)
        self.assertEqual(m['solicitudes_recibidas'], 3)
        self.assertEqual(m['solicitudes_completadas'], 1)
        self.assertEqual(m['solicitudes_rechazadas'], 1)
        self.assertEqual(m['tasa_resolucion'], 33.3)
        self.assertEqual((m['hogares_ayudados'], m['unidades_entregadas']), (1, 2))
        self.assertEqual(m['unidades_recibidas'], 12)          # 10 en stock + 2 entregadas
        self.assertEqual((m['pendientes'], m['unidades_pedidas'], m['hogares_por_ayudar']), (1, 3, 1))

    @override_settings(METAS_RENDIMIENTO={'tasa_resolucion': 30, 'hogares_ayudados': 5})
    def test_metas_y_texto(self):
        hoy = timezone.localdate()
        m = rendimiento.calcular(hoy.year, hoy.month)
        filas, cumplidas = rendimiento.evaluar(m)
        por = {f['clave']: f for f in filas}
        self.assertTrue(por['tasa_resolucion']['cumplida'])
        self.assertFalse(por['hogares_ayudados']['cumplida'])
        texto = ' '.join(rendimiento.redactar(m, filas, cumplidas))
        texto = texto.replace('33,3', '33.3')
        for frag in ('33.3', 'Ayudó a 1 hogar', 'quedan por ayudar 1 hogar', 'metas del mes'):
            self.assertIn(frag, texto)

    def test_mes_sin_actividad_no_rompe(self):
        m = rendimiento.calcular(2021, 1)
        filas, cumplidas = rendimiento.evaluar(m)
        self.assertIn('no hay actividad', ' '.join(rendimiento.redactar(m, filas, cumplidas)))

    def test_vista_solo_para_el_equipo_y_csv(self):
        self.client.force_login(self.a)
        self.assertEqual(self.client.get(reverse('rendimiento')).status_code, 403)
        self.client.force_login(crear_usuario('eq@x.co', rol='asistente'))
        self.assertEqual(self.client.get(reverse('rendimiento')).status_code, 200)
        self.assertEqual(self.client.get(reverse('rendimiento'), {'mes': 'basura'}).status_code, 200)
        r = self.client.get(reverse('rendimiento'), {'formato': 'csv'})
        self.assertIn('text/csv', r['Content-Type'])
        self.assertIn('Hogares ayudados', r.content.decode())


class EscasezTests(TestCase):
    def setUp(self):
        self.cat = Categoria.objects.create(nombre='Estufas')
        self.lote = Donacion.objects.create(descripcion='Estufa', stock=2, estado='aprobada', categoria=self.cat)

    def pedir(self, usuario, cantidad=1, dias=0):
        s = Solicitud.objects.create(descripcion='Estufa', solicitante=usuario, categoria=self.cat, cantidad=cantidad)
        if dias:
            Solicitud.objects.filter(pk=s.pk).update(fecha_creacion=timezone.now() - timedelta(days=dias))
        return s

    def test_prioridad_verificada_va_primero_y_la_antiguedad_desempata(self):
        baja = donante('baja@x.co', 'baja', doc='2001')
        urgente = donante('urg@x.co', 'urgente', doc='2002')
        vieja = donante('vieja@x.co', 'baja', doc='2003')
        self.pedir(baja, dias=1); self.pedir(urgente); self.pedir(vieja, dias=20)
        filas, hogares = escasez.cola(self.cat.id, 2)
        self.assertEqual([f['solicitante'].nombre for f in filas], ['urg', 'vieja', 'baja'])
        self.assertEqual(hogares, 3)

    def test_quien_recibio_hace_poco_pasa_despues(self):
        recibio, nuevo = donante('rec@x.co', 'alta', doc='3001'), donante('nue@x.co', 'alta', doc='3002')
        previa = Solicitud.objects.create(descripcion='Estufa', solicitante=recibio, categoria=self.cat, estado='completada')
        AsignacionStock.objects.create(solicitud=previa, donacion=self.lote, cantidad=1, estado='entregada')
        self.pedir(recibio, dias=30); self.pedir(nuevo, dias=1)
        filas, _ = escasez.cola(self.cat.id, 2)
        self.assertEqual([f['solicitante'].nombre for f in filas], ['nue', 'rec'])

    def test_cupo_justo_reparte_parejo(self):
        self.assertEqual(escasez.cupo_justo(10, 5, 4), 2)
        self.assertEqual(escasez.cupo_justo(3, 10, 4), 1)
        self.assertEqual(escasez.cupo_justo(10, 2, 3), 3)
        self.assertEqual(escasez.cupo_justo(0, 4, 2), 0)

    def test_panorama_solo_lista_categorias_con_deficit(self):
        for i in range(4):
            self.pedir(donante(f'u{i}@x.co', 'alta', doc=f'400{i}'))
        p = escasez.panorama()
        self.assertEqual(len(p), 1)
        self.assertEqual((p[0]['pedido'], p[0]['stock'], p[0]['faltan'], p[0]['atendidos']), (4, 2, 2, 2))
        Donacion.objects.filter(pk=self.lote.pk).update(stock=10)
        self.assertEqual(escasez.panorama(), [])


class RendimientoMenuTests(TestCase):
    def test_el_equipo_ve_el_enlace_en_su_menu_y_el_donante_no(self):
        from core.testing import crear_usuario
        enlace = reverse('rendimiento')
        for rol, panel in (('administrador', 'dashboard_administrador'), ('asistente', 'dashboard_asistente')):
            self.client.force_login(crear_usuario(f'{rol}@x.co', rol=rol))
            self.assertContains(self.client.get(reverse(panel)), f'href="{enlace}"')
        self.client.force_login(crear_usuario('dn@x.co'))
        self.assertNotContains(self.client.get(reverse('dashboard_usuario')), f'href="{enlace}"')
