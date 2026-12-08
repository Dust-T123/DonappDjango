from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase

from eventos.forms import EstadoEventoForm, EventoForm
from eventos.models import ESTADOS_EVENTO, ESTADOS_EVENTO_ACTIVO, LUGAR_ENTREGA, Evento

HOY = date.today()


class EventoFormTests(TestCase):
    def form(self, nuevo=True, **cambios):
        datos = {'nombre_evento': 'Jornada', 'fecha_inicio': HOY.isoformat(), 'fecha_fin': HOY.isoformat(),
                 'lugar_entrega': 'Sede principal', 'titulo_pub': 'Gran jornada', 'contenido_pub': 'Detalles de la jornada'}
        datos.update(cambios)
        return EventoForm(datos, nuevo=nuevo)

    def test_evento_valido_hoy_y_futuro(self):
        self.assertTrue(self.form().is_valid())
        manana = (HOY + timedelta(days=1)).isoformat()
        self.assertTrue(self.form(fecha_inicio=manana, fecha_fin=manana).is_valid())

    def test_al_crear_no_se_aceptan_fechas_pasadas_pero_al_editar_si(self):
        ayer = (HOY - timedelta(days=1)).isoformat()
        self.assertFalse(self.form(fecha_inicio=ayer, fecha_fin=ayer).is_valid())
        self.assertTrue(self.form(nuevo=False, fecha_inicio=ayer, fecha_fin=ayer).is_valid())

    def test_la_fecha_de_fin_no_puede_ser_anterior_a_la_de_inicio(self):
        inicio, fin = (HOY + timedelta(days=5)).isoformat(), (HOY + timedelta(days=2)).isoformat()
        for nuevo in (True, False):
            self.assertFalse(self.form(nuevo=nuevo, fecha_inicio=inicio, fecha_fin=fin).is_valid())

    def test_limites_de_texto(self):
        self.assertFalse(self.form(titulo_pub='a' * 151).is_valid(), 'el título se guarda en un varchar(150)')
        self.assertTrue(self.form(titulo_pub='a' * 150).is_valid())
        self.assertFalse(self.form(contenido_pub='corto').is_valid())
        self.assertFalse(self.form(estado_evento='inventado').is_valid())

    def test_estado_de_evento(self):
        self.assertTrue(EstadoEventoForm({'estado': 'publicado'}).is_valid())
        self.assertFalse(EstadoEventoForm({'estado': 'inventado'}).is_valid())


class EventoModelTests(TestCase):
    def test_valores_por_defecto(self):
        evento = Evento.objects.create(nombre='Jornada')
        self.assertEqual((evento.estado, evento.lugar), ('borrador', LUGAR_ENTREGA))

    def test_la_base_de_datos_rechaza_un_rango_de_fechas_invertido(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Evento.objects.create(nombre='Mal', fecha_inicio=HOY, fecha_fin=HOY - timedelta(days=1))

    def test_estados_activos_son_estados_validos(self):
        self.assertTrue(set(ESTADOS_EVENTO_ACTIVO) <= {v for v, _ in ESTADOS_EVENTO})
