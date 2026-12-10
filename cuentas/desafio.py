"""Verificación por correo en el inicio de sesión: tras varios intentos fallidos se exige un código de 6 dígitos
enviado al correo de la cuenta (un bot que adivina contraseñas no lo tiene)."""

import hashlib
import hmac
import secrets
import time

from core.notificaciones import enviar_correo

UMBRAL_DESAFIO = 3          # fallos recientes del correo a partir de los cuales se pide el código
VIGENCIA_SEG = 10 * 60
MAX_INTENTOS_CODIGO = 5
SESION = 'login_desafio'


def _hash(codigo):
    return hashlib.sha256(codigo.encode()).hexdigest()


def iniciar(request, usuario):
    """Guarda el desafío en la sesión y envía el código. Propaga el error si el correo no sale."""
    codigo = str(secrets.randbelow(900000) + 100000)
    enviar_correo(usuario.email, 'Donapp – Código de verificación de inicio de sesión',
                  'cuentas/emails/codigo_login', {'nombre': usuario.nombre, 'codigo': codigo})
    request.session[SESION] = {'uid': usuario.pk, 'hash': _hash(codigo), 'expira': time.time() + VIGENCIA_SEG,
                               'intentos': 0}


def ocultar(email):
    nombre, _, dominio = email.partition('@')
    return f'{nombre[:2]}{"*" * max(len(nombre) - 2, 1)}@{dominio}'


def verificar(request, codigo):
    """Devuelve (usuario_id, None) si el código es correcto, o (None, motivo) con el porqué del rechazo."""
    d = request.session.get(SESION)
    if not d:
        return None, 'La verificación expiró. Inicia sesión de nuevo para recibir otro código.'
    if time.time() > d['expira']:
        request.session.pop(SESION, None)
        return None, 'El código venció (dura 10 minutos). Inicia sesión de nuevo para recibir otro.'
    if d['intentos'] >= MAX_INTENTOS_CODIGO:
        request.session.pop(SESION, None)
        return None, 'Demasiados códigos incorrectos. Inicia sesión de nuevo para recibir uno nuevo.'
    if not hmac.compare_digest(d['hash'], _hash((codigo or '').strip())):
        d['intentos'] += 1
        request.session[SESION] = d
        return None, f'Código incorrecto. Te quedan {MAX_INTENTOS_CODIGO - d["intentos"]} intento(s).'
    request.session.pop(SESION, None)
    return d['uid'], None
