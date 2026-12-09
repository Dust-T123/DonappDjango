"""Utilidades puras (sin modelos) compartidas por todas las apps."""

from datetime import date


def opciones(*valores):
    return [(valor, valor) for valor in valores]


def calcular_edad(fecha_nacimiento):
    hoy = date.today()
    cumplio = (hoy.month, hoy.day) >= (fecha_nacimiento.month, fecha_nacimiento.day)
    return hoy.year - fecha_nacimiento.year - (0 if cumplio else 1)


def fecha_hace_anios(anios, desde=None):
    """Fecha de hace `anios` años. Si `desde` es 29 de febrero y el año de destino no es
    bisiesto, devuelve el 28 de febrero (con .replace(year=...) el panel fallaba cada 29/02)."""
    desde = desde or date.today()
    try:
        return desde.replace(year=desde.year - anios)
    except ValueError:
        return desde.replace(year=desde.year - anios, day=28)


# Una donación o solicitud cancelada queda en el historial como constancia: no se reabre.
ESTADO_CANCELADO = 'cancelada'

# Una vez en uno de estos estados el registro es histórico: ya no se puede modificar.
ESTADOS_FINALES = ('rechazada', 'completada', 'cancelada')
ESTADOS_FINALES_EVENTO = ('finalizado', 'cancelado')
