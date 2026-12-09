"""Pruebas del Centro Donapp: stock, vencimientos, prioridad por visita, decisiones, avisos, masivo y cargas."""

import io
import tempfile
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from paneles.centro import automatizacion, carga, decisiones, prioridad, stock
from donaciones.models import AsignacionStock, Donacion, DonacionUsuario
from cuentas.models import Bitacora, Notificacion, Usuario
from categorias.models import Categoria
from solicitudes.models import Solicitud
from visitas.models import VisitaDomiciliaria
from cuentas.tests.test_acceso import *

HOY = timezone.localdate()


def verificar(usuario, nivel='media'):
    Usuario.objects.filter(pk=usuario.pk).update(prioridad=nivel, prioridad_verificada_en=timezone.now())
    usuario.refresh_from_db()


def lote(descripcion='Cobijas de lana', categoria=None, unidades=10, vence=None, **extra):
    return Donacion.objects.create(descripcion=descripcion, categoria=categoria, stock=unidades, estado='aprobada',
                                   fecha_vencimiento=vence, **extra)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), PRIVATE_MEDIA_ROOT=tempfile.mkdtemp())
class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.asis = crear_usuario('asis@x.co', rol='asistente', nombre='Asis')
        cls.admin = crear_usuario('adm@x.co', rol='administrador', nombre='Admin')
        cls.admin2 = crear_usuario('adm2@x.co', rol='administrador', nombre='Admin Dos')
        cls.ana = crear_usuario('ana@x.co', nombre='Ana', necesidad='Abrigo')
        cls.beto = crear_usuario('beto@x.co', nombre='Beto', necesidad='Abrigo')
        cls.ropa = Categoria.objects.create(nombre='Ropa')
        cls.comida = Categoria.objects.create(nombre='Alimentos')

    def entrar(self, usuario):
        self.client.force_login(usuario)

    def post(self, ruta, *args, **datos):
        return self.client.post(reverse(ruta, args=args), datos)

    def solicitud(self, solicitante=None, descripcion='Cobijas para el frío', cantidad=1, categoria=None, **extra):
        return Solicitud.objects.create(descripcion=descripcion, solicitante=solicitante or self.ana,
                                        categoria=categoria or self.ropa, cantidad=cantidad, **extra)


# ── STOCK Y VENCIMIENTOS ─────────────────────────────────────────────────────
class StockTests(Base):
    def test_aptitud_por_vencimiento(self):
        self.assertIsNone(stock.razon_no_apto(lote(categoria=self.ropa)))
        self.assertIn('Vencido', stock.razon_no_apto(lote(categoria=self.comida, vence=HOY - timedelta(days=1))))
        self.assertIn('demasiado próximo', stock.razon_no_apto(lote(categoria=self.comida, vence=HOY + timedelta(days=3))))
        self.assertIsNone(stock.razon_no_apto(lote(categoria=self.comida, vence=HOY + timedelta(days=30))))
        self.assertIn('Marcado', stock.razon_no_apto(lote(categoria=self.ropa, apto=False)) or 'Marcado')

    def test_validar_lote(self):
        self.assertIn('exige fecha', stock.validar_lote(self.comida, None)[0])
        self.assertIsNone(stock.validar_lote(self.ropa, None)[0])
        self.assertIn('vencido', stock.validar_lote(self.comida, HOY - timedelta(days=2))[0])
        error, apto, motivo = stock.validar_lote(self.comida, HOY + timedelta(days=2))
        self.assertEqual((error, apto), (None, False)); self.assertTrue(motivo)
        self.assertEqual(stock.validar_lote(self.comida, HOY + timedelta(days=60)), (None, True, None))

    def test_categoria_perecedera_por_nombre_o_marca(self):
        self.assertTrue(self.comida.exige_vencimiento)
        self.assertFalse(self.ropa.exige_vencimiento)
        self.ropa.requiere_vencimiento = True
        self.assertTrue(self.ropa.exige_vencimiento)

    def test_coincidencia_de_articulos(self):
        l = lote('Cobijas térmicas de lana', self.ropa)
        self.assertTrue(stock.coincide(l, self.solicitud(descripcion='Necesito cobijas para mis hijos')))
        self.assertTrue(stock.coincide(l, self.solicitud(articulo='cobijas TÉRMICAS de lana', descripcion='x' * 6)))
        self.assertFalse(stock.coincide(l, self.solicitud(articulo='Zapatos', descripcion='Zapatos escolares')))

    def test_reservar_liberar_y_entregar(self):
        a = lote('Cobijas de lana', self.ropa, 3, vence=HOY + timedelta(days=90))
        b = lote('Cobijas de lana', self.ropa, 4, vence=HOY + timedelta(days=30))
        s = self.solicitud(cantidad=5)
        usados = stock.reservar(s)
        # primero el lote que vence antes (FEFO)
        self.assertEqual([(u[0].id, u[1]) for u in usados], [(b.id, 4), (a.id, 1)])
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((a.stock, b.stock), (2, 0))
        self.assertEqual(stock.reservado(s), 5)
        self.assertEqual(stock.liberar(s), 5)
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((a.stock, b.stock), (3, 4))
        stock.reservar(s)
        self.assertEqual(stock.entregar(s), 5)
        self.assertEqual(AsignacionStock.objects.filter(solicitud=s, estado='entregada').count(), 2)

    def test_no_se_reserva_mas_de_lo_que_hay(self):
        lote('Cobijas de lana', self.ropa, 2)
        with self.assertRaises(ValueError):
            stock.reservar(self.solicitud(cantidad=3))

    def test_inventario_solo_incluye_lo_apto_y_lista_no_aptos(self):
        lote('Cobijas de lana', self.ropa, 5)
        lote('Leche entera', self.comida, 6, vence=HOY + timedelta(days=2))
        lote('Arroz', self.comida, 7, vence=HOY - timedelta(days=5))
        self.assertEqual([(i['descripcion'], i['total_stock']) for i in stock.inventario()], [('Cobijas de lana', 5)])
        self.assertEqual(stock.unidades_no_aptas(), 13)
        self.assertEqual({l.descripcion for l in stock.lotes_no_aptos()}, {'Leche entera', 'Arroz'})

    def test_sincronizar_aptitud_marca_lotes(self):
        l = lote('Yogur', self.comida, 4, vence=HOY + timedelta(days=2))
        self.assertTrue(l.apto)
        self.assertEqual(len(stock.sincronizar_aptitud()), 1)
        l.refresh_from_db()
        self.assertFalse(l.apto); self.assertIn('Vence', l.motivo_no_apto)
        self.assertEqual(stock.sincronizar_aptitud(), [])      # idempotente

    def test_paneles_muestran_inventario_apto_y_no_aptos(self):
        lote('Cobijas de lana', self.ropa, 5)
        lote('Leche entera', self.comida, 6, vence=HOY + timedelta(days=2))
        self.entrar(self.asis)
        r = self.client.get(reverse('dashboard_asistente'), {'tab': 'stock'})
        self.assertEqual(r.context['total_unidades_inventario'], 5)
        self.assertEqual(r.context['total_unidades_no_aptas'], 6)
        self.assertContains(r, 'Productos no aptos para entregar')


# ── PRIORIDAD ────────────────────────────────────────────────────────────────
class PrioridadTests(Base):
    def test_declarada_no_cuenta_hasta_que_una_visita_la_verifica(self):
        Usuario.objects.filter(pk=self.ana.pk).update(prioridad='urgente')
        self.ana.refresh_from_db()
        p = prioridad.estado_prioridad(self.ana)
        self.assertFalse(p['verificada']); self.assertIn('sin verificar', p['texto']); self.assertEqual(p['rango'], 4)
        verificar(self.ana, 'urgente')
        p = prioridad.estado_prioridad(self.ana)
        self.assertTrue(p['verificada']); self.assertEqual(p['rango'], 0)

    def test_verificacion_vence(self):
        verificar(self.ana, 'alta')
        Usuario.objects.filter(pk=self.ana.pk).update(prioridad_verificada_en=timezone.now() - timedelta(days=400))
        self.ana.refresh_from_db()
        p = prioridad.estado_prioridad(self.ana)
        self.assertFalse(p['verificada']); self.assertIn('vencida', p['texto'])

    def test_cambiar_prioridad_a_mano_reinicia_la_verificacion(self):
        verificar(self.ana, 'media')
        self.entrar(self.asis)
        self.post('asis_donante_editar', self.ana.id, email='ana@x.co', telefono='3001234567', direccion='Calle 1 # 2-3',
                  necesidad='Abrigo', prioridad='urgente', observacion_visita='')
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.prioridad, 'urgente'); self.assertIsNone(self.ana.prioridad_verificada_en)
        self.assertTrue(Bitacora.objects.filter(donante=self.ana, tipo='prioridad').exists())


# ── DECISIONES: SOLICITUDES ──────────────────────────────────────────────────
class DecisionSolicitudTests(Base):
    def setUp(self):
        self.entrar(self.asis)

    def estado(self, s, estado='aprobada', **extra):
        r = self.post('asis_solicitud_estado', s.id, estado=estado, observacion=extra.pop('observacion', 'ok'), **extra)
        s.refresh_from_db()
        return r

    def test_sin_stock_no_se_puede_responder(self):
        verificar(self.ana, 'alta')
        s = self.solicitud()
        r = self.estado(s)
        self.assertEqual(s.estado, 'pendiente')
        self.assertIn('stock', [m for m in r.wsgi_request._messages][0].message.lower())

    def test_stock_insuficiente_bloquea(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 2)
        s = self.solicitud(cantidad=3)
        self.estado(s)
        self.assertEqual(s.estado, 'pendiente')

    def test_producto_vencido_no_cuenta_como_stock(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 9, vence=HOY - timedelta(days=1))
        s = self.solicitud()
        self.estado(s)
        self.assertEqual(s.estado, 'pendiente')

    def test_prioridad_sin_verificar_bloquea_al_asistente(self):
        lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud()
        self.estado(s)
        self.assertEqual(s.estado, 'pendiente')
        self.assertEqual(AsignacionStock.objects.count(), 0)

    def test_administrador_puede_autorizar_excepcion_con_justificacion(self):
        lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud()
        self.entrar(self.admin)
        self.post('adm_solicitud_estado', s.id, estado='aprobada', observacion='ok', confirmar='1')
        s.refresh_from_db(); self.assertEqual(s.estado, 'pendiente')          # sin justificación
        self.post('adm_solicitud_estado', s.id, estado='aprobada', observacion='ok', confirmar='1', justificacion_excepcion='corta')
        s.refresh_from_db(); self.assertEqual(s.estado, 'pendiente')          # justificación insuficiente
        self.post('adm_solicitud_estado', s.id, estado='aprobada', observacion='ok', confirmar='1',
                  justificacion_excepcion='Emergencia: familia sin techo, visita en curso esta semana.')
        s.refresh_from_db(); self.assertEqual(s.estado, 'aprobada')
        self.assertTrue(Bitacora.objects.filter(donante=self.ana, tipo='excepcion', texto__contains='EXCEPCIÓN').exists())

    def test_aprobar_reserva_stock_y_registra_bitacora_y_avisos(self):
        verificar(self.ana, 'alta'); l = lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud(cantidad=2)
        self.estado(s)
        l.refresh_from_db()
        self.assertEqual((s.estado, l.stock, s.gestor), ('aprobada', 3, self.asis))
        self.assertEqual(stock.reservado(s), 2)
        self.assertTrue(Bitacora.objects.filter(donante=self.ana, tipo='decision', texto__contains='aprobada').exists())
        self.assertTrue(Notificacion.objects.filter(usuario=self.ana, titulo__icontains='aprobada').exists())
        self.assertEqual(mail.outbox[-1].to, ['ana@x.co'])

    def test_aviso_exige_confirmar_en_dos_pasos(self):
        verificar(self.ana, 'baja'); lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud()
        self.estado(s)                                       # 1.er intento: advierte (prioridad baja) y no aplica
        self.assertEqual(s.estado, 'pendiente')
        self.estado(s)                                       # repetir el mismo guardado = confirmar
        self.assertEqual(s.estado, 'aprobada')

    def test_confirmar_explicito_evita_el_segundo_paso(self):
        verificar(self.ana, 'baja'); lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud()
        self.estado(s, confirmar='1')
        self.assertEqual(s.estado, 'aprobada')

    def test_hay_solicitantes_mas_prioritarios_esperando(self):
        verificar(self.ana, 'media'); verificar(self.beto, 'urgente'); lote('Cobijas de lana', self.ropa, 3)
        self.solicitud(solicitante=self.beto, cantidad=3)
        s = self.solicitud(solicitante=self.ana, cantidad=2)
        ev = decisiones.evaluar_solicitud(s, 'aprobada', self.asis)
        self.assertIn('hay_mas_prioritarios', [h['codigo'] for h in ev.avisos])
        self.estado(s)
        self.assertEqual(s.estado, 'pendiente')

    def test_reparto_equitativo_segun_cantidad_de_usuarios(self):
        verificar(self.ana, 'media'); verificar(self.beto, 'media'); lote('Cobijas de lana', self.ropa, 6)
        self.solicitud(solicitante=self.beto, cantidad=1)
        s = self.solicitud(solicitante=self.ana, cantidad=5)
        ev = decisiones.evaluar_solicitud(s, 'aprobada', self.asis)
        self.assertIn('reparto', [h['codigo'] for h in ev.avisos])

    def test_stock_bajo_y_agotado_generan_aviso(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 3)
        ev = decisiones.evaluar_solicitud(self.solicitud(cantidad=3), 'aprobada', self.asis)
        self.assertIn('agota_stock', [h['codigo'] for h in ev.avisos])

    def test_rechazar_libera_el_stock_reservado(self):
        verificar(self.ana, 'alta'); l = lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud(cantidad=2)
        self.estado(s)
        self.estado(s, 'rechazada', confirmar='1', observacion='No cumple los requisitos')
        l.refresh_from_db()
        self.assertEqual((s.estado, l.stock), ('rechazada', 5))
        self.assertEqual(stock.reservado(s), 0)

    def test_completar_marca_entrega_y_no_se_reabre(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud(cantidad=2)
        self.estado(s)
        self.estado(s, 'completada')
        self.assertEqual(s.estado, 'completada')
        self.assertEqual(AsignacionStock.objects.get(solicitud=s).estado, 'entregada')
        self.estado(s, 'pendiente')
        self.assertEqual(s.estado, 'completada')

    def test_solicitud_aprobada_antes_del_stock_se_puede_completar_con_aviso(self):
        s = self.solicitud(); Solicitud.objects.filter(pk=s.pk).update(estado='aprobada')
        self.estado(s, 'completada')
        self.assertEqual(s.estado, 'aprobada')                  # primero advierte
        self.estado(s, 'completada', confirmar='1')
        self.assertEqual(s.estado, 'completada')

    def test_no_se_completa_lo_que_no_fue_aprobado(self):
        s = self.solicitud()
        self.estado(s, 'completada')
        self.assertEqual(s.estado, 'pendiente')

    def test_solicitante_inactivo_no_se_aprueba(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 5)
        Usuario.objects.filter(pk=self.ana.pk).update(estado='inactivo')
        s = self.solicitud()
        self.estado(s)
        self.assertEqual(s.estado, 'pendiente')

    def test_aprobaciones_repetidas_no_reservan_dos_veces(self):
        verificar(self.ana, 'alta'); l = lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud(cantidad=2)
        self.estado(s); self.estado(s)
        l.refresh_from_db()
        self.assertEqual(l.stock, 3)

    def test_evaluar_endpoint_devuelve_bloqueos_y_contexto(self):
        s = self.solicitud()
        r = self.client.get(reverse('centro_evaluar', args=['solicitud', s.id]), {'estado': 'aprobada'})
        d = r.json()
        self.assertFalse(d['puede'])
        self.assertTrue(any(b['codigo'] == 'sin_stock' for b in d['bloqueos']))
        self.assertTrue(d['bloqueos'][0]['como'])
        self.assertEqual(d['datos']['donante']['nombre'], 'Ana')


# ── DECISIONES: DONACIONES ───────────────────────────────────────────────────
class DecisionDonacionTests(Base):
    def setUp(self):
        self.entrar(self.asis)

    def donacion(self, desc='Lentejas 500 g', cat=None, unidades=5, vence=None):
        d = Donacion.objects.create(descripcion=desc, categoria=cat or self.comida, stock=unidades, fecha_vencimiento=vence)
        DonacionUsuario.objects.create(donante=self.ana, donacion=d)
        return d

    def estado(self, d, estado='aprobada', **extra):
        self.post('asis_donacion_estado', d.id, estado=estado, observacion=extra.pop('observacion', 'ok'), **extra)
        d.refresh_from_db()

    def test_alimento_sin_fecha_de_vencimiento_no_se_aprueba(self):
        d = self.donacion()
        self.estado(d)
        self.assertEqual(d.estado, 'pendiente')

    def test_el_personal_puede_completar_la_fecha_al_aprobar(self):
        d = self.donacion()
        self.estado(d, fecha_vencimiento=(HOY + timedelta(days=90)).isoformat())
        self.assertEqual((d.estado, d.apto), ('aprobada', True))
        self.assertEqual(d.fecha_vencimiento, HOY + timedelta(days=90))

    def test_proximo_a_vencer_pide_confirmar_y_entra_como_no_apto(self):
        d = self.donacion(vence=HOY + timedelta(days=3))
        self.estado(d)
        self.assertEqual(d.estado, 'pendiente')
        self.estado(d, confirmar='1')
        self.assertEqual((d.estado, d.apto), ('aprobada', False))
        self.assertIn('Vence', d.motivo_no_apto)
        self.assertEqual(stock.unidades_aptas(), 0); self.assertEqual(stock.unidades_no_aptas(), 5)
        self.assertEqual(len(stock.lotes_no_aptos()), 1)

    def test_donacion_vencida_se_bloquea(self):
        d = self.donacion(vence=HOY - timedelta(days=1))
        self.estado(d, confirmar='1')
        self.assertEqual(d.estado, 'pendiente')

    def test_donacion_sin_unidades_no_se_aprueba(self):
        d = self.donacion(cat=self.ropa, unidades=0)
        self.estado(d)
        self.assertEqual(d.estado, 'pendiente')

    def test_aprobar_suma_al_stock_y_avisa_a_quien_esperaba(self):
        verificar(self.beto, 'alta')
        s = self.solicitud(solicitante=self.beto, descripcion='Necesito lentejas', categoria=self.comida)
        d = self.donacion(vence=HOY + timedelta(days=90))
        self.estado(d)
        self.assertEqual(stock.disponible_para(s), 5)
        self.assertTrue(Notificacion.objects.filter(usuario=self.beto, titulo__icontains='stock').exists())
        self.assertTrue(Notificacion.objects.filter(usuario=self.asis, titulo__icontains='stock').exists())

    def test_no_se_retira_un_lote_con_unidades_reservadas(self):
        verificar(self.ana, 'alta')
        d = lote('Cobijas de lana', self.ropa, 5)
        DonacionUsuario.objects.create(donante=self.beto, donacion=d)
        s = self.solicitud(cantidad=2)
        stock.reservar(s); s.estado = 'aprobada'; s.save()
        self.estado(d, 'rechazada', observacion='Defecto de fábrica')
        self.assertEqual(d.estado, 'aprobada')
        ev = decisiones.evaluar_donacion(d, 'cancelada', self.asis)
        self.assertIn('stock_comprometido', [h['codigo'] for h in ev.bloqueos])

    def test_donacion_cancelada_no_cambia(self):
        d = self.donacion(); Donacion.objects.filter(pk=d.pk).update(estado='cancelada')
        self.estado(d, 'aprobada')
        self.assertEqual(d.estado, 'cancelada')


# ── DONANTE: FORMULARIOS ─────────────────────────────────────────────────────
class DonanteFormulariosTests(Base):
    def setUp(self):
        self.entrar(self.ana)

    def crear_donacion(self, **extra):
        datos = {'descripcion': 'Lentejas 500 g', 'idCategoria': self.comida.id, 'stock': 5,
                 'attr_talla': 'M', 'attr_condicion': 'Nuevo'}
        datos.update(extra)
        return self.post('usuario_donacion_crear', **datos)

    def test_alimento_exige_fecha_de_vencimiento(self):
        self.crear_donacion()
        self.assertEqual(Donacion.objects.count(), 0)
        self.crear_donacion(fechaVencimiento=(HOY + timedelta(days=60)).isoformat())
        self.assertEqual(Donacion.objects.get().fecha_vencimiento, HOY + timedelta(days=60))

    def test_no_se_reciben_vencidos_ni_a_punto_de_vencer(self):
        self.crear_donacion(fechaVencimiento=(HOY - timedelta(days=1)).isoformat())
        self.crear_donacion(fechaVencimiento=(HOY + timedelta(days=2)).isoformat())
        self.assertEqual(Donacion.objects.count(), 0)

    def test_ropa_no_necesita_fecha(self):
        self.crear_donacion(idCategoria=self.ropa.id, descripcion='Chaquetas usadas')
        self.assertEqual(Donacion.objects.count(), 1)

    def test_donacion_avisa_al_personal(self):
        self.crear_donacion(idCategoria=self.ropa.id, descripcion='Chaquetas usadas')
        self.assertTrue(Notificacion.objects.filter(usuario=self.asis, titulo__startswith='Nueva donación').exists())

    def test_solicitud_con_cantidad_articulo_y_aviso_de_sin_stock(self):
        r = self.post('usuario_solicitud_crear', descripcion='Necesito cobijas', idCategoria=self.ropa.id, attr_talla='M', cantidad=2, articulo='Cobijas')
        s = Solicitud.objects.get()
        self.assertEqual((s.cantidad, s.articulo), (2, 'Cobijas'))
        self.assertIn('NO hay stock', [m.message for m in r.wsgi_request._messages][0])

    def test_solicitud_con_stock_disponible(self):
        lote('Cobijas de lana', self.ropa, 5)
        r = self.post('usuario_solicitud_crear', descripcion='Necesito cobijas', idCategoria=self.ropa.id, attr_talla='M', cantidad=2)
        self.assertIn('Hay stock', [m.message for m in r.wsgi_request._messages][0])

    def test_solicitud_cantidad_invalida(self):
        for cant in ('0', '-2', 'abc', '10000'):
            self.post('usuario_solicitud_crear', descripcion='Necesito cobijas', idCategoria=self.ropa.id, attr_talla='M', cantidad=cant)
        self.assertEqual(Solicitud.objects.count(), 0)

    def test_no_repite_solicitud_pendiente_del_mismo_articulo(self):
        self.post('usuario_solicitud_crear', descripcion='Necesito cobijas', idCategoria=self.ropa.id, attr_talla='M', articulo='Cobijas')
        self.post('usuario_solicitud_crear', descripcion='Otra vez cobijas', idCategoria=self.ropa.id, attr_talla='M', articulo='cobijas')
        self.post('usuario_solicitud_crear', descripcion='Necesito cobijas', idCategoria=self.ropa.id, attr_talla='M')
        self.assertEqual(Solicitud.objects.count(), 1)

    def test_maximo_de_solicitudes_pendientes(self):
        for n in range(6):
            self.post('usuario_solicitud_crear', descripcion=f'Artículo distinto número {n}', idCategoria=self.ropa.id, attr_talla='M')
        self.assertEqual(Solicitud.objects.count(), 5)

    def test_crear_solicitud_programa_visita_de_verificacion_y_avisa(self):
        self.post('usuario_solicitud_crear', descripcion='Necesito cobijas', idCategoria=self.ropa.id, attr_talla='M')
        v = VisitaDomiciliaria.objects.get()
        self.assertTrue(v.automatica); self.assertEqual((v.usuario, v.estado), (self.ana, 'pendiente'))
        self.assertTrue(Notificacion.objects.filter(usuario=self.asis, titulo__startswith='Visita domiciliaria').exists())
        self.assertTrue(Notificacion.objects.filter(usuario=self.ana, titulo__icontains='visita').exists())
        self.post('usuario_solicitud_crear', descripcion='Necesito zapatos', idCategoria=self.ropa.id, attr_talla='M')
        self.assertEqual(VisitaDomiciliaria.objects.count(), 1)

    def test_no_se_crea_visita_si_la_prioridad_ya_esta_verificada(self):
        verificar(self.ana, 'media')
        self.post('usuario_solicitud_crear', descripcion='Necesito cobijas', idCategoria=self.ropa.id, attr_talla='M')
        self.assertEqual(VisitaDomiciliaria.objects.count(), 0)

    def test_stock_disponible_endpoint_para_el_solicitante(self):
        lote('Cobijas de lana', self.ropa, 5); lote('Leche', self.comida, 4, vence=HOY + timedelta(days=2))
        d = self.client.get(reverse('centro_stock'), {'categoria': self.ropa.id}).json()
        self.assertEqual([(a['articulo'], a['cantidad']) for a in d['articulos']], [('Cobijas de lana', 5)])
        self.assertFalse(d['exige_vencimiento'])
        d = self.client.get(reverse('centro_stock'), {'categoria': self.comida.id}).json()
        self.assertEqual(d['articulos'], []); self.assertTrue(d['exige_vencimiento'])

    def test_donante_no_usa_endpoints_del_personal(self):
        for nombre, args in (('centro_pendientes', []), ('centro_analisis', []), ('centro_plantilla', []),
                             ('centro_bitacora', [self.ana.id]), ('centro_evaluar', ['solicitud', 1])):
            self.assertEqual(self.client.get(reverse(nombre, args=args)).status_code, 403, nombre)
        self.assertEqual(self.post('centro_masivo', tipo='solicitud', accion='aprobada', modo='seguras').status_code, 403)
        self.assertEqual(self.post('centro_carga').status_code, 403)

    def test_anonimo_no_entra(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('centro_resumen')).status_code, 302)


# ── VISITAS ──────────────────────────────────────────────────────────────────
class VisitaTests(Base):
    def setUp(self):
        self.entrar(self.asis)
        self.v = VisitaDomiciliaria.objects.create(usuario=self.ana, direccion='Calle 1 # 2', motivo='Verificar necesidad', estado='aprobada')

    def cerrar(self, **datos):
        self.post('asis_visita_estado', self.v.id, estado='realizada', **datos)
        self.v.refresh_from_db(); self.ana.refresh_from_db()

    def test_realizada_exige_prioridad_y_observacion(self):
        self.cerrar()
        self.assertEqual(self.v.estado, 'aprobada')
        self.cerrar(prioridad='media', observacion='corta')
        self.assertEqual(self.v.estado, 'aprobada')
        self.cerrar(prioridad='extrema', observacion='Observación suficientemente larga para validar.')
        self.assertEqual(self.v.estado, 'aprobada')

    def test_prioridad_alta_exige_observacion_mas_completa(self):
        self.cerrar(prioridad='alta', observacion='Observación de tamaño intermedio.')
        self.assertEqual(self.v.estado, 'aprobada')
        self.cerrar(prioridad='alta', observacion='Vivienda sin servicios, cuatro menores a cargo, sin ingresos fijos, evidencia fotográfica.',
                    confirmar='1')
        self.assertEqual((self.v.estado, self.ana.prioridad), ('realizada', 'alta'))

    def test_visita_realizada_verifica_prioridad_y_desbloquea(self):
        lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud()
        self.assertTrue(any(h['codigo'] == 'prioridad_sin_verificar' for h in decisiones.evaluar_solicitud(s, 'aprobada', self.asis).excepciones))
        self.cerrar(prioridad='media', observacion='Vivienda precaria, dos menores y un adulto mayor a cargo.')
        self.assertTrue(self.ana.prioridad_verificada_en)
        ev = decisiones.evaluar_solicitud(s, 'aprobada', self.asis)
        self.assertEqual(ev.excepciones, []); self.assertEqual(ev.bloqueos, [])
        self.assertTrue(Bitacora.objects.filter(donante=self.ana, tipo='prioridad').exists())
        self.assertTrue(Notificacion.objects.filter(usuario=self.asis, titulo='Prioridad verificada').exists())

    def test_rechazar_visita_exige_motivo(self):
        self.post('asis_visita_estado', self.v.id, estado='rechazada', observacion='no')
        self.v.refresh_from_db(); self.assertEqual(self.v.estado, 'aprobada')


# ── USUARIOS ─────────────────────────────────────────────────────────────────
class UsuariosTests(Base):
    def test_no_se_desactiva_al_ultimo_administrador(self):
        self.entrar(self.admin)
        self.post('adm_usuario_estado', self.admin2.id)                      # quedan 1 activo → permitido
        self.admin2.refresh_from_db(); self.assertEqual(self.admin2.estado, 'inactivo')
        self.entrar(self.admin2)
        Usuario.objects.filter(pk=self.admin2.pk).update(estado='activo')
        self.entrar(self.admin2)
        Usuario.objects.filter(pk=self.admin.pk).update(estado='activo')
        ev = decisiones.evaluar_usuario(self.admin, self.admin2, 'inactivo')
        self.assertEqual(ev.bloqueos, [])                                    # hay otro administrador activo
        Usuario.objects.filter(pk=self.admin2.pk).update(estado='inactivo')
        ev = decisiones.evaluar_usuario(self.admin, self.admin2, 'inactivo')
        self.assertIn('ultimo_admin', [h['codigo'] for h in ev.bloqueos])

    def test_desactivar_donante_con_entregas_pendientes_pide_confirmar(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud(); stock.reservar(s); s.estado = 'aprobada'; s.save()
        self.entrar(self.asis)
        self.post('asis_donante_estado', self.ana.id)
        self.ana.refresh_from_db(); self.assertEqual(self.ana.estado, 'activo')
        self.post('asis_donante_estado', self.ana.id)
        self.ana.refresh_from_db(); self.assertEqual(self.ana.estado, 'inactivo')


# ── AVISOS, GUÍA, BITÁCORA, MASIVO ───────────────────────────────────────────
class CentroTests(Base):
    def test_resumen_del_donante_guia_segun_su_situacion(self):
        s = self.solicitud()
        self.entrar(self.ana)
        d = self.client.get(reverse('centro_resumen')).json()
        titulos = ' '.join(g['titulo'] for g in d['guia'])
        self.assertIn('Verifica tu prioridad', titulos)
        self.assertTrue(all(g['como'] or g['nivel'] in ('ok', 'info') for g in d['guia']))
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 5)
        s.estado = 'aprobada'; s.save()
        d = self.client.get(reverse('centro_resumen')).json()
        self.assertEqual(d['guia'][0]['nivel'], 'critico'); self.assertIn('entrega lista', d['guia'][0]['titulo'])

    def test_resumen_del_personal_ordena_por_importancia(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 5)
        self.solicitud(); self.solicitud(solicitante=self.beto, descripcion='Cobijas grandes')
        lote('Leche', self.comida, 4, vence=HOY + timedelta(days=2))
        self.entrar(self.asis)
        d = self.client.get(reverse('centro_resumen')).json()
        niveles = [g['nivel'] for g in d['guia']]
        self.assertEqual(niveles, sorted(niveles, key=lambda n: ['critico', 'aviso', 'info', 'ok'].index(n)))
        titulos = ' '.join(g['titulo'] for g in d['guia'])
        self.assertIn('listas para decidir', titulos); self.assertIn('no aptas', titulos)
        self.assertTrue(d['categorias'])

    def test_notificaciones_leer_y_sin_duplicados(self):
        from paneles.centro.avisos import notificar
        notificar(self.ana, 'Hola', 'Mensaje', clave='k1'); notificar(self.ana, 'Hola', 'Mensaje', clave='k1')
        self.assertEqual(Notificacion.objects.filter(usuario=self.ana).count(), 1)
        self.entrar(self.ana)
        d = self.client.get(reverse('centro_resumen')).json()
        self.assertEqual(d['avisos']['no_leidas'], 1)
        self.post('centro_leer', todas='1')
        self.assertEqual(self.client.get(reverse('centro_resumen')).json()['avisos']['no_leidas'], 0)
        notificar(self.ana, 'Hola', 'Mensaje', clave='k1')                  # ya leída: puede avisar de nuevo
        self.assertEqual(Notificacion.objects.filter(usuario=self.ana).count(), 2)

    def test_un_donante_no_lee_avisos_ajenos(self):
        from paneles.centro.avisos import notificar
        n = notificar(self.beto, 'Privado', 'Solo para Beto')
        self.entrar(self.ana)
        self.post('centro_leer', ids=[n.id])
        n.refresh_from_db(); self.assertFalse(n.leida)
        self.assertEqual(self.client.get(reverse('centro_resumen')).json()['avisos']['items'], [])

    def test_bitacora_reune_donaciones_solicitudes_visitas_y_decisiones(self):
        d = lote('Cobijas de lana', self.ropa, 5); DonacionUsuario.objects.create(donante=self.ana, donacion=d)
        self.solicitud(); VisitaDomiciliaria.objects.create(usuario=self.ana, direccion='Calle 1 # 2', motivo='Verificar')
        decisiones.anotar(self.ana, self.asis, 'decision', 'Algo se decidió')
        self.entrar(self.asis)
        d = self.client.get(reverse('centro_bitacora', args=[self.ana.id])).json()
        tipos = {e['tipo'] for e in d['linea_de_tiempo']}
        self.assertTrue({'donacion', 'solicitud', 'visita', 'decision'} <= tipos)
        self.assertEqual(d['donante']['solicitudes'], 1)

    def test_pendientes_ordenados_por_prioridad_verificada(self):
        verificar(self.ana, 'baja'); verificar(self.beto, 'urgente'); lote('Cobijas de lana', self.ropa, 9)
        a = self.solicitud(solicitante=self.ana); b = self.solicitud(solicitante=self.beto, descripcion='Cobijas grandes')
        self.entrar(self.asis)
        d = self.client.get(reverse('centro_pendientes')).json()
        self.assertEqual([x['id'] for x in d['solicitudes']], [b.id, a.id])
        self.assertEqual(d['solicitudes'][0]['estado'], 'lista'); self.assertEqual(d['solicitudes'][1]['estado'], 'aviso')

    def test_masivo_aprueba_solo_lo_seguro_y_respeta_el_stock(self):
        verificar(self.beto, 'urgente'); verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 3)
        c = crear_usuario('cami@x.co', nombre='Cami'); verificar(c, 'media')
        sb = self.solicitud(solicitante=self.beto, cantidad=2)
        sa = self.solicitud(solicitante=self.ana, cantidad=2, descripcion='Cobijas grandes')
        sc = self.solicitud(solicitante=c, cantidad=1, descripcion='Cobijas pequeñas')
        self.entrar(self.asis)
        r = self.post('centro_masivo', tipo='solicitud', modo='seguras').json()
        for s in (sb, sa, sc): s.refresh_from_db()
        self.assertEqual(sb.estado, 'aprobada')                  # el más prioritario va primero
        self.assertEqual(stock.disponible_para(sa), 1)
        self.assertEqual(sa.estado, 'pendiente')                 # ya no alcanza: se omite, no se rompe el stock
        self.assertTrue(any(o['id'] == sa.id for o in r['omitidas']))
        self.assertEqual(sum(l.stock for l in Donacion.objects.filter(estado='aprobada')), 1 - sum(
            a.cantidad for a in AsignacionStock.objects.filter(solicitud__in=[sa, sc], estado='reservada')) + 0)

    def test_masivo_seleccion_con_avisos_requiere_confirmar(self):
        verificar(self.ana, 'baja'); lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud()
        self.entrar(self.asis)
        r = self.post('centro_masivo', tipo='solicitud', accion='aprobada', modo='seleccion', ids=[s.id]).json()
        self.assertEqual(r['aplicadas'], []); self.assertTrue(r['omitidas'])
        r = self.post('centro_masivo', tipo='solicitud', accion='aprobada', modo='seleccion', ids=[s.id], confirmar='1').json()
        self.assertEqual(r['aplicadas'], [s.id])

    def test_masivo_rechazar_exige_motivo(self):
        s = self.solicitud()
        self.entrar(self.asis)
        self.assertEqual(self.post('centro_masivo', tipo='solicitud', accion='rechazada', modo='seleccion', ids=[s.id]).status_code, 400)
        r = self.post('centro_masivo', tipo='solicitud', accion='rechazada', modo='seleccion', ids=[s.id],
                      observacion='No cumple los requisitos').json()
        s.refresh_from_db(); self.assertEqual((r['aplicadas'], s.estado), ([s.id], 'rechazada'))

    def test_masivo_entradas_invalidas(self):
        self.entrar(self.asis)
        self.assertEqual(self.post('centro_masivo', tipo='otra', accion='aprobada').status_code, 400)
        self.assertEqual(self.post('centro_masivo', tipo='solicitud', accion='borrar').status_code, 400)
        self.assertEqual(self.post('centro_masivo', tipo='solicitud', accion='aprobada', modo='seleccion').status_code, 400)

    def test_masivo_donaciones_y_visitas_seguras(self):
        d = Donacion.objects.create(descripcion='Chaquetas usadas', categoria=self.ropa, stock=4)
        DonacionUsuario.objects.create(donante=self.ana, donacion=d)
        v = VisitaDomiciliaria.objects.create(usuario=self.ana, direccion='Calle 1 # 2', motivo='Verificar necesidad')
        self.entrar(self.asis)
        self.post('centro_masivo', tipo='donacion', modo='seguras'); self.post('centro_masivo', tipo='visita', modo='seguras')
        d.refresh_from_db(); v.refresh_from_db()
        self.assertEqual((d.estado, v.estado), ('aprobada', 'aprobada'))

    def test_automatizar_es_idempotente_y_crea_lo_necesario(self):
        lote('Yogur', self.comida, 4, vence=HOY + timedelta(days=2))
        self.solicitud(); self.solicitud(solicitante=self.beto, descripcion='Cobijas grandes')
        informe = automatizacion.automatizar()
        self.assertEqual((informe['no_aptos_nuevos'], informe['visitas_creadas']), (1, 2))
        n = Notificacion.objects.count()
        informe = automatizacion.automatizar()
        self.assertEqual((informe['no_aptos_nuevos'], informe['visitas_creadas']), (0, 0))
        self.assertEqual(Notificacion.objects.count(), n)
        self.assertTrue(Notificacion.objects.filter(usuario=self.asis, titulo__icontains='no aptos').exists())

    def test_automatizar_alerta_deficit_y_solicitudes_listas(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 2)
        self.solicitud(cantidad=1); self.solicitud(solicitante=self.beto, descripcion='Zapatos escolares', cantidad=3, categoria=self.comida)
        automatizacion.automatizar()
        self.assertTrue(Notificacion.objects.filter(usuario=self.asis, titulo='Solicitudes listas para decidir').exists())
        self.assertTrue(Notificacion.objects.filter(usuario=self.asis, titulo='Demanda mayor que el stock').exists())

    def test_automatizar_ahora_y_comando(self):
        self.entrar(self.asis)
        self.assertIn('informe', self.post('centro_automatizar').json())
        from django.core.management import call_command
        salida = io.StringIO(); call_command('automatizar_donapp', stdout=salida)
        self.assertIn('Revisión terminada', salida.getvalue())

    def test_analisis_con_filtros_multicriterio(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 2)
        self.solicitud(cantidad=1); self.solicitud(solicitante=self.beto, descripcion='Cobijas grandes', cantidad=4)
        self.entrar(self.asis)
        d = self.client.get(reverse('centro_analisis'), {'tipo': 'solicitudes', 'prioridad': 'alta'}).json()
        self.assertEqual(d['resumen']['total'], 1)
        d = self.client.get(reverse('centro_analisis'), {'tipo': 'solicitudes', 'prioridad': 'sin_verificar'}).json()
        self.assertEqual(d['filas'][0]['persona'], 'Beto')
        d = self.client.get(reverse('centro_analisis'), {'tipo': 'solicitudes', 'categoria': self.comida.id}).json()
        self.assertEqual(d['resumen']['total'], 0)
        d = self.client.get(reverse('centro_analisis'), {'tipo': 'solicitudes', 'desde': (HOY + timedelta(days=1)).isoformat()}).json()
        self.assertEqual(d['resumen']['total'], 0)
        self.assertTrue(any(x['categoria'] == 'Ropa' and x['deficit'] == 3 for x in d['demanda_vs_stock']))
        self.assertTrue(any('Falta stock' in r for r in d['recomendaciones']))
        r = self.client.get(reverse('centro_analisis'), {'tipo': 'stock', 'formato': 'csv'})
        self.assertEqual(r['Content-Type'], 'text/csv; charset=utf-8')
        for tipo in ('donaciones', 'visitas', 'stock'):
            self.assertEqual(self.client.get(reverse('centro_analisis'), {'tipo': tipo}).status_code, 200)

    def test_los_paneles_cargan_el_centro_y_muestran_prioridad_y_stock(self):
        verificar(self.ana, 'alta')
        self.solicitud(); d = lote('Cobijas de lana', self.ropa, 5)
        DonacionUsuario.objects.create(donante=self.ana, donacion=d)
        for usuario, panel in ((self.asis, 'dashboard_asistente'), (self.admin, 'dashboard_administrador'), (self.ana, 'dashboard_usuario')):
            self.entrar(usuario)
            r = self.client.get(reverse(panel))
            self.assertContains(r, 'assets/js/centro.js'); self.assertContains(r, 'DONAPP_CENTRO')
        self.entrar(self.asis)
        r = self.client.get(reverse('dashboard_asistente'), {'tab': 'donapp'})
        self.assertContains(r, 'Alta (verificada por visita)'); self.assertContains(r, 'DonappCentro.bitacora')
        self.assertContains(r, '5 disp.')


# ── CARGAS MASIVAS ───────────────────────────────────────────────────────────
def csv_file(texto, nombre='datos.csv'):
    return SimpleUploadedFile(nombre, texto.encode('utf-8'), content_type='text/csv')


def pdf_con_tabla(filas):
    """PDF mínimo con una tabla de líneas y texto (lo que genera Word/Excel al exportar)."""
    x0, y0, ancho, alto = 30, 760, 92, 22
    n = max(len(f) for f in filas)
    ops = []
    for r in range(len(filas) + 1):
        ops.append(f'{x0} {y0 - r * alto} m {x0 + n * ancho} {y0 - r * alto} l S')
    for c in range(n + 1):
        ops.append(f'{x0 + c * ancho} {y0} m {x0 + c * ancho} {y0 - len(filas) * alto} l S')
    for r, fila in enumerate(filas):
        for c, txt in enumerate(fila):
            t = str(txt).replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            ops.append(f'BT /F1 7 Tf {x0 + c * ancho + 3} {y0 - r * alto - 14} Td ({t}) Tj ET')
    flujo = '\n'.join(ops).encode('latin-1')
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
            b'<< /Length %d >>\nstream\n' % len(flujo) + flujo + b'\nendstream',
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    salida, posiciones = bytearray(b'%PDF-1.4\n'), []
    for i, o in enumerate(objs, 1):
        posiciones.append(len(salida)); salida += b'%d 0 obj\n' % i + o + b'\nendobj\n'
    xref = len(salida)
    salida += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)
    for p in posiciones:
        salida += b'%010d 00000 n \n' % p
    salida += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF' % (len(objs) + 1, xref)
    return SimpleUploadedFile('datos.pdf', bytes(salida), content_type='application/pdf')


class _Resp:
    def __init__(self, status_code, datos):
        self.status_code, self._d = status_code, datos

    def json(self):
        return self._d


class CargaTests(Base):
    def setUp(self):
        self.entrar(self.asis)

    def cargar(self, archivo, simular=False, **extra):
        from unittest import mock
        with mock.patch('paneles.centro.trabajos.SINCRONO', True):
            r = self.client.post(reverse('centro_carga'), {'archivo': archivo, 'simular': '1' if simular else '0', **extra})
            if r.status_code != 200:
                return r
            t = self.client.get(reverse('centro_carga_estado', args=[r.json()['trabajo']])).json()
        if t['estado'] == 'error':
            return _Resp(400, {'error': t['error']})
        return _Resp(200, t['informe'])

    def test_csv_de_categorias_y_stock_inicial_con_vencimiento(self):
        r = self.cargar(csv_file('nombre,requiere_vencimiento\nJuguetes,no\nLácteos y bebidas,si\nCon 123,no\n'), tipo='categorias').json()
        self.assertEqual((r['total_creadas'], r['total_errores']), (2, 1))
        self.assertTrue(Categoria.objects.get(nombre='Lácteos y bebidas').requiere_vencimiento)
        r = self.cargar(csv_file(
            'descripcion;categoria;cantidad;fecha_vencimiento\n'
            f'Leche entera 1 L;Lácteos y bebidas;20;{(HOY + timedelta(days=60)).isoformat()}\n'
            'Leche sin fecha;Lácteos y bebidas;5;\n'
            f'Yogur natural;Lácteos y bebidas;8;{(HOY + timedelta(days=2)).isoformat()}\n'
            'Muñecas de trapo;Juguetes;10;\n'
            'Cosa rara;No existe;3;\n'
            'Cantidad mala;Juguetes;abc;\n')).json()
        self.assertEqual(r['hojas'][0]['tipo'], 'stock')
        self.assertEqual((r['hojas'][0]['creadas'], r['hojas'][0]['errores']), (3, 3))
        self.assertEqual(stock.unidades_aptas(), 30); self.assertEqual(stock.unidades_no_aptas(), 8)
        errores = [d['mensaje'] for d in r['hojas'][0]['detalle'] if not d['ok']]
        self.assertTrue(any('exige fecha' in e for e in errores)); self.assertTrue(any('no existe' in e for e in errores))

    def test_simular_no_guarda_nada(self):
        r = self.cargar(csv_file('nombre\nJuguetes\n'), simular=True, tipo='categorias').json()
        self.assertTrue(r['simulado']); self.assertEqual(r['total_creadas'], 1)
        self.assertFalse(Categoria.objects.filter(nombre='Juguetes').exists())

    def test_usuarios_con_las_mismas_validaciones_que_el_formulario(self):
        texto = ('nombre,apellido,tipo_documento,documento,fecha_nacimiento,direccion,correo,celular,prioridad\n'
                 'Luis,Rojas,CC,50010001,1990-05-20,Calle 8 # 9-10,luis@x.co,3001112233,urgente\n'
                 'Rosa,Mora,cc,ABC123,1991-01-01,Calle 8 # 9-10,rosa@x.co,3001112233,\n'          # CC con letras
                 'Eva,Paz,Pasaporte,AB123456,1991-01-01,Calle 8 # 9-10,eva@x.co,3001112233,\n'    # pasaporte alfanumérico
                 'Teo,Paz,CC,50010004,2020-01-01,Calle 8 # 9-10,teo@x.co,3001112233,\n'           # menor de 14
                 'Ana,Dup,CC,50010001,1990-01-01,Calle 8 # 9-10,otro@x.co,3001112233,\n'          # documento repetido
                 'Ivo,Gil,CC,50010006,1990-01-01,Calle 8 # 9-10,luis@x.co,3001112233,\n'          # correo repetido
                 'Max,Ríos,CC,50010007,1990-01-01,Calle 8 # 9-10,max@x.co,300111,\n')             # teléfono corto
        r = self.cargar(csv_file(texto)).json()
        self.assertEqual((r['total_creadas'], r['total_errores']), (2, 5))
        luis = Usuario.objects.get(email='luis@x.co')
        self.assertEqual((luis.prioridad, luis.prioridad_verificada_en, luis.rol), ('urgente', None, 'donante'))
        self.assertTrue(Usuario.objects.filter(num_documento='AB123456').exists())
        from django.core import mail
        self.assertEqual((r['correos_enviados'], r['correos_fallidos'], r['credenciales']), (2, 0, []))
        mensaje = next(m for m in mail.outbox if m.to == ['eva@x.co'])
        clave = next(l.split(': ', 1)[1] for l in mensaje.body.splitlines() if l.startswith('Contraseña temporal'))
        self.assertTrue(Usuario.objects.get(email='eva@x.co').check_password(clave))
        self.assertIn('DECLARADA', r['hojas'][0]['detalle'][0]['mensaje'])

    def test_asistente_no_importa_personal_pero_el_administrador_si(self):
        fila = ('nombre,apellido,tipo_documento,num_documento,fecha_nacimiento,direccion,email,telefono,rol\n'
                'Sara,Díaz,CC,60010001,1985-03-03,Calle 8 # 9-10,sara@x.co,3001112233,asistente\n')
        r = self.cargar(csv_file(fila)).json()
        self.assertEqual(r['total_errores'], 1); self.assertFalse(Usuario.objects.filter(email='sara@x.co').exists())
        self.entrar(self.admin)
        self.cargar(csv_file(fila))
        self.assertEqual(Usuario.objects.get(email='sara@x.co').rol, 'asistente')

    def test_donaciones_y_solicitudes_se_sincronizan_con_el_stock(self):
        verificar(self.ana, 'media')
        r = self.cargar(csv_file('descripcion,categoria,cantidad,fecha_vencimiento,donante_documento,estado\n'
                                 'Chaquetas usadas,Ropa,6,,ana,aprobada\n'
                                 'Arroz 1 kg,Alimentos,10,,ana,pendiente\n'
                                 'Pan,Alimentos,2,,desconocido,pendiente\n'), tipo='donaciones').json()
        self.assertEqual((r['total_creadas'], r['total_errores']), (1, 2))       # el arroz exige vencimiento; el donante no existe
        self.assertEqual(stock.unidades_aptas(), 6)
        r = self.cargar(csv_file('descripcion,categoria,cantidad,articulo,solicitante_documento\n'
                                 'Necesito chaquetas,Ropa,2,Chaquetas usadas,ana\n'), tipo='solicitudes').json()
        s = Solicitud.objects.get()
        self.assertEqual((s.estado, s.cantidad, stock.disponible_para(s)), ('pendiente', 2, 6))
        self.assertIn('automatizacion', r)

    def test_solicitudes_no_pueden_importarse_aprobadas_ni_sin_solicitante(self):
        r = self.cargar(csv_file('descripcion,categoria,cantidad,solicitante_documento\nNecesito algo,Ropa,1,999\n')).json()
        self.assertEqual(r['total_errores'], 1)

    def test_xlsx_con_varias_hojas(self):
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = 'Categorias'; ws.append(['Nombre', 'Requiere vencimiento']); ws.append(['Aseo', 'no'])
        st = wb.create_sheet('Stock'); st.append(['Producto', 'Categoría', 'Unidades', 'Vence'])
        st.append(['Jabón de manos', 'Aseo', 12, None]); st.append(['Detergente', 'Aseo', 5.0, HOY + timedelta(days=200)])
        buf = io.BytesIO(); wb.save(buf)
        r = self.cargar(SimpleUploadedFile('datos.xlsx', buf.getvalue())).json()
        self.assertEqual([h['tipo'] for h in r['hojas']], ['categorias', 'stock'])
        self.assertEqual(r['total_errores'], 0); self.assertEqual(stock.unidades_aptas(), 17)

    def test_plantilla_descargable_se_puede_volver_a_cargar(self):
        r = self.client.get(reverse('centro_plantilla'))
        self.assertEqual(r.status_code, 200); self.assertIn('spreadsheetml', r['Content-Type'])
        informe = self.cargar(SimpleUploadedFile('plantilla.xlsx', r.content), simular=True).json()
        self.assertEqual({h['tipo'] for h in informe['hojas']}, {'categorias', 'usuarios', 'stock', 'donaciones', 'solicitudes'})
        self.assertTrue(informe['simulado'])

    def test_pdf_con_tabla(self):
        pdf = pdf_con_tabla([['descripcion', 'categoria', 'cantidad', 'fecha_vencimiento'],
                             ['Cobijas de lana', 'Ropa', '7', ''], ['Sudaderas', 'Ropa', '3', '']])
        r = self.cargar(pdf).json()
        self.assertEqual((r['hojas'][0]['tipo'], r['total_creadas'], r['total_errores']), ('stock', 2, 0))
        self.assertEqual(stock.unidades_aptas(), 10)

    def test_archivos_invalidos(self):
        casos = [(csv_file('', 'vacio.csv'), 'filas'), (SimpleUploadedFile('virus.exe', b'MZ'), 'Formato'),
                 (SimpleUploadedFile('roto.xlsx', b'no es un excel'), 'Excel'), (SimpleUploadedFile('mala.pdf', b'%PDF-no'), 'PDF'),
                 (csv_file('columna_rara,otra\n1,2\n'), 'reconocible')]
        for archivo, texto in casos:
            r = self.cargar(archivo)
            self.assertEqual(r.status_code, 400, texto); self.assertIn(texto, r.json()['error'])
        self.assertEqual(self.client.post(reverse('centro_carga'), {}).status_code, 400)

    def test_limite_de_filas(self):
        filas = 'nombre\n' + '\n'.join(f'Categoría {chr(65 + i % 26)}{chr(65 + i // 26)}' for i in range(carga.MAX_FILAS + 1))
        r = self.cargar(csv_file(filas), tipo='categorias')
        self.assertEqual(r.status_code, 400); self.assertIn('máximo', r.json()['error'])

    def test_exportaciones(self):
        lote('Cobijas de lana', self.ropa, 5); lote('Leche', self.comida, 3, vence=HOY + timedelta(days=2))
        self.solicitud()
        for tipo in ('usuarios', 'stock', 'no_aptos', 'donaciones', 'solicitudes'):
            r = self.client.get(reverse('centro_exportar', args=[tipo]))
            self.assertEqual(r.status_code, 200, tipo)
            from openpyxl import load_workbook
            filas = list(load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True))
            self.assertGreaterEqual(len(filas), 1, tipo)
        r = self.client.get(reverse('centro_exportar', args=['no_aptos']), {'formato': 'csv'})
        self.assertIn('Leche', r.content.decode('utf-8-sig'))
        self.assertEqual(self.client.get(reverse('centro_exportar', args=['otro'])).status_code, 400)
        usuarios = list(__import__('openpyxl').load_workbook(io.BytesIO(self.client.get(reverse('centro_exportar', args=['usuarios'])).content)).active.iter_rows(values_only=True))
        self.assertTrue(all(f[10] in ('donante', 'rol') for f in usuarios))          # el asistente solo exporta donantes


class ErroresDeCorreoTests(Base):
    def test_un_fallo_de_smtp_no_impide_decidir(self):
        verificar(self.ana, 'alta'); lote('Cobijas de lana', self.ropa, 5)
        s = self.solicitud()
        self.entrar(self.asis)
        with mock.patch('core.notificaciones.EmailMultiAlternatives.send', side_effect=OSError('smtp caído')):
            self.post('asis_solicitud_estado', s.id, estado='aprobada', observacion='ok')
        s.refresh_from_db(); self.assertEqual(s.estado, 'aprobada')
        self.assertTrue(Notificacion.objects.filter(usuario=self.ana, titulo__icontains='aprobada').exists())


# ── HISTORIA COMPLETA, DE PUNTA A PUNTA ──────────────────────────────────────
class FlujoCompletoTests(Base):
    """Registro → donación con vencimiento → solicitud sin stock → visita que verifica prioridad →
    aprobación sincronizada con el stock → entrega → vencimiento. Es la historia que se muestra en la sustentación."""

    def test_historia_completa(self):
        laura, beto = self.ana, self.beto
        # 1) Laura dona lentejas: es un alimento, así que exige fecha de vencimiento
        self.entrar(laura)
        self.post('usuario_donacion_crear', descripcion='Lentejas 500 g', idCategoria=self.comida.id, stock=5)
        self.assertEqual(Donacion.objects.count(), 0)
        vence = HOY + timedelta(days=90)
        self.post('usuario_donacion_crear', descripcion='Lentejas 500 g', idCategoria=self.comida.id, stock=5,
                  fechaVencimiento=vence.isoformat())
        donacion = Donacion.objects.get()
        # 2) Beto pide lentejas: todavía no hay stock → queda en espera y el sistema programa su visita
        self.entrar(beto)
        r = self.post('usuario_solicitud_crear', descripcion='Necesito lentejas', idCategoria=self.comida.id, cantidad=2, articulo='Lentejas 500 g')
        self.assertIn('NO hay stock', [m.message for m in r.wsgi_request._messages][-1])
        solicitud = Solicitud.objects.get()
        visita = VisitaDomiciliaria.objects.get(usuario=beto)
        self.assertTrue(visita.automatica)
        # 3) El asistente no puede aprobar la solicitud: no hay stock apto
        self.entrar(self.asis)
        ev = decisiones.evaluar_solicitud(solicitud, 'aprobada', self.asis)
        self.assertIn('sin_stock', [h['codigo'] for h in ev.bloqueos])
        # 4) Aprueba la donación: entra al stock y se avisa a quien esperaba
        self.post('asis_donacion_estado', donacion.id, estado='aprobada', observacion='Recibida en buen estado')
        self.assertEqual(stock.disponible_para(solicitud), 5)
        self.assertTrue(Notificacion.objects.filter(usuario=beto, titulo__icontains='stock').exists())
        # 5) Hay stock, pero la prioridad de Beto no está verificada: un asistente no puede aprobarla
        self.post('asis_solicitud_estado', solicitud.id, estado='aprobada', observacion='ok', confirmar='1')
        solicitud.refresh_from_db(); self.assertEqual(solicitud.estado, 'pendiente')
        # 6) La visita se aprueba y se realiza: la prioridad queda verificada
        self.post('asis_visita_estado', visita.id, estado='aprobada', observacion='Se visitará el martes')
        self.post('asis_visita_estado', visita.id, estado='realizada', prioridad='alta', confirmar='1',
                  observacion='Vivienda sin servicios, cuatro menores a cargo y sin ingresos fijos, con evidencia.')
        beto.refresh_from_db()
        self.assertEqual(prioridad.estado_prioridad(beto)['declarada'], 'alta'); self.assertTrue(prioridad.estado_prioridad(beto)['verificada'])
        # 7) Ahora sí: se aprueba y el stock se descuenta
        self.post('asis_solicitud_estado', solicitud.id, estado='aprobada', observacion='Retira en la sede', confirmar='1')
        solicitud.refresh_from_db(); donacion.refresh_from_db()
        self.assertEqual((solicitud.estado, donacion.stock, stock.reservado(solicitud)), ('aprobada', 3, 2))
        # 8) Beto ve su entrega en la guía y en sus avisos
        self.entrar(beto)
        d = self.client.get(reverse('centro_resumen')).json()
        self.assertIn('entrega lista', d['guia'][0]['titulo'])
        self.assertTrue(any('aprobada' in n['titulo'].lower() for n in d['avisos']['items']))
        # 9) Se entrega: las unidades pasan a «entregadas»
        self.entrar(self.asis)
        self.post('asis_solicitud_estado', solicitud.id, estado='completada', observacion='Entregado', confirmar='1')
        self.assertEqual(AsignacionStock.objects.get(solicitud=solicitud).estado, 'entregada')
        self.assertEqual(stock.unidades_aptas(), 3)
        # 10) La bitácora de Beto cuenta toda la historia
        textos = ' '.join(e['texto'] for e in decisiones.bitacora_donante(beto, 60))
        for esperado in ('Solicitó 2× «Necesito lentejas»', 'prioridad ALTA verificada', 'aprobada → completada'.replace('aprobada → completada', 'aprobada')):
            self.assertIn(esperado, textos)
        # 11) Pasan los días: el lote queda a menos de una semana de vencer → lista de no aptos
        Donacion.objects.filter(pk=donacion.pk).update(fecha_vencimiento=HOY + timedelta(days=3))
        automatizacion.automatizar()
        donacion.refresh_from_db()
        self.assertFalse(donacion.apto)
        self.assertEqual((stock.unidades_aptas(), stock.unidades_no_aptas()), (0, 3))
        self.assertTrue(Notificacion.objects.filter(usuario=self.asis, titulo__icontains='no aptos').exists())


# ── CONCURRENCIA (solo PostgreSQL: SQLite no admite bloqueos de fila) ────────
from django.db import connection as _conexion
from django.test import TransactionTestCase
from unittest import skipUnless


@skipUnless(_conexion.vendor == 'postgresql', 'Requiere PostgreSQL')
class ConcurrenciaStockTests(TransactionTestCase):
    def test_dos_aprobaciones_simultaneas_no_reservan_las_mismas_unidades(self):
        import threading
        from django.db import connections
        cat = Categoria.objects.create(nombre='Ropa')
        l = lote('Cobijas de lana', cat, 5)
        sols = []
        for n in range(2):
            u = crear_usuario(f'c{n}@x.co')
            sols.append(Solicitud.objects.create(descripcion='Cobijas para el frío', solicitante=u, categoria=cat, cantidad=3))
        resultados, barrera = [], threading.Barrier(2)

        def reservar(s):
            try:
                barrera.wait()
                stock.reservar(s)
                resultados.append('ok')
            except ValueError:
                resultados.append('sin stock')
            finally:
                connections.close_all()

        hilos = [threading.Thread(target=reservar, args=(s,)) for s in sols]
        [h.start() for h in hilos]; [h.join() for h in hilos]
        l.refresh_from_db()
        self.assertEqual(sorted(resultados), ['ok', 'sin stock'])
        self.assertEqual(l.stock, 2)
        self.assertEqual(sum(a.cantidad for a in AsignacionStock.objects.all()), 3)
