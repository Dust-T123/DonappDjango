from datetime import date, timedelta

from django.test import TestCase

from core.testing import crear_usuario
from visitas.forms import EstadoVisitaForm, NotaVisitaForm, VisitaForm
from visitas.models import (
    ESTADOS_ACTIVOS_VISITA, ESTADOS_FINALES_VISITA, ESTADOS_VISITA, VisitaDomiciliaria, VisitaObservacion,
)

HOY = date.today()


class VisitaFormTests(TestCase):
    def form(self, **cambios):
        datos = {'direccion': 'Calle 9 # 8-7', 'motivo': 'Verificar mi necesidad'}
        datos.update(cambios)
        return VisitaForm(datos)

    def test_la_fecha_preferida_es_opcional(self):
        self.assertTrue(self.form().is_valid())

    def test_fecha_preferida_desde_hoy_pero_nunca_en_el_pasado(self):
        self.assertTrue(self.form(fechaPreferida=HOY.isoformat()).is_valid())
        self.assertTrue(self.form(fechaPreferida=(HOY + timedelta(days=3)).isoformat()).is_valid())
        self.assertFalse(self.form(fechaPreferida=(HOY - timedelta(days=1)).isoformat()).is_valid())
        self.assertFalse(self.form(fechaPreferida='no es fecha').is_valid())

    def test_longitudes_minimas(self):
        self.assertFalse(self.form(direccion='abc').is_valid())
        self.assertFalse(self.form(motivo='corto').is_valid())

    def test_nota_y_estado(self):
        self.assertTrue(NotaVisitaForm({'texto': 'Llegar a las 3pm'}).is_valid())
        self.assertFalse(NotaVisitaForm({'texto': 'ok'}).is_valid())
        for estado in ('aprobada', 'rechazada', 'realizada', 'cancelada'):
            self.assertTrue(EstadoVisitaForm({'estado': estado}).is_valid(), estado)
        self.assertFalse(EstadoVisitaForm({'estado': 'pendiente'}).is_valid(), 'no se puede volver a pendiente')


class VisitaModelTests(TestCase):
    def test_los_estados_activos_y_finales_cubren_todos_los_estados_sin_solaparse(self):
        """Si alguien agrega un estado y no decide si es activo o final, esta prueba lo avisa."""
        activos, finales = set(ESTADOS_ACTIVOS_VISITA), set(ESTADOS_FINALES_VISITA)
        self.assertEqual(activos | finales, {v for v, _ in ESTADOS_VISITA})
        self.assertEqual(activos & finales, set())

    def test_estado_inicial_y_bitacora_por_visita(self):
        ana = crear_usuario('ana@x.co')
        visita = VisitaDomiciliaria.objects.create(usuario=ana, direccion='Calle 1 # 2', motivo='Verificar necesidad')
        self.assertEqual(visita.estado, 'pendiente')
        VisitaObservacion.objects.create(visita=visita, usuario=ana, texto='Primera nota')
        VisitaObservacion.objects.create(visita=visita, usuario=ana, texto='Segunda nota')
        self.assertEqual(visita.observaciones.count(), 2)
