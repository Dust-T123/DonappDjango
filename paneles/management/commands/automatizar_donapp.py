from django.core.management.base import BaseCommand

from paneles.centro.automatizacion import automatizar


class Command(BaseCommand):
    help = 'Revisa vencimientos, solicitudes en espera, prioridades y stock, y avisa al personal.'

    def handle(self, *args, **opciones):
        informe = automatizar()
        self.stdout.write(self.style.SUCCESS('Revisión terminada: ' + ', '.join(f'{k}={v}' for k, v in informe.items())))
