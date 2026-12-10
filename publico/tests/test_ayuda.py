from django.test import TestCase
from django.urls import reverse

from publico.ayuda import SECCIONES


class AyudaTests(TestCase):
    def test_es_publica_y_muestra_todas_las_secciones(self):
        r = self.client.get(reverse('ayuda'))
        self.assertEqual(r.status_code, 200)
        for titulo, _icono, items in SECCIONES:
            self.assertContains(r, titulo)
            self.assertTrue(items)

    def test_cada_problema_explica_causa_y_solucion(self):
        for _t, _i, items in SECCIONES:
            for ves, porque, hacer in items:
                self.assertTrue(ves and porque and hacer, ves)

    def test_enlazada_desde_terminos_y_login(self):
        self.assertContains(self.client.get(reverse('terminos')), reverse('ayuda'))
        self.assertContains(self.client.get(reverse('login')), reverse('ayuda'))

    def test_el_publico_no_ve_nada_de_roles(self):
        texto = self.client.get(reverse('ayuda')).content.decode().lower()
        import re
        for patron in (r'administrador', r'asistente', r'\brol(es)?\b'):
            self.assertIsNone(re.search(patron, texto), patron)

    def test_la_gestion_de_la_plataforma_solo_la_ve_el_equipo(self):
        from core.testing import crear_usuario
        self.assertNotContains(self.client.get(reverse('ayuda')), 'Carga masiva')
        self.client.force_login(crear_usuario('eq@x.co', rol='asistente'))
        self.assertContains(self.client.get(reverse('ayuda')), 'Carga masiva')
