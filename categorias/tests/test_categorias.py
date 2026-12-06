from django.test import TestCase

from categorias.forms import CategoriaForm
from categorias.models import Categoria


class CategoriaFormTests(TestCase):
    def validar(self, nombre, **kwargs):
        form = CategoriaForm({'nombre_categoria': nombre}, **kwargs)
        return form, form.is_valid()

    def test_normaliza_espacios_y_acepta_los_signos_permitidos(self):
        form, ok = self.validar('  Ropa   de   abrigo (niños), tallas: S.  ')
        self.assertTrue(ok, form.errors)
        self.assertEqual(form.cleaned_data['nombre_categoria'], 'Ropa de abrigo (niños), tallas: S.')

    def test_rechaza_numeros_y_simbolos(self):
        for nombre in ('Ropa 2024', 'Ropa!', 'Ropa@casa', 'Ropa/niños', '123'):
            self.assertFalse(self.validar(nombre)[1], nombre)

    def test_longitud_minima_y_maxima(self):
        self.assertFalse(self.validar('ab')[1])
        self.assertTrue(self.validar('abc')[1])
        self.assertTrue(self.validar('a' * 100)[1])
        self.assertFalse(self.validar('a' * 101)[1])

    def test_rechaza_duplicados_sin_distinguir_mayusculas_ni_espacios_extra(self):
        Categoria.objects.create(nombre='Alimentos')
        for nombre in ('alimentos', 'ALIMENTOS', '  Alimentos  '):
            form, ok = self.validar(nombre)
            self.assertFalse(ok, nombre)
            self.assertTrue('Ya existe' in form.errors['nombre_categoria'][0])

    def test_al_editar_se_puede_conservar_el_propio_nombre_pero_no_el_de_otra(self):
        propia = Categoria.objects.create(nombre='Ropa')
        Categoria.objects.create(nombre='Alimentos')
        self.assertTrue(self.validar('Ropa', excluir_pk=propia.pk)[1])
        self.assertFalse(self.validar('alimentos', excluir_pk=propia.pk)[1])


class CategoriaModelTests(TestCase):
    def test_texto_y_creador_opcional(self):
        categoria = Categoria.objects.create(nombre='Útiles')
        self.assertEqual(str(categoria), 'Útiles')
        self.assertIsNone(categoria.creado_por)
