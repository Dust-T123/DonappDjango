from django.db import migrations


def ampliar(apps, schema_editor):
    """El modelo declara password de 255 caracteres, pero las bases creadas con la migración original de `core`
    la tenían de 128. Ampliar una columna no pierde datos y es un no-op si ya mide 255 (bases nuevas)."""
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('ALTER TABLE core_usuario ALTER COLUMN password TYPE varchar(255)')


class Migration(migrations.Migration):

    dependencies = [
        ('cuentas', '0002_normalizar_hashes_laravel'),
    ]

    operations = [
        migrations.RunPython(ampliar, migrations.RunPython.noop),
    ]
