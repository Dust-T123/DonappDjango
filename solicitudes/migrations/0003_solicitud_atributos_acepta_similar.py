from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('solicitudes', '0002_solicitud_articulo_solicitud_cantidad_and_more')]

    operations = [
        migrations.AddField(model_name='solicitud', name='atributos', field=models.JSONField(blank=True, null=True)),
        migrations.AddField(model_name='solicitud', name='acepta_similar',
                            field=models.BooleanField(db_default=False, default=False)),
    ]
