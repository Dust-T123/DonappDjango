"""Reglas de arquitectura: protegen la separación en apps para que se mantenga con el tiempo.

Capas (una app solo puede importar de las que están "debajo"):

    core                      infraestructura compartida; no depende de ninguna otra app
    cuentas                   usuarios, roles y seguridad de acceso
    categorias                clasificación (donaciones y solicitudes)
    donaciones, solicitudes,  dominios; cada uno es independiente de los demás
    eventos, visitas
    paneles, publico          componen varios dominios (dashboards por rol y sitio público)
"""

import ast
from io import StringIO
from pathlib import Path

from django.apps import apps
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

RAIZ = Path(__file__).resolve().parents[2]
PERMITIDO = {
    'core': set(),
    'cuentas': {'core'},
    'categorias': {'core', 'cuentas'},
    'donaciones': {'core', 'cuentas', 'categorias'},
    'solicitudes': {'core', 'cuentas', 'categorias'},
    'eventos': {'core', 'cuentas'},
    'visitas': {'core', 'cuentas'},
    'paneles': {'core', 'cuentas', 'categorias', 'donaciones', 'solicitudes', 'eventos', 'visitas'},
    'publico': {'core', 'cuentas', 'categorias', 'donaciones', 'solicitudes', 'eventos', 'visitas'},
}


def dependencias_reales():
    """Importaciones de nivel de módulo entre apps (las que van dentro de funciones son "diferidas" y se permiten)."""
    grafo = {app: {} for app in PERMITIDO}
    for app in PERMITIDO:
        for ruta in sorted((RAIZ / app).rglob('*.py')):
            partes = ruta.relative_to(RAIZ).parts
            if 'tests' in partes or 'migrations' in partes or ruta.name == 'testing.py':
                continue
            for nodo in ast.parse(ruta.read_text(encoding='utf-8')).body:
                modulos = []
                if isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
                    modulos = [nodo.module]
                elif isinstance(nodo, ast.Import):
                    modulos = [a.name for a in nodo.names]
                for modulo in modulos:
                    destino = modulo.split('.')[0]
                    if destino in PERMITIDO and destino != app:
                        grafo[app].setdefault(destino, []).append(ruta.relative_to(RAIZ).as_posix())
    return grafo


class ArquitecturaTests(SimpleTestCase):
    def test_cada_app_solo_importa_de_las_capas_inferiores(self):
        errores = []
        for app, destinos in dependencias_reales().items():
            for destino, archivos in destinos.items():
                if destino not in PERMITIDO[app]:
                    errores.append(f'{app} no debe importar de {destino} (en {archivos[0]})')
        self.assertEqual(errores, [])

    def test_no_hay_ciclos_entre_apps(self):
        grafo = {app: set(d) for app, d in dependencias_reales().items()}
        resueltas = set()
        while len(resueltas) < len(grafo):
            listas = {a for a, d in grafo.items() if a not in resueltas and d <= resueltas}
            self.assertTrue(listas, f'ciclo entre apps; sin resolver: {set(grafo) - resueltas}')
            resueltas |= listas

    def test_core_no_tiene_modelos_ni_depende_de_dominios(self):
        self.assertEqual(list(apps.get_app_config('core').get_models()), [])
        self.assertEqual(dependencias_reales()['core'], {})

    def test_las_tablas_conservan_su_nombre_original(self):
        """La app ya no se llama `core`, pero las tablas sí: así no se tocan los datos existentes ni el seed."""
        esperadas = {
            'cuentas.Usuario': 'core_usuario', 'cuentas.CorreccionDatos': 'core_correcciondatos',
            'cuentas.Notificacion': 'core_notificacion', 'cuentas.Ticket': 'core_ticket',
            'cuentas.Bitacora': 'core_bitacora',
            'donaciones.AsignacionStock': 'core_asignacionstock',
            'donaciones.MovimientoStock': 'core_movimientostock',
            'categorias.Categoria': 'core_categoria', 'donaciones.Donacion': 'core_donacion',
            'donaciones.DonacionUsuario': 'core_donacionusuario', 'solicitudes.Solicitud': 'core_solicitud',
            'eventos.Evento': 'core_evento', 'visitas.VisitaDomiciliaria': 'core_visitadomiciliaria',
            'visitas.VisitaObservacion': 'core_visitaobservacion',
        }
        reales = {f'{m._meta.app_label}.{m.__name__}': m._meta.db_table
                  for m in apps.get_models() if m._meta.app_label in PERMITIDO}
        self.assertEqual(reales, esperadas)

    def test_los_estados_de_gestion_no_se_desincronizan(self):
        """core/forms.py no puede importar de donaciones/solicitudes, así que repite los estados: deben coincidir."""
        from core.forms import ESTADOS_GESTION
        from donaciones.models import ESTADOS_DONACION
        from solicitudes.models import ESTADOS_SOLICITUD
        self.assertEqual(set(ESTADOS_GESTION), set(ESTADOS_DONACION))
        self.assertEqual(set(ESTADOS_GESTION), set(ESTADOS_SOLICITUD))


class ModelosYMigracionesTests(TestCase):
    def test_los_modelos_no_tienen_cambios_sin_migrar(self):
        """Evita el desfase modelo/migración: si cambias un modelo, genera y revisa su migración."""
        salida = StringIO()
        try:
            call_command('makemigrations', '--check', '--dry-run', stdout=salida, stderr=salida)
        except SystemExit:
            self.fail('Hay cambios en los modelos sin migración. Ejecuta `py manage.py makemigrations` y revisa el '
                      'resultado antes de subirlo.\n' + salida.getvalue())
