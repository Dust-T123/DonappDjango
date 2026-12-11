"""Perfil propio (donante y personal) y cambio de contraseña con código."""

import hashlib
import hmac
import secrets
import time

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.views.decorators.http import require_POST

from core.vistas import a_panel, primer_error
from cuentas.correcciones import procesar_correccion
from cuentas.decorators import rol_requerido
from cuentas.forms import ConfirmarPasswordForm, PerfilDonanteForm, PerfilPersonalForm
from cuentas.notificaciones import enviar_codigo_password
from cuentas.utils import volver_al_panel


@rol_requerido('donante')
@require_POST
def perfil_donante_actualizar(request):
    usuario = request.user
    form = PerfilDonanteForm(request.POST, usuario=usuario)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel('dashboard_usuario', 'perfil')
    c = form.cleaned_data
    usuario.email, usuario.telefono, usuario.direccion = c['email'], c['telefono'], c['direccion']
    usuario.necesidad = c['necesidad'] or None
    if c['password']:
        usuario.set_password(c['password'])
        usuario.debe_cambiar_clave = False
    usuario.save()
    if c['password']:
        update_session_auth_hash(request, usuario)  # mantiene la sesión abierta tras cambiar la clave
    messages.success(request, 'Perfil actualizado correctamente.')
    return a_panel('dashboard_usuario', 'perfil')


@rol_requerido('donante')
@require_POST
def perfil_donante_solicitar_correccion(request):
    return procesar_correccion(
        request, request.user, a_panel('dashboard_usuario', 'perfil'),
        'Tu solicitud de corrección fue enviada y quedará pendiente de aprobación por un administrador.')


CODIGO_VIGENCIA_SEG = 10 * 60

CODIGO_MAX_INTENTOS = 5


@rol_requerido('asistente', 'administrador')
@require_POST
def perfil_personal_actualizar(request):
    form = PerfilPersonalForm(request.POST, usuario=request.user)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'perfil')
    c = form.cleaned_data
    request.user.email, request.user.telefono, request.user.direccion = c['email'], c['telefono'], c['direccion']
    request.user.save()
    messages.success(request, 'Perfil actualizado.')
    return volver_al_panel(request, 'perfil')


@rol_requerido('asistente', 'administrador')
@require_POST
def perfil_personal_solicitar_correccion(request):
    return procesar_correccion(
        request, request.user, volver_al_panel(request, 'perfil'),
        'Solicitud de corrección enviada. Otro administrador la revisará.'
        if request.user.rol == 'administrador' else 'Solicitud de corrección enviada. Un administrador la revisará.')


def _hash_codigo(codigo):
    return hashlib.sha256(codigo.encode()).hexdigest()


@rol_requerido('asistente', 'administrador')
@require_POST
def perfil_enviar_codigo(request):
    """PASO 1: envía un código de 6 dígitos al correo del propio asistente."""
    codigo = str(secrets.randbelow(900000) + 100000)
    request.session['pw_codigo'] = {'hash': _hash_codigo(codigo), 'expira': time.time() + CODIGO_VIGENCIA_SEG,
                                    'intentos': 0}
    try:
        enviar_codigo_password(request.user, codigo)
    except Exception:
        request.session.pop('pw_codigo', None)
        messages.error(request, 'No se pudo enviar el código. Verifica la configuración de correo.')
        return volver_al_panel(request, 'perfil')
    messages.success(request, 'Te enviamos un código a tu correo. Ingrésalo junto con tu nueva '
                              'contraseña para confirmar el cambio.')
    return volver_al_panel(request, 'perfil')


@rol_requerido('asistente', 'administrador')
@require_POST
def perfil_confirmar_password(request):
    """PASO 2: verifica el código y aplica la nueva contraseña."""
    form = ConfirmarPasswordForm(request.POST, usuario=request.user)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'perfil')
    pendiente = request.session.get('pw_codigo')
    if not pendiente or time.time() > pendiente['expira'] or pendiente['intentos'] >= CODIGO_MAX_INTENTOS:
        request.session.pop('pw_codigo', None)
        messages.error(request, 'El código es incorrecto o ya expiró. Solicita uno nuevo.')
        return volver_al_panel(request, 'perfil')
    if not hmac.compare_digest(pendiente['hash'], _hash_codigo(form.cleaned_data['codigo'])):
        pendiente['intentos'] += 1
        request.session['pw_codigo'] = pendiente
        messages.error(request, 'El código es incorrecto o ya expiró. Solicita uno nuevo.')
        return volver_al_panel(request, 'perfil')
    request.user.set_password(form.cleaned_data['password'])
    request.user.debe_cambiar_clave = False
    request.user.save()
    update_session_auth_hash(request, request.user)
    request.session.pop('pw_codigo', None)
    messages.success(request, 'Contraseña actualizada correctamente.')
    return volver_al_panel(request, 'perfil')
