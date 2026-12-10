"""Aviso al administrador de que toca hacer una copia de seguridad, y por qué.

La fecha de la última copia se guarda como un aviso (`Notificacion` con clave `respaldo-hecho`):
sobrevive a reinicios y no necesita tablas nuevas.
"""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from cuentas.models import Notificacion
from donaciones.models import Donacion
from paneles.centro.avisos import notificar
from solicitudes.models import Solicitud

CLAVE_HECHO = 'respaldo-hecho'
CLAVE_DEBIDO = 'respaldo-debido'


def _umbral(nombre, defecto):
    return getattr(settings, 'RESPALDO_AVISO', {}).get(nombre, defecto)


def registrar(admin):
    """Se llama al descargar una copia: reinicia el reloj y cierra el aviso pendiente."""
    Notificacion.objects.filter(clave=CLAVE_DEBIDO, leida=False).update(leida=True)
    Notificacion.objects.create(usuario=admin, nivel='info', titulo='Copia de seguridad realizada',
                                mensaje='Se descargó una copia de seguridad del sistema.', clave=CLAVE_HECHO, leida=True)


def ultima():
    return (Notificacion.objects.filter(clave=CLAVE_HECHO).order_by('-creada')
            .values_list('creada', flat=True).first())


def motivos():
    """Lista de razones por las que conviene respaldar ahora (vacía = al día)."""
    ahora, desde = timezone.now(), ultima()
    dias_max = _umbral('dias', 7)
    if desde is None:
        return ['Aún no hay ninguna copia registrada: si el sistema sufriera un daño hoy, se perdería toda la información.']
    razones = []
    dias = (ahora - desde).days
    if dias >= dias_max:
        razones.append(f'Hace {dias} días que no se hace una copia (lo recomendado es cada {dias_max} como máximo).')
    donaciones = Donacion.objects.filter(fecha_creacion__gt=desde).count()
    solicitudes = Solicitud.objects.filter(fecha_creacion__gt=desde).count()
    cambios = donaciones + solicitudes
    if cambios >= _umbral('movimientos', 50):
        razones.append(f'Desde la última copia hay {donaciones} donaciones y {solicitudes} solicitudes nuevas: es mucho trabajo del equipo sin respaldo.')
    return razones


def avisar(admin):
    """Devuelve las razones y, si las hay, deja un aviso en la bandeja del administrador (sin repetirlo)."""
    razones = motivos()
    if razones:
        notificar(admin, 'Toca hacer una copia de seguridad', ' '.join(razones),
                  nivel='aviso', enlace='', clave=CLAVE_DEBIDO)
    return razones
