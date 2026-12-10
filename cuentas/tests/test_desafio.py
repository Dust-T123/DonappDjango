"""Código de verificación por correo en el inicio de sesión tras intentos fallidos."""

import re

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from core.testing import crear_usuario_con_clave

CLAVE = 'Clave-Segura-9'


class DesafioLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = crear_usuario_con_clave('ana@x.co')
        self.url = reverse('login')

    def entrar(self, clave=CLAVE):
        return self.client.post(self.url, {'email': 'ana@x.co', 'contrasena': clave})

    def fallar(self, veces=3):
        for _ in range(veces):
            self.entrar('incorrecta')

    def codigo(self):
        return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)

    def test_sin_fallos_el_inicio_de_sesion_no_cambia(self):
        r = self.entrar()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox), 0)

    def test_tras_varios_fallos_pide_codigo_y_no_inicia_sesion(self):
        self.fallar()
        r = self.entrar()
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['desafio'])
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn('ana@x.co', r.context['correo_oculto'])

    def test_codigo_correcto_inicia_sesion(self):
        self.fallar(); self.entrar()
        r = self.client.post(self.url, {'codigo': self.codigo()})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.u.pk)

    def test_codigo_incorrecto_se_rechaza_con_motivo(self):
        self.fallar(); self.entrar()
        r = self.client.post(self.url, {'codigo': '000000' if self.codigo() != '000000' else '111111'})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertIn('Código incorrecto', [str(m) for m in r.context['messages']][-1])

    def test_codigo_se_invalida_tras_demasiados_intentos(self):
        self.fallar(); self.entrar()
        buen = self.codigo()
        for _ in range(5):
            self.client.post(self.url, {'codigo': '999999' if buen != '999999' else '888888'})
        r = self.client.post(self.url, {'codigo': buen})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_codigo_sin_desafio_previo_no_sirve(self):
        r = self.client.post(self.url, {'codigo': '123456'})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
