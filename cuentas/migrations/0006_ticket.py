import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('cuentas', '0005_usuario_prioridad_verificada_en'),
    ]

    operations = [
        migrations.CreateModel(
            name='Ticket',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tipo', models.CharField(choices=[('duda', 'Duda'), ('error', 'Algo no funciona'), ('sugerencia', 'Sugerencia'), ('otro', 'Otro')], default='duda', max_length=12)),
                ('asunto', models.CharField(max_length=120)),
                ('mensaje', models.CharField(max_length=2000)),
                ('estado', models.CharField(choices=[('abierto', 'Abierto'), ('en_revision', 'En revisión'), ('resuelto', 'Resuelto')], default='abierto', max_length=12)),
                ('respuesta', models.CharField(blank=True, default='', max_length=2000)),
                ('creado', models.DateTimeField(auto_now_add=True)),
                ('respondido_en', models.DateTimeField(blank=True, null=True)),
                ('respondido_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='tickets_respondidos', to=settings.AUTH_USER_MODEL)),
                ('usuario', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='tickets', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'core_ticket',
                'ordering': ['-id'],
            },
        ),
    ]
