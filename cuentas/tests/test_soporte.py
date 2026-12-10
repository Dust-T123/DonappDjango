"""Tickets de soporte: exigen cuenta, avisan al equipo y la respuesta llega por correo y por avisos."""

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from core.testing import crear_usuario
from cuentas.models import Notificacion, Ticket

VALIDO = {'tipo': 'error', 'asunto': 'No me llega el código', 'mensaje': 'Intenté entrar y el código nunca llegó a mi correo.'}


@override_settings(SOPORTE_EMAIL='equipo@x.co')
class SoporteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = crear_usuario('ana@x.co')
        cls.asis = crear_usuario('asis@x.co', rol='asistente', nombre='Asis')

    def crear(self, **extra):
        return self.client.post(reverse('soporte_crear'), {**VALIDO, **extra})

    def test_exige_iniciar_sesion(self):
        self.assertRedirects(self.client.get(reverse('soporte')), f"{reverse('login')}?next={reverse('soporte')}")
        self.assertEqual(self.client.post(reverse('soporte_crear'), VALIDO).status_code, 302)
        self.assertFalse(Ticket.objects.exists())

    def test_crear_ticket_confirma_y_avisa_al_equipo(self):
        self.client.force_login(self.ana)
        self.crear()
        t = Ticket.objects.get()
        self.assertEqual((t.usuario, t.estado, t.numero), (self.ana, 'abierto', f'TCK-{t.pk:06d}'))
        destinos = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(destinos, ['ana@x.co', 'equipo@x.co'])

    def test_validaciones_dicen_el_motivo(self):
        self.client.force_login(self.ana)
        for extra, texto in [({'tipo': 'x'}, 'Elige el tipo'), ({'asunto': 'ab'}, 'asunto'), ({'mensaje': 'corto'}, 'más detalle')]:
            r = self.client.post(reverse('soporte_crear'), {**VALIDO, **extra}, follow=True)
            self.assertIn(texto, ' '.join(str(m) for m in r.context['messages']))
        self.assertFalse(Ticket.objects.exists())

    def test_limite_de_tickets_sin_resolver(self):
        self.client.force_login(self.ana)
        for _ in range(4):
            self.crear()
        self.assertEqual(Ticket.objects.count(), 3)

    def test_solo_el_equipo_ve_la_bandeja(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.client.get(reverse('soporte_bandeja')).status_code, 403)
        self.assertNotContains(self.client.get(reverse('dashboard_usuario')), 'id="bandeja-tickets"')
        self.client.force_login(self.asis)
        self.assertContains(self.client.get(reverse('dashboard_asistente')), 'id="bandeja-tickets"')

    def test_ayuda_y_contacto_se_abre_dentro_del_panel_de_cada_rol(self):
        adm = crear_usuario('adm@x.co', rol='administrador')
        casos = [(self.ana, 'dashboard_usuario'), (self.asis, 'dashboard_asistente'), (adm, 'dashboard_administrador')]
        for usuario, panel in casos:
            self.client.force_login(usuario)
            r = self.client.get(reverse('soporte'))
            self.assertRedirects(r, f"{reverse(panel)}?tab=ayuda-contacto", fetch_redirect_response=False)
            pagina = self.client.get(r['Location'])
            self.assertContains(pagina, 'id="ayuda-contacto"')
            self.assertContains(pagina, reverse('soporte_crear'))

    def test_crear_ticket_vuelve_al_panel_y_lo_lista(self):
        self.client.force_login(self.ana)
        r = self.crear()
        self.assertRedirects(r, f"{reverse('dashboard_usuario')}?tab=ayuda-contacto", fetch_redirect_response=False)
        self.assertContains(self.client.get(r['Location']), 'No me llega el código')

    def test_la_bandeja_filtra_y_responde_dentro_del_panel(self):
        self.client.force_login(self.ana); self.crear(); self.crear(asunto='Segundo ticket de prueba')
        t = Ticket.objects.order_by('id').first()
        self.client.force_login(self.asis)
        r = self.client.get(reverse('soporte_bandeja'), {'estado': 'abierto'})
        self.assertRedirects(r, f"{reverse('dashboard_asistente')}?tab=bandeja-tickets&t_estado=abierto", fetch_redirect_response=False)
        self.assertContains(self.client.get(r['Location']), 'Segundo ticket de prueba')
        r = self.client.post(reverse('soporte_responder', args=[t.pk]), {'respuesta': 'Revisa la carpeta de spam, por favor.'})
        self.assertRedirects(r, f"{reverse('dashboard_asistente')}?tab=bandeja-tickets", fetch_redirect_response=False)
        filtrado = self.client.get(f"{reverse('dashboard_asistente')}?tab=bandeja-tickets&t_estado=resuelto")
        self.assertContains(filtrado, 'Revisa la carpeta de spam')
        self.assertNotContains(filtrado, 'Segundo ticket de prueba')

    def test_respuesta_llega_por_correo_y_avisos_y_queda_final(self):
        self.client.force_login(self.ana); self.crear()
        t = Ticket.objects.get(); mail.outbox.clear()
        self.client.force_login(self.asis)
        r = self.client.post(reverse('soporte_responder', args=[t.pk]), {'respuesta': 'Revisa la carpeta de spam, por favor.'})
        self.assertEqual(r.status_code, 302)
        t.refresh_from_db()
        self.assertEqual((t.estado, t.respondido_por), ('resuelto', self.asis))
        self.assertEqual([m.to[0] for m in mail.outbox], ['ana@x.co'])
        self.assertTrue(Notificacion.objects.filter(usuario=self.ana, clave=f'ticket:{t.pk}').exists())
        # un ticket resuelto no se vuelve a responder
        self.client.post(reverse('soporte_responder', args=[t.pk]), {'respuesta': 'Otra respuesta distinta aquí.'})
        t.refresh_from_db()
        self.assertIn('spam', t.respuesta)

    def test_respuesta_corta_se_rechaza(self):
        self.client.force_login(self.ana); self.crear()
        t = Ticket.objects.get()
        self.client.force_login(self.asis)
        self.client.post(reverse('soporte_responder', args=[t.pk]), {'respuesta': 'ok'})
        t.refresh_from_db()
        self.assertEqual(t.estado, 'abierto')


class AvisoAlEquipoTests(TestCase):
    def test_un_ticket_nuevo_avisa_dentro_del_sistema_al_equipo(self):
        ana = crear_usuario('ana@x.co'); asis = crear_usuario('asis@x.co', rol='asistente')
        adm = crear_usuario('adm@x.co', rol='administrador'); otra = crear_usuario('otra@x.co')
        self.client.force_login(ana)
        self.client.post(reverse('soporte_crear'), VALIDO)
        t = Ticket.objects.get()
        for u in (asis, adm):
            self.assertTrue(Notificacion.objects.filter(usuario=u, clave=f'ticket_nuevo:{t.pk}').exists())
        self.assertFalse(Notificacion.objects.filter(usuario=otra).exists())
