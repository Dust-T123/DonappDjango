import gzip
import json

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from core.testing import crear_usuario


class RespaldoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.adm = crear_usuario('adm@x.co', rol='administrador')

    def test_el_administrador_descarga_la_copia(self):
        self.client.force_login(self.adm)
        r = self.client.post(reverse('adm_respaldo'))
        self.assertEqual(r.status_code, 200)
        self.assertIn('.json.gz', r['Content-Disposition'])
        datos = json.loads(gzip.decompress(r.content))
        self.assertTrue(any(d['model'] == 'cuentas.usuario' for d in datos))

    def test_una_por_minuto(self):
        self.client.force_login(self.adm)
        self.client.post(reverse('adm_respaldo'))
        r = self.client.post(reverse('adm_respaldo'), follow=True)
        self.assertIn('hace menos de un minuto', ' '.join(str(m) for m in r.context['messages']))

    def test_solo_administradores_y_solo_post(self):
        self.client.force_login(crear_usuario('as@x.co', rol='asistente'))
        self.assertEqual(self.client.post(reverse('adm_respaldo')).status_code, 403)
        self.client.force_login(self.adm)
        self.assertEqual(self.client.get(reverse('adm_respaldo')).status_code, 405)
