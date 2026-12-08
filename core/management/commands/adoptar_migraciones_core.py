"""Pasa una base de datos creada con la app única `core` a la estructura por apps (cuentas, donaciones...).

Las tablas conservan su nombre (core_usuario, core_donacion...), así que NO se mueve ni se copia ningún dato:
solo se le indica a Django, en la tabla django_migrations, que las migraciones iniciales de las nuevas apps
ya están aplicadas. Luego `migrate` aplica lo que falte (p. ej. la normalización de contraseñas de Laravel).

Uso en una base que ya existe:
    python manage.py adoptar_migraciones_core --dry-run     # solo informa
    python manage.py adoptar_migraciones_core
    python manage.py migrate

En una base nueva NO hace falta: basta con `migrate`.
"""

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.migrations.recorder import MigrationRecorder

APPS_NUEVAS = ['cuentas', 'categorias', 'donaciones', 'solicitudes', 'eventos', 'visitas']
# Migraciones de la app `core` original que deben estar aplicadas: sin ellas faltarían restricciones en la BD
# (la 0003 era solo la normalización de hashes y la repite cuentas.0002, por eso no se exige).
CORE_REQUERIDAS = ['0001_initial', '0002_estados_solicitud_constraints']


class Command(BaseCommand):
    help = 'Adopta una base de datos creada con la app única "core" para la estructura por apps.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Solo informa; no modifica nada.')

    def handle(self, *args, **opciones):
        dry_run = opciones['dry_run']
        recorder = MigrationRecorder(connection)
        tablas = set(connection.introspection.table_names())
        if recorder.migration_qs.model._meta.db_table not in tablas:
            self.stdout.write('La base es nueva (no tiene historial de migraciones): no hay nada que adoptar. Usa `migrate`.')
            return
        aplicadas = set(recorder.applied_migrations())

        ya = [a for a in APPS_NUEVAS if (a, '0001_initial') in aplicadas]
        if len(ya) == len(APPS_NUEVAS):
            self.stdout.write(self.style.SUCCESS('Ya está adoptada: las apps nuevas tienen su migración inicial registrada.'))
            return
        if ya:
            raise CommandError(f'Estado mixto: solo {ya} tienen su migración inicial registrada. Revisa django_migrations a mano.')

        viejas = {n for (a, n) in aplicadas if a == 'core'}
        faltan_core = [m for m in CORE_REQUERIDAS if m not in viejas]
        if not viejas:
            raise CommandError('La base no tiene migraciones de la app "core" ni de las nuevas: es una base vacía o ajena. Usa `migrate`.')
        if faltan_core:
            raise CommandError(
                f'A esta base le faltan migraciones de la app "core": {faltan_core}. Adoptarla ahora dejaría sin crear '
                'restricciones de la base de datos. Primero ponla al día con el código anterior a la división '
                '(`git checkout <commit anterior>` y `python manage.py migrate`), y después vuelve a este comando.')

        faltan_tablas = []
        for app in APPS_NUEVAS:
            for modelo in apps.get_app_config(app).get_models(include_auto_created=True):
                if modelo._meta.db_table not in tablas:
                    faltan_tablas.append(modelo._meta.db_table)
        if faltan_tablas:
            raise CommandError(f'Faltan tablas que la estructura nueva espera: {sorted(faltan_tablas)}. No se adopta.')

        self.stdout.write('Se registrarán como aplicadas: ' + ', '.join(f'{a}.0001_initial' for a in APPS_NUEVAS))
        if dry_run:
            self.stdout.write('Modo --dry-run: no se modificó la base de datos.')
            return
        with transaction.atomic():
            for app in APPS_NUEVAS:
                recorder.record_applied(app, '0001_initial')
        self.stdout.write(self.style.SUCCESS('Listo. Ahora ejecuta: python manage.py migrate'))
        self.stdout.write('(Los registros antiguos de la app "core" quedan en django_migrations; no estorban.)')
