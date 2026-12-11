"""Aprobación sin visita domiciliaria en casos de bajo riesgo y cambio obligatorio de clave temporal."""

from django.test import TestCase
from django.urls import reverse

from categorias.models import Categoria
from core.testing import crear_usuario
from cuentas.models import Bitacora
from donaciones.models import Donacion
from paneles.centro import automatizacion, decisiones, riesgo
from solicitudes.models import Solicitud


class SinVisitaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.asis = crear_usuario('asis@x.co', rol='asistente', nombre='Asis')
        cls.ana = crear_usuario('ana@x.co', nombre='Ana')
        cls.ropa = Categoria.objects.create(nombre='Ropa')

    def lote(self, unidades):
        return Donacion.objects.create(descripcion='Cobijas', categoria=self.ropa, stock=unidades, estado='aprobada')

    def pedir(self, cantidad=1):
        return Solicitud.objects.create(descripcion='Cobijas', solicitante=self.ana, categoria=self.ropa, cantidad=cantidad)

    def codigos(self, s, nivel):
        ev = decisiones.evaluar_solicitud(s, 'aprobada', self.asis)
        return [h['codigo'] for h in getattr(ev, nivel)]

    def test_bajo_riesgo_se_aprueba_sin_visita_con_constancia(self):
        self.lote(20)
        s = self.pedir()
        self.assertIn('aprobacion_sin_visita', self.codigos(s, 'avisos'))
        self.assertEqual(self.codigos(s, 'excepciones'), [])
        self.client.force_login(self.asis)
        self.client.post(reverse('asis_solicitud_estado', args=[s.id]), {'estado': 'aprobada', 'observacion': 'ok', 'confirmar': '1'})
        s.refresh_from_db()
        self.assertEqual(s.estado, 'aprobada')
        nota = Bitacora.objects.get(donante=self.ana, tipo='sin_visita')
        self.assertIn('Aprobación sin visita', nota.texto)

    def test_poco_stock_cantidad_alta_o_prioridad_alta_exigen_visita(self):
        self.lote(5)                                   # no sobra lo suficiente
        self.assertIn('prioridad_sin_verificar', self.codigos(self.pedir(), 'excepciones'))
        self.lote(30)
        self.assertIn('prioridad_sin_verificar', self.codigos(self.pedir(cantidad=4), 'excepciones'))
        self.ana.prioridad = 'alta'
        self.ana.save()
        self.assertIn('prioridad_sin_verificar', self.codigos(self.pedir(), 'excepciones'))

    def test_tope_de_aprobaciones_sin_visita(self):
        self.lote(30)
        for _ in range(riesgo.reglas()['tope']):
            Bitacora.objects.create(donante=self.ana, autor=self.asis, tipo='sin_visita', texto='x')
        self.assertIn('prioridad_sin_verificar', self.codigos(self.pedir(), 'excepciones'))

    def test_no_se_crea_visita_automatica_si_es_de_bajo_riesgo(self):
        s = self.pedir()
        self.assertIsNotNone(automatizacion.crear_visita_verificacion(self.ana, s))   # sin stock: sí hay visita
        self.lote(30)
        otra = crear_usuario('otra@x.co')
        s2 = Solicitud.objects.create(descripcion='Cobijas', solicitante=otra, categoria=self.ropa, cantidad=1)
        self.assertIsNone(automatizacion.crear_visita_verificacion(otra, s2))


class ClaveTemporalTests(TestCase):
    def test_clave_temporal_obliga_a_cambiarla_antes_de_usar_el_panel(self):
        u = crear_usuario('nuevo@x.co')
        u.debe_cambiar_clave = True
        u.save()
        self.client.force_login(u)
        r = self.client.get(reverse('dashboard_usuario'))
        self.assertRedirects(r, reverse('cambiar_clave_inicial'), fetch_redirect_response=False)
        mala = self.client.post(reverse('cambiar_clave_inicial'), {
            'old_password': 'Clave123*', 'new_password1': 'Clave123*', 'new_password2': 'Clave123*'})
        self.assertEqual(mala.status_code, 200)
        ok = self.client.post(reverse('cambiar_clave_inicial'), {
            'old_password': 'Clave123*', 'new_password1': 'Nueva-Clave-2026x', 'new_password2': 'Nueva-Clave-2026x'})
        self.assertEqual(ok.status_code, 302)
        u.refresh_from_db()
        self.assertFalse(u.debe_cambiar_clave)
        self.assertEqual(self.client.get(reverse('dashboard_usuario')).status_code, 200)

    def test_cuenta_normal_no_ve_la_pantalla(self):
        self.client.force_login(crear_usuario('normal@x.co'))
        self.assertEqual(self.client.get(reverse('dashboard_usuario')).status_code, 200)
        self.assertEqual(self.client.get(reverse('cambiar_clave_inicial')).status_code, 302)


class FiltroYRegistroTests(TestCase):
    def test_filtro_sin_prioridad_y_listado_de_ayudas_sin_visita(self):
        adm = crear_usuario('adm@x.co', rol='administrador')
        sin = crear_usuario('sin@x.co', nombre='Sinprio')
        con = crear_usuario('con@x.co', nombre='Conprio', prioridad='baja')
        asis = crear_usuario('as@x.co', rol='asistente')
        self.client.force_login(adm)
        # Se revisa la lista filtrada de la vista, no el HTML completo: la pestaña de Reportes lleva
        # a todos los usuarios en un bloque JSON y haría fallar la prueba aunque el filtro esté bien.
        r = self.client.get(reverse('dashboard_administrador'), {'prioridad': 'sin'})
        self.assertEqual([u.email for u in r.context['usuarios']], ['sin@x.co'])
        self.client.force_login(asis)
        r = self.client.get(reverse('dashboard_asistente'), {'cli_prioridad': 'sin'})
        self.assertEqual([d.email for d in r.context['donantes']], ['sin@x.co'])
        Bitacora.objects.create(donante=sin, autor=asis, tipo='sin_visita', texto='Aprobación sin visita: prueba visible')
        self.assertContains(self.client.get(reverse('dashboard_asistente')), 'prueba visible')

    def test_clave_propia_evita_el_cambio_obligatorio(self):
        adm = crear_usuario('adm2@x.co', rol='administrador')
        self.client.force_login(adm)
        datos = {'nombre': 'Luz', 'apellido': 'Mora', 'tipoDocumento': 'CC', 'numDocumento': '998877',
                 'fechaNacimiento': '1990-01-01', 'direccion': 'Calle 5 # 6-7', 'telefono': '3001112233',
                 'email': 'luz@x.co', 'password': 'Clave-Larga-2026x', 'password_confirmation': 'Clave-Larga-2026x',
                 'rol': 'donante', 'estado': 'activo'}
        self.client.post(reverse('adm_usuario_crear'), datos)
        from cuentas.models import Usuario
        self.assertTrue(Usuario.objects.get(email='luz@x.co').debe_cambiar_clave)
        datos.update(email='mia@x.co', numDocumento='998878', clave_propia='1')
        self.client.post(reverse('adm_usuario_crear'), datos)
        self.assertFalse(Usuario.objects.get(email='mia@x.co').debe_cambiar_clave)


class IngresoDirectoAlStockTests(TestCase):
    def setUp(self):
        self.asis = crear_usuario('asis@x.co', rol='asistente')
        self.cat = Categoria.objects.create(nombre='Cocina')
        self.client.force_login(self.asis)

    def agregar(self, **extra):
        datos = {'descripcion': 'Olla grande', 'categoria': self.cat.id, 'cantidad': '5',
                 'motivo': 'Entrega en la sede'}
        datos.update(extra)
        return self.client.post(reverse('stock_agregar'), datos)

    def test_ingreso_de_la_fundacion_sin_donante(self):
        self.agregar(origen='compra')
        lote = Donacion.objects.get()
        self.assertEqual((lote.origen, lote.estado, lote.stock), ('compra', 'aprobada', 5))
        self.assertIsNotNone(lote.recibida_en)
        self.assertFalse(lote.donantes.exists())

    def test_donacion_presencial_queda_a_nombre_de_la_persona(self):
        persona = crear_usuario('dona@x.co')
        self.agregar(origen='presencial', donante_correo='DONA@x.co')
        lote = Donacion.objects.get()
        self.assertEqual(lote.origen, 'presencial')
        self.assertEqual(lote.donantes.get().donante, persona)

    def test_correo_desconocido_o_origen_invalido_no_ingresan(self):
        self.agregar(origen='presencial', donante_correo='nadie@x.co')
        self.agregar(origen='robado')
        self.assertEqual(Donacion.objects.count(), 0)

    def test_aprobar_una_donacion_en_linea_registra_la_recepcion(self):
        d = Donacion.objects.create(descripcion='Ollas', categoria=self.cat, stock=3)
        self.assertEqual(d.origen, 'en_linea')
        self.assertIsNone(d.recibida_en)
        ev = decisiones.evaluar_donacion(d, 'aprobada', self.asis)
        self.assertIn('recepcion_fisica', [h['codigo'] for h in ev.infos])
        decisiones.aplicar_donacion(d, 'aprobada', 'Recibida y revisada en la sede', self.asis)
        d.refresh_from_db()
        self.assertIsNotNone(d.recibida_en)


class EntregaParcialYMensajesTests(TestCase):
    def setUp(self):
        self.asis = crear_usuario('asis@x.co', rol='asistente')
        self.ana = crear_usuario('ana@x.co')
        self.cat = Categoria.objects.create(nombre='Abrigos')
        self.lote = Donacion.objects.create(descripcion='Cobijas', categoria=self.cat, stock=20, estado='aprobada')
        self.client.force_login(self.asis)

    def estado(self, s, estado, **extra):
        return self.client.post(reverse('asis_solicitud_estado', args=[s.id]),
                                dict(estado=estado, observacion='ok', confirmar='1', justificacion_excepcion='x' * 25, **extra))

    def test_entrega_parcial_devuelve_lo_que_no_se_retiro(self):
        from donaciones.models import AsignacionStock
        s = Solicitud.objects.create(descripcion='Cobijas', solicitante=self.ana, categoria=self.cat, cantidad=3)
        self.estado(s, 'aprobada')
        self.lote.refresh_from_db()
        self.assertEqual(self.lote.stock, 17)
        self.estado(s, 'completada', cantidad_entregada='1')
        s.refresh_from_db(); self.lote.refresh_from_db()
        self.assertEqual((s.estado, self.lote.stock), ('completada', 19))
        entregadas = sum(a.cantidad for a in AsignacionStock.objects.filter(solicitud=s, estado='entregada'))
        self.assertEqual(entregadas, 1)

    def test_cantidad_entregada_invalida_no_cambia_nada(self):
        s = Solicitud.objects.create(descripcion='Cobijas', solicitante=self.ana, categoria=self.cat, cantidad=2)
        self.estado(s, 'aprobada')
        self.estado(s, 'completada', cantidad_entregada='9')
        s.refresh_from_db()
        self.assertEqual(s.estado, 'aprobada')

    def test_observacion_en_donacion_pendiente_avisa_al_donante(self):
        from cuentas.models import Notificacion
        from donaciones.models import DonacionUsuario
        d = Donacion.objects.create(descripcion='Ollas', categoria=self.cat, stock=2)
        DonacionUsuario.objects.create(donante=self.ana, donacion=d)
        self.client.post(reverse('asis_donacion_estado', args=[d.id]),
                         {'estado': 'pendiente', 'observacion': 'Puedes llevarla a la Fundación cuando gustes', 'confirmar': '1'})
        d.refresh_from_db()
        self.assertEqual(d.estado, 'pendiente')
        self.assertTrue(Notificacion.objects.filter(usuario=self.ana, mensaje__contains='cuando gustes').exists())
