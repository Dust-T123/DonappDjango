import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('donaciones', '0003_donacion_atributos'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='MovimientoStock',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('articulo', models.CharField(max_length=200)),
                ('accion', models.CharField(max_length=20)),
                ('motivo', models.CharField(max_length=200)),
                ('detalle', models.CharField(blank=True, default='', max_length=300)),
                ('unidades_antes', models.PositiveIntegerField(default=0)),
                ('unidades_despues', models.PositiveIntegerField(default=0)),
                ('fecha', models.DateTimeField(auto_now_add=True)),
                ('autor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                            related_name='movimientos_stock', to=settings.AUTH_USER_MODEL)),
                ('donacion', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                               related_name='movimientos', to='donaciones.donacion')),
            ],
            options={'verbose_name_plural': 'movimientos de stock', 'db_table': 'core_movimientostock',
                     'ordering': ['-id']},
        ),
    ]
