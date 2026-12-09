"""Datos específicos que cada tipo de categoría exige, y cómo comparar lo pedido con lo donado.

La familia se deduce del nombre de la categoría. Para agregar requisitos a una familia basta con
tocar `esquema`: formularios, pantallas y cruce con el stock lo toman de aquí.
"""

import unicodedata

CONDICION = ['Nuevo', 'Como nuevo', 'Usado en buen estado']
TIEMPO_USO = ['Sin uso', 'Menos de 1 año', 'De 1 a 3 años', 'Más de 3 años']
GENERO = ['Unisex', 'Niña / Mujer', 'Niño / Hombre']
ROPA_BEBE = ['0-3 meses', '3-6 meses', '6-9 meses', '9-12 meses', '12-18 meses', '18-24 meses']
ROPA_NINOS = ['2', '4', '6', '8', '10', '12', '14', '16']
ROPA_ADULTOS = ['XS', 'S', 'M', 'L', 'XL', 'XXL']
PANALES = ['Recién nacido', 'P', 'M', 'G', 'XG', 'XXG']
CAMAS = ['Cuna', 'Sencillo', 'Semidoble', 'Doble', 'Queen o King']


def _numeros(desde, hasta):
    return [str(n) for n in range(desde, hasta + 1)]


def _normal(texto):
    return unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode().lower()


def _campo(nombre, etiqueta, opciones, obligatorio=True):
    return {'nombre': nombre, 'etiqueta': etiqueta, 'opciones': opciones, 'obligatorio': obligatorio}


def _tallas(nombre):
    """(etiqueta, escala ordenada) de la talla o tamaño que aplica a la categoría, o None."""
    n = _normal(nombre)
    if 'panal' in n:
        return 'Talla del pañal', PANALES
    if 'calzado' in n or 'zapato' in n:
        if 'escolar' in n:
            return 'Talla de calzado', _numeros(24, 42)
        if 'adulto' in n:
            return 'Talla de calzado', _numeros(34, 46)
        return 'Talla de calzado', _numeros(18, 46)
    if 'ropa' in n or 'chaqueta' in n or 'uniforme' in n:
        if 'bebe' in n:
            return 'Talla', ROPA_BEBE
        if 'nino' in n:
            return 'Talla', ROPA_NINOS
        if 'adulto' in n:
            return 'Talla', ROPA_ADULTOS
        return 'Talla', ROPA_BEBE + ROPA_NINOS + ROPA_ADULTOS
    if any(p in n for p in ('colchon', 'cobija', 'sabana')):
        return 'Tamaño', CAMAS
    return None


def esquema(categoria, para='donacion'):
    """Campos que se piden para la categoría. `para` es 'donacion' o 'solicitud'."""
    if categoria is None:
        return []
    n = _normal(categoria.nombre)
    campos = []
    talla = _tallas(n)
    if talla:
        campos.append(_campo('talla', talla[0], talla[1]))
        if 'ropa' in n or 'calzado' in n:
            campos.append(_campo('genero', 'Género', GENERO, obligatorio=False))
    if para != 'donacion':
        return campos
    con_uso = any(p in n for p in ('mueble', 'electrodomestico', 'computador', 'portatil', 'tablet', 'telefono',
                                   'periferico', 'instrumento'))
    usable = talla and 'panal' not in n
    if con_uso or usable or any(p in n for p in ('utensilio', 'toalla', 'libro', 'literatura', 'diccionario',
                                                 'maleta', 'juguet', 'juego', 'deportivo')):
        campos.append(_campo('condicion', 'Estado del artículo', CONDICION))
    if con_uso:
        campos.append(_campo('tiempo_uso', 'Tiempo de uso', TIEMPO_USO))
    return campos


def leer(categoria, datos, para='donacion'):
    """Lee los campos `attr_*` del POST. Devuelve (atributos, error)."""
    atributos = {}
    for c in esquema(categoria, para):
        valor = str(datos.get('attr_' + c['nombre']) or '').strip()
        if not valor:
            if c['obligatorio']:
                return {}, f'Para «{categoria.nombre}» debes indicar: {c["etiqueta"].lower()}.'
            continue
        if valor not in c['opciones']:
            return {}, f'El valor de «{c["etiqueta"].lower()}» no es válido para «{categoria.nombre}».'
        atributos[c['nombre']] = valor
    return atributos, None


ETIQUETAS = {'talla': 'Talla/tamaño', 'genero': 'Género', 'condicion': 'Estado', 'tiempo_uso': 'Uso'}


def resumen(atributos):
    return ' · '.join(f'{ETIQUETAS[k]}: {v}' for k, v in (atributos or {}).items() if k in ETIQUETAS)


def comparar(categoria, pedido, ofrecido):
    """Compara lo pedido con lo que tiene el lote.

    Devuelve (nivel, orden): nivel 'exacta', 'similar' (a un paso de la talla pedida u otro género) o None.
    Lo que un lote no especifica no lo descarta (datos antiguos o cargas masivas).
    """
    pedido, ofrecido = pedido or {}, ofrecido or {}
    nivel, orden = 'exacta', 0
    quiero, hay = pedido.get('talla'), ofrecido.get('talla')
    if quiero and hay and quiero != hay:
        escala = (_tallas(categoria.nombre) or ('', []))[1] if categoria else []
        if quiero not in escala or hay not in escala:
            return None, 0
        paso = escala.index(hay) - escala.index(quiero)
        if abs(paso) != 1:
            return None, 0
        nivel, orden = 'similar', 1 if paso > 0 else 2   # primero la talla más grande: aún sirve
    genero, genero_lote = pedido.get('genero'), ofrecido.get('genero')
    if genero and genero_lote and genero != genero_lote and 'Unisex' not in (genero, genero_lote):
        nivel, orden = 'similar', max(orden, 3)
    return nivel, orden
