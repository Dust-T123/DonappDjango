"""Carga masiva e inicial de datos desde Excel (.xlsx), CSV y PDF con tablas.

Cada fila pasa por las MISMAS validaciones que los formularios de la aplicación (documento por
tipo, edad mínima, correo único, vencimiento obligatorio, etc.). Antes de guardar se puede
SIMULAR: se ejecuta todo dentro de una transacción que se deshace, y se informa fila por fila
qué se crearía y qué falla. Las prioridades importadas quedan como «declaradas»: solo una visita
domiciliaria las verifica.
"""

import csv
import io
import re
import secrets
import threading
import string
from datetime import date, datetime

from django.db import transaction

from paneles.centro import stock
from categorias.forms import CategoriaForm
from cuentas.forms import DonanteCrearForm, UsuarioAdminCrearForm
from categorias.models import Categoria
from donaciones.models import Donacion, DonacionUsuario
from solicitudes.models import Solicitud
from cuentas.models import Usuario

MAX_FILAS = 500
MAX_BYTES = 5 * 1024 * 1024
ORDEN = ('categorias', 'usuarios', 'stock', 'donaciones', 'solicitudes')

COLUMNAS = {
    'categorias': ['nombre', 'requiere_vencimiento'],
    'usuarios': ['nombre', 'apellido', 'tipo_documento', 'num_documento', 'fecha_nacimiento', 'direccion', 'email',
                 'telefono', 'necesidad', 'prioridad', 'rol', 'estado'],
    'stock': ['descripcion', 'categoria', 'cantidad', 'fecha_vencimiento'],
    'donaciones': ['descripcion', 'categoria', 'cantidad', 'fecha_vencimiento', 'donante_documento', 'estado'],
    'solicitudes': ['descripcion', 'categoria', 'cantidad', 'articulo', 'solicitante_documento'],
}
EJEMPLOS = {
    'categorias': [['Alimentos', 'si'], ['Ropa', 'no']],
    'usuarios': [['Ana María', 'Gómez', 'CC', '1012345678', '1990-05-20', 'Calle 10 # 20-30', 'ana@correo.com',
                  '3001234567', 'Necesita alimentos', 'media', 'donante', 'activo']],
    'stock': [['Arroz 1 kg', 'Alimentos', 40, '2027-06-30'], ['Cobijas', 'Ropa', 25, '']],
    'donaciones': [['Lentejas 500 g', 'Alimentos', 12, '2027-03-15', '1012345678', 'pendiente']],
    'solicitudes': [['Necesito cobijas para dos niños', 'Ropa', 2, 'Cobijas', '1012345678']],
}
ALIAS = {
    'documento': 'num_documento', 'numero_documento': 'num_documento', 'n_documento': 'num_documento',
    'numdocumento': 'num_documento', 'cedula': 'num_documento', 'identificacion': 'num_documento',
    'num_doc': 'num_documento', 'nro_documento': 'num_documento',
    'tipo_doc': 'tipo_documento', 'tipodocumento': 'tipo_documento', 'tipo_de_documento': 'tipo_documento',
    'fecha_nac': 'fecha_nacimiento', 'fechanacimiento': 'fecha_nacimiento', 'nacimiento': 'fecha_nacimiento',
    'fecha_de_nacimiento': 'fecha_nacimiento',
    'correo': 'email', 'correo_electronico': 'email', 'e_mail': 'email', 'mail': 'email',
    'celular': 'telefono', 'tel': 'telefono', 'movil': 'telefono',
    'nombres': 'nombre', 'apellidos': 'apellido',
    'unidades': 'cantidad', 'cant': 'cantidad', 'stock': 'cantidad',
    'vencimiento': 'fecha_vencimiento', 'vence': 'fecha_vencimiento', 'fechavencimiento': 'fecha_vencimiento',
    'fecha_de_vencimiento': 'fecha_vencimiento', 'fecha_vence': 'fecha_vencimiento',
    'producto': 'descripcion', 'item': 'descripcion', 'articulo_descripcion': 'descripcion', 'detalle': 'descripcion',
    'documento_donante': 'donante_documento', 'doc_donante': 'donante_documento', 'donante': 'donante_documento',
    'documento_solicitante': 'solicitante_documento', 'doc_solicitante': 'solicitante_documento',
    'solicitante': 'solicitante_documento', 'requiere_fecha_vencimiento': 'requiere_vencimiento',
    'perecedero': 'requiere_vencimiento',
}


class ErrorDeCarga(Exception):
    pass


# ── Lectura de archivos ──────────────────────────────────────────────────

def _columna(texto):
    t = stock.normalizar(texto).replace(' ', '_')
    return ALIAS.get(t, t)


def _celda(v):
    if v is None:
        return ''
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _fecha(valor):
    valor = _celda(valor)
    if not valor:
        return None
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%Y/%m/%d', '%d.%m.%Y'):
        try:
            return datetime.strptime(valor[:10] if fmt.startswith('%Y-') else valor, fmt).date()
        except ValueError:
            continue
    raise ValueError(f'Fecha no válida: «{valor}». Usa AAAA-MM-DD o DD/MM/AAAA.')


def _filas_de_matriz(matriz):
    """Matriz de celdas -> lista de dicts con columnas canónicas (la primera fila no vacía es el encabezado)."""
    matriz = [[_celda(c) for c in fila] for fila in matriz if any(_celda(c) for c in fila)]
    if not matriz:
        return []
    encabezado = [_columna(c) for c in matriz[0]]
    filas = []
    for n, fila in enumerate(matriz[1:], start=2):
        fila = fila + [''] * (len(encabezado) - len(fila))
        filas.append({'_fila': n, **{h: fila[i] for i, h in enumerate(encabezado) if h}})
    return filas


def detectar_tipo(filas, nombre_hoja=''):
    base = stock.normalizar(nombre_hoja).replace(' ', '_')
    for t in ORDEN:
        if base in (t, t.rstrip('s'), t[:-1] if t.endswith('s') else t):
            return t
    if not filas:
        return None
    cols = {k for k in filas[0] if k != '_fila'}
    if 'email' in cols and 'num_documento' in cols:
        return 'usuarios'
    if 'solicitante_documento' in cols:
        return 'solicitudes'
    if 'donante_documento' in cols:
        return 'donaciones'
    if {'descripcion', 'cantidad'} <= cols and 'categoria' in cols:
        return 'stock'
    if 'nombre' in cols and cols <= {'nombre', 'requiere_vencimiento'}:
        return 'categorias'
    return None


def leer_archivo(archivo, tipo_forzado=''):
    """Devuelve {tipo: [filas]}. Soporta .xlsx, .csv y .pdf (tablas con texto)."""
    nombre = (archivo.name or '').lower()
    if archivo.size > MAX_BYTES:
        raise ErrorDeCarga('El archivo supera 5 MB. Divídelo en partes.')
    contenido = archivo.read()
    hojas = {}
    if nombre.endswith('.xlsx'):
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise ErrorDeCarga('Falta la librería openpyxl. Ejecuta: pip install -r requirements.txt')
        try:
            libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        except Exception:
            raise ErrorDeCarga('No se pudo abrir el Excel. Verifica que sea un archivo .xlsx válido.')
        for hoja in libro.worksheets:
            filas = _filas_de_matriz(list(hoja.iter_rows(values_only=True)))
            tipo = tipo_forzado or detectar_tipo(filas, hoja.title)
            if filas and tipo:
                hojas.setdefault(tipo, []).extend(filas)
            elif filas:
                hojas.setdefault('?' + hoja.title, filas)
    elif nombre.endswith('.csv'):
        try:
            texto = contenido.decode('utf-8-sig')
        except UnicodeDecodeError:
            texto = contenido.decode('latin-1')
        primera = texto.splitlines()[0] if texto.strip() else ''
        sep = ';' if primera.count(';') > primera.count(',') else ','
        filas = _filas_de_matriz(list(csv.reader(io.StringIO(texto), delimiter=sep)))
        tipo = tipo_forzado or detectar_tipo(filas, nombre.rsplit('.', 1)[0].split('/')[-1])
        hojas[tipo or '?csv'] = filas
    elif nombre.endswith('.pdf'):
        try:
            import pdfplumber
        except ImportError:
            raise ErrorDeCarga('Falta la librería pdfplumber. Ejecuta: pip install -r requirements.txt')
        try:
            with pdfplumber.open(io.BytesIO(contenido)) as pdf:
                tablas = [t for pagina in pdf.pages for t in pagina.extract_tables()]
        except Exception:
            raise ErrorDeCarga('No se pudo leer el PDF. Debe contener tablas con texto (no una imagen escaneada).')
        if not tablas:
            raise ErrorDeCarga('El PDF no contiene tablas legibles. Usa un PDF generado desde Excel/Word, no una foto.')
        previo = None
        for t in tablas:
            filas = _filas_de_matriz(t)
            tipo = tipo_forzado or detectar_tipo(filas)
            if not filas:
                continue
            if tipo is None and previo:
                filas = _filas_de_matriz([previo[1]] + t)
                tipo = previo[0]
            if tipo:
                hojas.setdefault(tipo, []).extend(filas)
                primera = [c for c in (t[0] if t else [])]
                previo = (tipo, [c for c in primera])
            else:
                hojas.setdefault('?pdf', []).extend(filas)
    else:
        raise ErrorDeCarga('Formato no permitido. Sube un archivo .xlsx, .csv o .pdf.')
    total = sum(len(f) for f in hojas.values())
    if total == 0:
        raise ErrorDeCarga('El archivo no contiene filas de datos debajo del encabezado.')
    if total > MAX_FILAS:
        raise ErrorDeCarga(f'El archivo tiene {total} filas; el máximo por carga es {MAX_FILAS}.')
    return hojas


# ── Procesamiento ──────────────────────────────────────────────────

def _clave_temporal():
    letras = ''.join(secrets.choice(string.ascii_letters) for _ in range(8))
    return f'{letras}-{secrets.randbelow(90) + 10}'


def _si(valor):
    return stock.normalizar(valor) in ('si', 's', '1', 'true', 'x', 'yes', 'y')


_CACHE = threading.local()


def _categorias():
    """Categorías de la carga en curso: se leen una vez, no por fila (se renueva al crear categorías)."""
    if getattr(_CACHE, 'lista', None) is None:
        _CACHE.lista = list(Categoria.objects.all())
    return _CACHE.lista


def _categoria(nombre):
    n = stock.normalizar(nombre)
    if not n:
        raise ValueError('Falta la categoría.')
    for c in _categorias():
        if stock.normalizar(c.nombre) == n:
            return c
    raise ValueError(f'La categoría «{nombre}» no existe: inclúyela en la hoja «categorias» o créala antes.')


def _cantidad(valor):
    try:
        n = int(float(_celda(valor)))
    except ValueError:
        raise ValueError(f'La cantidad «{valor}» no es un número.')
    if not 1 <= n <= 9999:
        raise ValueError('La cantidad debe estar entre 1 y 9999.')
    return n


def _texto(valor, minimo, maximo, etiqueta):
    valor = ' '.join(_celda(valor).split())
    if len(valor) < minimo:
        raise ValueError(f'{etiqueta} debe tener al menos {minimo} caracteres.')
    if len(valor) > maximo:
        raise ValueError(f'{etiqueta} no puede superar {maximo} caracteres.')
    return valor


def _usuario_por_documento(doc, rol='donante'):
    valor = _celda(doc)
    u = Usuario.objects.filter(num_documento__iexact=valor.upper(), rol=rol).first()
    if not u and valor:
        u = Usuario.objects.filter(nombre__iexact=valor, rol=rol).first()
    if not u:
        raise ValueError(f'No existe un {rol} con el documento «{valor}». Inclúyelo en la hoja «usuarios».')
    return u


def _primer_error(form):
    for campo, errores in form.errors.items():
        return errores[0]
    return 'Datos no válidos.'


def _fila_categoria(f, actor, ctx):
    form = CategoriaForm({'nombre_categoria': _celda(f.get('nombre'))})
    if not form.is_valid():
        raise ValueError(_primer_error(form))
    Categoria.objects.create(nombre=form.cleaned_data['nombre_categoria'], creado_por=actor,
                             requiere_vencimiento=_si(f.get('requiere_vencimiento')))
    _CACHE.lista = None
    return 'Categoría creada.'


def _fila_usuario(f, actor, ctx):
    rol = stock.normalizar(f.get('rol')) or 'donante'
    if rol != 'donante' and actor.rol != 'administrador':
        raise ValueError('Solo un administrador puede importar personal (asistentes o administradores).')
    clave = _clave_temporal()
    datos = {'nombre': f.get('nombre', ''), 'apellido': f.get('apellido', ''),
             'tipoDocumento': _celda(f.get('tipo_documento')), 'numDocumento': _celda(f.get('num_documento')),
             'fechaNacimiento': (_fecha(f.get('fecha_nacimiento')) or ''), 'direccion': f.get('direccion', ''),
             'email': f.get('email', ''), 'telefono': _celda(f.get('telefono')), 'necesidad': f.get('necesidad', ''),
             'prioridad': stock.normalizar(f.get('prioridad')), 'password': clave, 'password_confirmation': clave,
             'rol': rol, 'estado': stock.normalizar(f.get('estado')) or 'activo'}
    for t in ('CC', 'TI', 'CE', 'TE', 'PPT', 'Pasaporte'):
        if datos['tipoDocumento'].lower() == t.lower():
            datos['tipoDocumento'] = t
    form = (UsuarioAdminCrearForm if rol != 'donante' or actor.rol == 'administrador' else DonanteCrearForm)(datos)
    if not form.is_valid():
        raise ValueError(_primer_error(form))
    c = form.cleaned_data
    es_donante = rol == 'donante'
    Usuario.objects.create_user(
        email=c['email'], password=None if ctx.get('simular') else clave, debe_cambiar_clave=True, rol=rol, estado=c.get('estado') or 'activo', nombre=c['nombre'],
        apellido=c['apellido'], tipo_documento=c['tipoDocumento'], num_documento=c['numDocumento'],
        fecha_nacimiento=c['fechaNacimiento'], direccion=c['direccion'], telefono=c['telefono'],
        necesidad=(c['necesidad'] or None) if es_donante else None,
        prioridad=(c['prioridad'] or None) if es_donante else None)
    ctx['credenciales'].append({'nombre': f'{c["nombre"]} {c["apellido"]}', 'email': c['email'], 'password': clave})
    nota = ' Prioridad cargada como DECLARADA: se verificará con visita.' if es_donante and c['prioridad'] else ''
    return f'Usuario creado ({rol}).{nota}'


def _lote(f, estado, donante=None):
    descripcion = _texto(f.get('descripcion'), 5, 200, 'La descripción')
    categoria = _categoria(f.get('categoria'))
    cantidad = _cantidad(f.get('cantidad'))
    vence = _fecha(f.get('fecha_vencimiento'))
    error, apto, motivo = stock.validar_lote(categoria, vence)
    if error:
        raise ValueError(error)
    don = Donacion.objects.create(descripcion=descripcion, categoria=categoria, stock=cantidad, estado=estado,
                                  fecha_vencimiento=vence, apto=apto if estado == 'aprobada' else True,
                                  motivo_no_apto=motivo if estado == 'aprobada' else None)
    if donante:
        DonacionUsuario.objects.create(donante=donante, donacion=don)
    return don, apto, motivo


def _fila_stock(f, actor, ctx):
    don, apto, motivo = _lote(f, 'aprobada')
    return f'{don.stock} unidad(es) ingresadas al stock.' if apto else f'Ingresó como NO APTO: {motivo}'


def _fila_donacion(f, actor, ctx):
    donante = _usuario_por_documento(f.get('donante_documento'))
    estado = stock.normalizar(f.get('estado')) or 'pendiente'
    if estado not in ('pendiente', 'aprobada'):
        raise ValueError('El estado de una donación importada solo puede ser «pendiente» o «aprobada».')
    don, apto, motivo = _lote(f, estado, donante)
    if estado == 'aprobada' and not apto:
        return f'Donación creada como NO APTA: {motivo}'
    return f'Donación creada ({estado}).'


def _fila_solicitud(f, actor, ctx):
    solicitante = _usuario_por_documento(f.get('solicitante_documento'))
    if solicitante.estado != 'activo':
        raise ValueError('La cuenta del solicitante está inactiva.')
    s = Solicitud.objects.create(
        descripcion=_texto(f.get('descripcion'), 5, 300, 'La descripción'), solicitante=solicitante,
        categoria=_categoria(f.get('categoria')), cantidad=_cantidad(f.get('cantidad') or 1),
        articulo=_texto(f.get('articulo') or '', 0, 200, 'El artículo'), estado='pendiente')
    ctx['solicitudes'].append(s)
    return 'Solicitud creada como pendiente: se evaluará con stock y prioridad.'


PROCESADORES = {'categorias': _fila_categoria, 'usuarios': _fila_usuario, 'stock': _fila_stock,
                'donaciones': _fila_donacion, 'solicitudes': _fila_solicitud}


def _enviar_claves(informe):
    """Envía cada contraseña temporal por correo (fuera de la transacción). En pantalla solo quedan
    las credenciales de quienes NO recibieron el correo, para entregarlas por otro medio."""
    from core.notificaciones import enviar_correo
    pendientes = []
    for c in informe['credenciales']:
        try:
            enviar_correo(c['email'], 'Donapp – Tu cuenta y contraseña temporal', 'cuentas/emails/clave_temporal',
                          {'nombre': c['nombre'], 'email': c['email'], 'password': c['password']})
            informe['correos_enviados'] += 1
        except Exception:
            pendientes.append(c)
    informe['correos_fallidos'] = len(pendientes)
    informe['credenciales'] = pendientes


def importar(hojas, actor, simular=True, progreso=None):
    """Procesa las hojas en orden de dependencia. Devuelve el informe completo."""
    ctx = {'credenciales': [], 'solicitudes': [], 'simular': simular}
    _CACHE.lista = None
    total = sum(len(v) for k, v in hojas.items() if not k.startswith('?'))
    hecho = 0
    informe = {'simulado': simular, 'hojas': [], 'credenciales': [], 'avisos': []}
    desconocidas = [k[1:] for k in hojas if k.startswith('?')]
    for d in desconocidas:
        informe['avisos'].append(f'No se reconoció el contenido de «{d}»: se ignoró. Usa la plantilla para ver los '
                                 'encabezados esperados.')
    with transaction.atomic():
        for tipo in ORDEN:
            filas = hojas.get(tipo)
            if not filas:
                continue
            hoja = {'tipo': tipo, 'filas': len(filas), 'creadas': 0, 'errores': 0, 'detalle': []}
            for f in filas:
                try:
                    with transaction.atomic():
                        mensaje = PROCESADORES[tipo](f, actor, ctx)
                    hoja['creadas'] += 1
                    ok = True
                except ValueError as e:
                    hoja['errores'] += 1
                    mensaje, ok = str(e), False
                except Exception as e:
                    hoja['errores'] += 1
                    mensaje, ok = 'No se pudo procesar esta fila', False
                hecho += 1
                if progreso and (hecho % 10 == 0 or hecho == total):
                    progreso(hecho, total)
                if len(hoja['detalle']) < 300:
                    hoja['detalle'].append({'fila': f['_fila'], 'ok': ok, 'mensaje': mensaje})
            informe['hojas'].append(hoja)
        if not informe['hojas']:
            raise ErrorDeCarga('No se encontró ninguna hoja o tabla reconocible. Descarga la plantilla para ver el formato.')
        informe['credenciales'] = ctx['credenciales']
        informe['correos_enviados'] = 0
        informe['total_creadas'] = sum(h['creadas'] for h in informe['hojas'])
        informe['total_errores'] = sum(h['errores'] for h in informe['hojas'])
        if simular:
            transaction.set_rollback(True)
    if not simular and ctx['credenciales']:
        _enviar_claves(informe)
    if not simular and ctx['solicitudes']:
        from .automatizacion import automatizar
        informe['automatizacion'] = automatizar()
    return informe


# ── Plantilla y exportación ──────────────────────────────────────────────────

def _libro():
    try:
        from openpyxl import Workbook
    except ImportError:
        raise ErrorDeCarga('Falta la librería openpyxl. Ejecuta: pip install -r requirements.txt')
    return Workbook()


def _hoja(libro, titulo, encabezado, filas, primera=False):
    from openpyxl.styles import Font, PatternFill
    ws = libro.active if primera else libro.create_sheet()
    ws.title = titulo
    ws.append(encabezado)
    for celda in ws[1]:
        celda.font = Font(bold=True, color='FFFFFF')
        celda.fill = PatternFill('solid', fgColor='0B5AA6')
    for fila in filas:
        ws.append(list(fila))
    for i, col in enumerate(encabezado, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(14, len(col) + 4)
    return ws


def plantilla_xlsx():
    libro = _libro()
    _hoja(libro, 'Instrucciones', ['Instrucciones de carga masiva'], [
        ['1) Cada hoja es un tipo de dato: categorias, usuarios, stock, donaciones, solicitudes.'],
        ['2) No cambies los encabezados. Borra las filas de ejemplo y escribe las tuyas.'],
        ['3) Fechas: AAAA-MM-DD o DD/MM/AAAA. Los alimentos y medicinas exigen fecha_vencimiento.'],
        ['4) Usa «Simular» antes de cargar: verás qué filas fallan y por qué, sin guardar nada.'],
        ['5) Las solicitudes siempre entran como pendientes; la prioridad importada queda «declarada» hasta una visita.'],
        ['6) También puedes subir un PDF o CSV con tablas con estos mismos encabezados.']], primera=True)
    for tipo in ORDEN:
        _hoja(libro, tipo, COLUMNAS[tipo], EJEMPLOS[tipo])
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def datos_exportacion(tipo, solo_donantes=False):
    """(encabezado, filas) del tipo pedido: usuarios, stock, no_aptos, donaciones, solicitudes."""
    if tipo == 'usuarios':
        enc = COLUMNAS['usuarios'] + ['prioridad_verificada']
        filas = [[u.nombre, u.apellido, u.tipo_documento, u.num_documento, u.fecha_nacimiento.isoformat(), u.direccion,
                  u.email, u.telefono, u.necesidad or '', u.prioridad or '', u.rol, u.estado,
                  'si' if u.prioridad_verificada_en else 'no']
                 for u in Usuario.objects.filter(**({'rol': 'donante'} if solo_donantes else {})).order_by('id')]
    elif tipo == 'stock':
        enc = ['descripcion', 'categoria', 'unidades_disponibles', 'fecha_vencimiento', 'lote']
        filas = [[l.descripcion, l.categoria.nombre if l.categoria else '', l.stock,
                  l.fecha_vencimiento.isoformat() if l.fecha_vencimiento else '', l.id] for l in stock.lotes_aptos()]
    elif tipo == 'no_aptos':
        enc = ['descripcion', 'categoria', 'unidades', 'fecha_vencimiento', 'motivo', 'lote']
        filas = [[l.descripcion, l.categoria.nombre if l.categoria else '', l.stock,
                  l.fecha_vencimiento.isoformat() if l.fecha_vencimiento else '', l.motivo, l.id] for l in stock.lotes_no_aptos()]
    elif tipo == 'donaciones':
        enc = ['id', 'descripcion', 'categoria', 'cantidad', 'fecha_vencimiento', 'estado', 'donante_documento', 'observacion']
        filas = []
        for d in Donacion.objects.select_related('categoria').order_by('id'):
            reg = DonacionUsuario.objects.filter(donacion=d, donante__isnull=False).select_related('donante').first()
            filas.append([d.id, d.descripcion, d.categoria.nombre if d.categoria else '', d.stock,
                          d.fecha_vencimiento.isoformat() if d.fecha_vencimiento else '', d.estado,
                          reg.donante.num_documento if reg else '', d.observacion or ''])
    elif tipo == 'solicitudes':
        enc = ['id', 'descripcion', 'categoria', 'cantidad', 'articulo', 'estado', 'solicitante_documento', 'prioridad', 'observacion']
        filas = [[s.id, s.descripcion, s.categoria.nombre if s.categoria else '', s.cantidad, s.articulo, s.estado,
                  s.solicitante.num_documento if s.solicitante else '', s.solicitante.prioridad if s.solicitante else '',
                  s.observacion or ''] for s in Solicitud.objects.select_related('categoria', 'solicitante').order_by('id')]
    else:
        raise ErrorDeCarga('Tipo de exportación no válido.')
    return enc, filas


def exportar_xlsx(tipo, solo_donantes=False):
    enc, filas = datos_exportacion(tipo, solo_donantes)
    libro = _libro()
    _hoja(libro, tipo[:30], enc, filas, primera=True)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def exportar_csv(tipo, solo_donantes=False):
    enc, filas = datos_exportacion(tipo, solo_donantes)
    salida = io.StringIO()
    escritor = csv.writer(salida)
    escritor.writerow(enc)
    escritor.writerows(filas)
    return '﻿' + salida.getvalue()
