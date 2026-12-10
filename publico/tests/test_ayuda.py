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
        self.assertContains(self.client.get(f"{reverse('dashboard_asistente')}?tab=centro-ayuda"), 'Carga masiva')
        self.client.force_login(crear_usuario('dn@x.co'))
        self.assertNotContains(self.client.get(f"{reverse('dashboard_usuario')}?tab=centro-ayuda"), 'Carga masiva')

    def test_con_sesion_la_ayuda_se_abre_dentro_del_panel(self):
        from core.testing import crear_usuario
        casos = [('donante', 'dashboard_usuario'), ('asistente', 'dashboard_asistente'), ('administrador', 'dashboard_administrador')]
        for i, (rol, panel) in enumerate(casos):
            self.client.force_login(crear_usuario(f'p{i}@x.co', rol=rol))
            r = self.client.get(reverse('ayuda'))
            self.assertRedirects(r, f"{reverse(panel)}?tab=centro-ayuda", fetch_redirect_response=False)
            pagina = self.client.get(r['Location'])
            self.assertContains(pagina, 'id="centro-ayuda"')
            self.assertContains(pagina, 'Entrar a mi cuenta')

    def test_navbar_del_inicio_enlaza_terminos_y_ayuda(self):
        r = self.client.get(reverse('index'))
        html = r.content.decode()
        nav = html[html.index('class="site-nav-links"'):html.index('</nav>', html.index('class="site-nav-links"'))]
        self.assertIn(reverse('terminos'), nav)
        self.assertIn(reverse('ayuda'), nav)

    def test_la_hoja_de_ayuda_solo_usa_colores_del_sistema(self):
        """Colores fijos (#xxxxxx) no se adaptan al modo oscuro ni al alto contraste: se usan las variables."""
        import re
        from pathlib import Path
        css = (Path(__file__).resolve().parents[1] / 'static' / 'assets' / 'css' / 'ayuda.css').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'#[0-9a-fA-F]{3,8}\b', css), [])
