import gzip
import json

from django.apps import apps
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from core.testing import crear_usuario
from eventos.models import Evento
from paneles.views.respaldo import SECCIONES


def abrir(respuesta):
    return json.loads(gzip.decompress(respuesta.content))


def modelos(datos):
    return {d['model'] for d in datos}


class RespaldoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.adm = crear_usuario('adm@x.co', rol='administrador')
        self.client.force_login(self.adm)

    def pedir(self, *secciones, **extra):
        return self.client.post(reverse('adm_respaldo'), {'secciones': list(secciones), **extra})

    def test_copia_completa_con_todas_las_secciones(self):
        r = self.pedir(*SECCIONES)
        self.assertEqual(r.status_code, 200)
        self.assertIn('donapp_respaldo_completa_', r['Content-Disposition'])
        self.assertIn('.json.gz', r['Content-Disposition'])
        self.assertIn('cuentas.usuario', modelos(abrir(r)))

    def test_copia_parcial_solo_trae_lo_elegido(self):
        r = self.pedir('eventos')
        self.assertIn('donapp_respaldo_parcial_', r['Content-Disposition'])
        self.assertTrue(modelos(abrir(r)) <= {'eventos.evento'})
        self.assertNotIn('cuentas.usuario', modelos(abrir(r)))

    def test_sin_elegir_nada_no_descarga(self):
        r = self.client.post(reverse('adm_respaldo'), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('attachment', r.get('Content-Disposition', ''))
        self.assertIn('al menos una sección', ' '.join(str(m) for m in r.context['messages']))

    def test_una_seccion_inventada_se_ignora(self):
        r = self.client.post(reverse('adm_respaldo'), {'secciones': ['../etc/passwd', 'auth']}, follow=True)
        self.assertNotIn('attachment', r.get('Content-Disposition', ''))

    def test_incluye_lo_que_otras_secciones_necesitan(self):
        self.assertIn('cuentas.usuario', modelos(abrir(self.pedir('visitas'))))

    def test_puede_quitar_las_contrasenas_cifradas(self):
        con = [d for d in abrir(self.pedir('usuarios')) if d['model'] == 'cuentas.usuario']
        self.assertTrue(all(d['fields']['password'] for d in con))
        cache.clear()
        sin = [d for d in abrir(self.pedir('usuarios', sin_claves='1')) if d['model'] == 'cuentas.usuario']
        self.assertTrue(sin)
        self.assertTrue(all(d['fields']['password'] == '' for d in sin))

    def test_los_datos_elegidos_son_los_que_hay(self):
        self.assertEqual(sum(1 for d in abrir(self.pedir('eventos')) if d['model'] == 'eventos.evento'), Evento.objects.count())

    def test_una_por_minuto(self):
        self.pedir('eventos')
        r = self.client.post(reverse('adm_respaldo'), {'secciones': ['eventos']}, follow=True)
        self.assertIn('hace menos de un minuto', ' '.join(str(m) for m in r.context['messages']))

    def test_una_peticion_invalida_no_gasta_el_minuto(self):
        self.client.post(reverse('adm_respaldo'))
        self.assertEqual(self.pedir('eventos').status_code, 200)

    def test_solo_administradores_y_solo_post(self):
        self.client.force_login(crear_usuario('as@x.co', rol='asistente'))
        self.assertEqual(self.pedir('eventos').status_code, 403)
        self.client.force_login(self.adm)
        self.assertEqual(self.client.get(reverse('adm_respaldo')).status_code, 405)

    def test_ninguna_tabla_queda_fuera_de_las_secciones(self):
        """Si se agrega un modelo nuevo y no se asigna a una sección, la copia «completa» quedaría incompleta."""
        cubiertos = {m.lower() for _t, _i, _d, ms, _r in SECCIONES.values() for m in ms}
        propios = {m._meta.label_lower for m in apps.get_models()
                   if m._meta.app_label not in ('auth', 'contenttypes', 'sessions', 'admin')}
        self.assertEqual(propios - cubiertos, set())

    def test_las_dependencias_apuntan_a_secciones_que_existen(self):
        for clave, (_t, _i, _d, _m, requiere) in SECCIONES.items():
            for r in requiere:
                self.assertIn(r, SECCIONES, clave)
                self.assertNotIn(clave, SECCIONES[r][4], 'dependencia circular')

    def test_la_ventana_solo_existe_en_el_panel_del_administrador(self):
        self.assertContains(self.client.get(reverse('dashboard_administrador')), 'id="modalRespaldo"')
        for titulo in SECCIONES.values():
            self.assertContains(self.client.get(reverse('dashboard_administrador')), titulo[0])
        self.client.force_login(crear_usuario('as@x.co', rol='asistente'))
        self.assertNotContains(self.client.get(reverse('dashboard_asistente')), 'modalRespaldo')

    def test_el_menu_ya_no_usa_alertas_del_navegador(self):
        html = self.client.get(reverse('dashboard_administrador')).content.decode()
        self.assertNotIn("return confirm('Se descargar", html)
