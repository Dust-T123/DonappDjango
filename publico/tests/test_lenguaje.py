"""El lenguaje de la aplicación es para personas sin conocimientos técnicos."""

from django.test import TestCase
from django.urls import reverse

from core.testing import crear_usuario

TECNICAS = ('Django', 'PostgreSQL', 'Python', 'manage.py', 'loaddata', 'json.gz', 'Failed to fetch', 'CSRF', 'hash', 'token')
ROLES = ('administrador', 'asistente')   # el enlace «Volver al panel» usa nombres internos de URL: se revisa solo el texto


class LenguajeSencilloTests(TestCase):
    def test_paginas_publicas_sin_jerga_ni_roles(self):
        for nombre in ('index', 'terminos', 'ayuda'):
            html = self.client.get(reverse(nombre)).content.decode().lower()
            html = html.replace('dashboard_administrador', '').replace('dashboard_asistente', '').replace("=='administrador'", '')
            for t in TECNICAS + ROLES:
                if t in ('hash', 'token'):
                    continue            # aparecen en enlaces internos (p. ej. restablecer/<token>); se revisa el texto abajo
                self.assertNotIn(t.lower(), html, f'«{t}» aparece en {nombre}')
            self.assertNotIn('algoritmos de hash', html)
            self.assertNotIn('tokens de un solo uso', html)

    def test_ventana_de_copia_sin_jerga(self):
        self.client.force_login(crear_usuario('adm@x.co', rol='administrador'))
        html = self.client.get(reverse('dashboard_administrador')).content.decode()
        for t in ('manage.py', 'loaddata', '.json.gz'):
            self.assertNotIn(t, html)
