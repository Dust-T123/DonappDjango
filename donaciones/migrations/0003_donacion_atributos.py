from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('donaciones', '0002_donacion_apto_donacion_fecha_vencimiento_and_more')]

    operations = [
        migrations.AddField(model_name='donacion', name='atributos', field=models.JSONField(blank=True, null=True)),
    ]
