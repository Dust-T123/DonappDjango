from django.test import TestCase
from django.urls import reverse

from core.testing import crear_usuario
from cuentas.models import Usuario


class RolInvalidoTests(TestCase):
    """Un rol que no existe (cargado a mano en la BD) no debe provocar un bucle de redirecciones."""

    def setUp(self):
        self.u = crear_usuario('mal@x.co')
        Usuario.objects.filter(pk=self.u.pk).update(rol='Donante')      # como una inserción directa con mayúscula

    def test_no_puede_iniciar_sesion_y_se_le_explica_por_que(self):
        r = self.client.post(reverse('login'), {'email': 'mal@x.co', 'contrasena': 'Clave123*'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue('rol no válido' in r.content.decode())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_con_la_sesion_ya_abierta_se_cierra_en_vez_de_rebotar_sin_fin(self):
        self.client.force_login(self.u)
        for url in ('dashboard_usuario', 'dashboard_asistente', 'dashboard_administrador'):
            self.client.force_login(self.u)
            r = self.client.get(reverse(url), follow=True)
            self.assertEqual(r.redirect_chain[-1][0], reverse('login'), url)       # termina en el login, sin bucle
            self.assertTrue('rol no válido' in r.content.decode(), url)
            self.assertNotIn('_auth_user_id', self.client.session, url)

    def test_el_rol_correcto_sigue_funcionando(self):
        Usuario.objects.filter(pk=self.u.pk).update(rol='donante')
        r = self.client.post(reverse('login'), {'email': 'mal@x.co', 'contrasena': 'Clave123*'})
        self.assertRedirects(r, reverse('dashboard_usuario'), fetch_redirect_response=False)
