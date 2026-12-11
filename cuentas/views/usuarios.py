"""Gestión de usuarios por el administrador y de donantes por el asistente."""

from django.contrib import messages
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from core.vistas import a_panel, primer_error
from cuentas.correcciones import procesar_correccion
from cuentas.decorators import rol_requerido
from cuentas.forms import DonanteCrearForm, DonanteEditarForm, UsuarioAdminCrearForm, UsuarioAdminEditarForm
from cuentas.models import Usuario
from cuentas.utils import PANEL_ADMIN, PANEL_ASISTENTE


@rol_requerido('administrador')
@require_POST
def usuario_crear(request):
    from paneles.centro import decisiones
    form = UsuarioAdminCrearForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel(PANEL_ADMIN, 'usuarios')
    c = form.cleaned_data
    es_donante = c['rol'] == 'donante'
    Usuario.objects.create_user(
        email=c['email'], password=c['password'], rol=c['rol'], estado=c['estado'], debe_cambiar_clave=not request.POST.get('clave_propia'),
        nombre=c['nombre'], apellido=c['apellido'], tipo_documento=c['tipoDocumento'],
        num_documento=c['numDocumento'], fecha_nacimiento=c['fechaNacimiento'], direccion=c['direccion'],
        telefono=c['telefono'],
        # necesidad / prioridad / observación solo existen para donantes (regla de la BD)
        necesidad=(c['necesidad'] or None) if es_donante else None,
        prioridad=(c['prioridad'] or None) if es_donante else None,
        observacion_visita=(c['observacion_visita'] or None) if es_donante else None)
    messages.success(request, 'Usuario creado correctamente.')
    return a_panel(PANEL_ADMIN, 'usuarios')


@rol_requerido('administrador')
@require_POST
def usuario_editar(request, pk):
    from paneles.centro import decisiones
    usuario = get_object_or_404(Usuario, pk=pk)
    form = UsuarioAdminEditarForm(request.POST, usuario=usuario)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel(PANEL_ADMIN, 'usuarios')
    c = form.cleaned_data
    if usuario.pk == request.user.pk:
        if c['rol'] != usuario.rol:
            messages.error(request, 'No puedes cambiar tu propio rol.')
            return a_panel(PANEL_ADMIN, 'usuarios')
        if c['estado'] != 'activo':
            messages.error(request, 'No puedes desactivar tu propia cuenta.')
            return a_panel(PANEL_ADMIN, 'usuarios')
        if c['password']:
            messages.error(request, 'Para cambiar tu propia contraseña usa "Mi perfil", que la confirma con un código.')
            return a_panel(PANEL_ADMIN, 'usuarios')
    # nombre / documento / fecha de nacimiento NO se editan aquí: van por solicitud de corrección.
    es_donante = c['rol'] == 'donante'
    usuario.email, usuario.telefono, usuario.direccion = c['email'], c['telefono'], c['direccion']
    usuario.rol, usuario.estado = c['rol'], c['estado']
    resultado = decisiones.decidir(request, decisiones.evaluar_usuario(
        usuario, request.user, c['estado'] if c['estado'] != usuario.estado else None,
        c['rol'] if c['rol'] != usuario.rol else None))
    if not resultado.ok:
        (messages.warning if resultado.nivel == 'warning' else messages.error)(request, resultado.mensaje)
        return a_panel(PANEL_ADMIN, 'usuarios')
    nueva_prioridad = (c['prioridad'] or None) if es_donante else None
    reinicia = nueva_prioridad != usuario.prioridad
    usuario.necesidad = (c['necesidad'] or None) if es_donante else None
    usuario.prioridad = nueva_prioridad
    if reinicia:
        usuario.prioridad_verificada_en = None
        decisiones.anotar(usuario, request.user, 'prioridad', f'Prioridad cambiada a mano por {request.user.nombre} ({nueva_prioridad or "sin prioridad"}): queda sin verificar hasta la próxima visita.')
    usuario.observacion_visita = (c['observacion_visita'] or None) if es_donante else None
    if c['password']:
        usuario.set_password(c['password'])
        usuario.debe_cambiar_clave = usuario.pk != request.user.pk and not request.POST.get('clave_propia')   # la clave la conoce el equipo: debe cambiarla
    usuario.save()
    messages.success(request, 'Usuario actualizado.' + (' La prioridad quedó SIN VERIFICAR: se confirma con una visita domiciliaria.' if reinicia and nueva_prioridad else ''))
    return a_panel(PANEL_ADMIN, 'usuarios')


@rol_requerido('administrador')
@require_POST
def usuario_toggle_estado(request, pk):
    from paneles.centro import decisiones
    if pk == request.user.pk:
        messages.error(request, 'No puedes cambiar tu propio estado.')
        return a_panel(PANEL_ADMIN, 'usuarios')
    usuario = get_object_or_404(Usuario, pk=pk)
    usuario.estado = 'inactivo' if usuario.estado == 'activo' else 'activo'
    usuario.save(update_fields=['estado'])
    messages.success(request, f'Usuario {usuario.estado} correctamente.')
    return a_panel(PANEL_ADMIN, 'usuarios')


@rol_requerido('administrador')
@require_POST
def usuario_solicitar_correccion(request, pk):
    from paneles.centro import decisiones
    return procesar_correccion(
        request, get_object_or_404(Usuario, pk=pk), a_panel(PANEL_ADMIN, 'usuarios'),
        'Solicitud de corrección enviada. Quedará pendiente de aprobación por otro administrador.')


def _donante_o_404(pk):
    from paneles.centro import decisiones
    """El asistente solo gestiona donantes/solicitantes, nunca a otro personal."""
    return get_object_or_404(Usuario, pk=pk, rol='donante')


@rol_requerido('asistente')
@require_POST
def donante_crear(request):
    from paneles.centro import decisiones
    form = DonanteCrearForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel(PANEL_ASISTENTE, 'donantes')
    c = form.cleaned_data
    Usuario.objects.create_user(
        email=c['email'], password=c['password'], rol='donante', estado='activo', debe_cambiar_clave=not request.POST.get('clave_propia'),
        nombre=c['nombre'], apellido=c['apellido'], tipo_documento=c['tipoDocumento'],
        num_documento=c['numDocumento'], fecha_nacimiento=c['fechaNacimiento'], direccion=c['direccion'],
        telefono=c['telefono'], necesidad=c['necesidad'] or None, prioridad=c['prioridad'] or None,
        observacion_visita=c['observacion_visita'] or None)
    messages.success(request, 'Donante/solicitante creado correctamente.')
    return a_panel(PANEL_ASISTENTE, 'donantes')


@rol_requerido('asistente')
@require_POST
def donante_editar(request, pk):
    from paneles.centro import decisiones
    donante = _donante_o_404(pk)
    form = DonanteEditarForm(request.POST, usuario=donante)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return a_panel(PANEL_ASISTENTE, 'donantes')
    c = form.cleaned_data
    prioridad_anterior = donante.prioridad
    nueva_prioridad = c['prioridad'] or None
    reinicia = nueva_prioridad != prioridad_anterior
    donante.email, donante.telefono, donante.direccion = c['email'], c['telefono'], c['direccion']
    donante.necesidad = c['necesidad'] or None
    donante.prioridad = nueva_prioridad
    if reinicia:
        donante.prioridad_verificada_en = None
        decisiones.anotar(
            donante, request.user, 'prioridad',
            f'Prioridad cambiada a mano por {request.user.nombre} ({nueva_prioridad or "sin prioridad"}): queda sin verificar hasta la próxima visita.'
        )
    donante.observacion_visita = c['observacion_visita'] or None
    if c['password']:
        donante.set_password(c['password'])
        donante.debe_cambiar_clave = not request.POST.get('clave_propia')
    donante.save()
    messages.success(request, 'Donante/solicitante actualizado correctamente.')
    return a_panel(PANEL_ASISTENTE, 'donantes')


@rol_requerido('asistente')
@require_POST
def donante_toggle_estado(request, pk):
    from paneles.centro import decisiones
    donante = _donante_o_404(pk)
    nuevo_estado = 'inactivo' if donante.estado == 'activo' else 'activo'
    ev = decisiones.evaluar_usuario(donante, request.user, nuevo_estado=nuevo_estado)
    resultado = decisiones.decidir(request, ev)
    if not resultado.ok:
        (messages.warning if resultado.nivel == 'warning' else messages.error)(request, resultado.mensaje)
        return a_panel(PANEL_ASISTENTE, 'donantes')
    donante.estado = nuevo_estado
    donante.save(update_fields=['estado'])
    messages.success(request, f'Donante/solicitante {donante.estado} correctamente.')
    return a_panel(PANEL_ASISTENTE, 'donantes')


@rol_requerido('asistente')
@require_POST
def donante_solicitar_correccion(request, pk):
    from paneles.centro import decisiones
    return procesar_correccion(
        request, _donante_o_404(pk), a_panel(PANEL_ASISTENTE, 'donantes'),
        'Solicitud de corrección enviada. Un administrador la revisará.')
