"""Ayudantes compartidos por las pruebas de todas las apps (no se usan en producción)."""

import io
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile


def _png():
    from PIL import Image
    buffer = io.BytesIO()
    Image.new('RGB', (2, 2), 'red').save(buffer, 'PNG')
    return buffer.getvalue()


PNG = _png()


def archivo(nombre='c.png', contenido=PNG, tipo='image/png'):
    return SimpleUploadedFile(nombre, contenido, content_type=tipo)


def crear_usuario(email, rol='donante', **extra):
    from cuentas.models import Usuario
    datos = dict(nombre='Ana María', apellido='Pérez', tipo_documento='CC', num_documento=email.split('@')[0],
                 fecha_nacimiento=date(1990, 1, 1), direccion='Calle 1 # 2-3', telefono='3001234567', estado='activo')
    datos.update(extra)
    return Usuario.objects.create_user(email=email, password='Clave123*', rol=rol, **datos)


def crear_usuario_con_clave(email='ana@correo.com', rol='donante', estado='activo', clave='Clave-Segura-9', **extra):
    from cuentas.models import Usuario
    datos = dict(
        nombre='Ana', apellido='Gómez', tipo_documento='CC',
        num_documento=email.split('@')[0] + '12345', fecha_nacimiento=date(1990, 1, 1),
        direccion='Calle 1 # 2-3', telefono='3001234567', rol=rol, estado=estado,
    )
    datos.update(extra)
    return Usuario.objects.create_user(email=email, password=clave, **datos)
