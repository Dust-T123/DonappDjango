from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('donaciones', '0004_movimientostock')]

    operations = [
        migrations.AddField(
            model_name='donacion',
            name='origen',
            field=models.CharField(
                choices=[('en_linea', 'Publicada en la página'), ('presencial', 'Donación en la sede'),
                         ('compra', 'Compra de la Fundación'), ('fundacion', 'Aporte de la Fundación')],
                db_default='en_linea', default='en_linea', max_length=12),
        ),
        migrations.AddField(
            model_name='donacion',
            name='recibida_en',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
