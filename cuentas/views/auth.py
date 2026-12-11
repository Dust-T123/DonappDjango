"""Inicio y cierre de sesión, registro y recuperación de contraseña."""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordResetConfirmView, PasswordResetView
from django.contrib.messages.views import SuccessMessageMixin
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from cuentas import desafio
from cuentas.forms import DonappPasswordResetForm, DonappSetPasswordForm, RegistroForm
from cuentas.models import Usuario
from cuentas.utils import PANEL_POR_ROL, ruta_por_rol


BACKEND = 'django.contrib.auth.backends.ModelBackend'

# Límite de intentos fallidos de inicio de sesión (por correo y por IP).
MAX_INTENTOS_LOGIN = 5          # por correo

MAX_INTENTOS_IP = 30            # por IP (más alto: varias personas pueden compartir red)

VENTANA_BLOQUEO_SEG = 15 * 60


def _claves_intentos(request, email):
    ip = request.META.get('REMOTE_ADDR', '')
    return (f'login_fallos:mail:{email.lower()}', f'login_fallos:ip:{ip}')


def _bloqueado(request, email):
    clave_mail, clave_ip = _claves_intentos(request, email)
    return cache.get(clave_mail, 0) >= MAX_INTENTOS_LOGIN or cache.get(clave_ip, 0) >= MAX_INTENTOS_IP


def _registrar_fallo(request, email):
    for k in _claves_intentos(request, email):
        cache.set(k, cache.get(k, 0) + 1, VENTANA_BLOQUEO_SEG)


def _limpiar_fallos(request, email):
    cache.delete(_claves_intentos(request, email)[0])


def login_view(request):
    if request.user.is_authenticated:
        return redirect(ruta_por_rol(request.user))

    if request.method == 'POST' and 'codigo' in request.POST:
        return _verificar_desafio(request)

    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        contrasena = request.POST.get('contrasena', '')

        if not email or not contrasena:
            messages.error(request, 'El correo y la contraseña son obligatorios.')
            return render(request, 'cuentas/login.html')

        if _bloqueado(request, email):
            messages.error(request, 'Demasiados intentos fallidos. Espera unos minutos antes de volver a intentarlo.')
            return render(request, 'cuentas/login.html')

        usuario = Usuario.objects.filter(email__iexact=email).first()

        if usuario is None:
            _registrar_fallo(request, email)
            messages.error(request, 'No encontramos una cuenta con ese correo electrónico.')
        elif not usuario.is_active:
            messages.error(request, 'Tu acceso ha sido restringido por la Fundación.')
        elif usuario.rol not in PANEL_POR_ROL:
            messages.error(request, 'Tu cuenta no tiene un acceso válido. Comunícate con la Fundación.')
        elif not usuario.check_password(contrasena):
            _registrar_fallo(request, email)
            messages.error(request, 'Contraseña incorrecta. Verifica tus credenciales.')
        else:
            # check_password() ya verificó la contraseña con los hashers de settings.py (pbkdf2/bcrypt)
            # y, si el hash era antiguo, lo re-hasheó con el preferido. Los hashes crudos de Laravel
            # ($2y$) se convierten UNA vez con `manage.py normalizar_hashes_laravel`; aquí no se aceptan
            # ni hashes crudos ni contraseñas en texto plano.
            if cache.get(_claves_intentos(request, email)[0], 0) >= desafio.UMBRAL_DESAFIO:
                # Muchos fallos recientes: además de la contraseña se exige un código enviado al correo.
                try:
                    desafio.iniciar(request, usuario)
                except Exception:
                    messages.error(request, 'No pudimos enviar el código de verificación a tu correo. '
                                            'Inténtalo de nuevo en unos minutos o comunícate con la Fundación.')
                    return render(request, 'cuentas/login.html')
                messages.info(request, 'Por seguridad te enviamos un código de 6 dígitos a tu correo.')
                return render(request, 'cuentas/login.html',
                              {'desafio': True, 'correo_oculto': desafio.ocultar(usuario.email)})
            _limpiar_fallos(request, email)
            login(request, usuario, backend=BACKEND)
            # Redirección directa según el rol del usuario autenticado
            return redirect(ruta_por_rol(usuario))

    return render(request, 'cuentas/login.html')


def _verificar_desafio(request):
    uid, motivo = desafio.verificar(request, request.POST.get('codigo', ''))
    if uid is None:
        messages.error(request, motivo)
        pendiente = request.session.get(desafio.SESION)
        contexto = {}
        if pendiente:
            usuario = Usuario.objects.filter(pk=pendiente['uid']).first()
            contexto = {'desafio': True, 'correo_oculto': desafio.ocultar(usuario.email)} if usuario else {}
        return render(request, 'cuentas/login.html', contexto)
    usuario = Usuario.objects.filter(pk=uid).first()
    if usuario is None or not usuario.is_active or usuario.rol not in PANEL_POR_ROL:
        messages.error(request, 'Tu cuenta no puede iniciar sesión. Comunícate con la Fundación.')
        return render(request, 'cuentas/login.html')
    cache.delete(_claves_intentos(request, usuario.email)[0])
    login(request, usuario, backend=BACKEND)
    return redirect(ruta_por_rol(usuario))


@login_required
def login_exitoso(request):
    """Pantalla de bienvenida (SweetAlert) que redirige al panel del rol.
    Se llega por redirect para que recargar la página no reenvíe el formulario."""
    return render(request, 'cuentas/login_success.html', {
        'nombre': request.user.nombre,
        'ruta': ruta_por_rol(request.user),
    })


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, 'Sesión cerrada correctamente.')
    return redirect('login')


def registro_view(request):
    if request.user.is_authenticated:
        return redirect(ruta_por_rol(request.user))

    if request.method == 'POST':
        form = RegistroForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                with transaction.atomic():
                    Usuario.objects.create_user(
                        email=d['email'],
                        password=d['password'],
                        nombre=d['nombre'],
                        apellido=d['apellido'],
                        tipo_documento=d['tipoDocumento'],
                        num_documento=d['numDocumento'],
                        fecha_nacimiento=d['fechaNacimiento'],
                        direccion=d['direccion'],
                        telefono=d['telefono'],
                        necesidad=d['necesidad'] or None,
                        rol='donante',
                        estado='activo',
                    )
            except IntegrityError:
                # Otro registro con el mismo correo/documento llegó justo antes.
                messages.error(request, 'El correo o el número de documento ya están registrados.')
            else:
                messages.success(request, '¡Registro exitoso! Ya puedes iniciar sesión.')
                return redirect('login')
        else:
            # Igual que en Laravel: se muestra el primer error.
            primer_error = next(iter(form.errors.values()))[0]
            messages.error(request, primer_error)

    return render(request, 'cuentas/registro.html')


class DonappRecuperarView(SuccessMessageMixin, PasswordResetView):
    template_name = 'cuentas/recuperar.html'
    form_class = DonappPasswordResetForm
    email_template_name = 'cuentas/emails/recuperacion_contrasena.txt'
    html_email_template_name = 'cuentas/emails/recuperacion_contrasena.html'
    subject_template_name = 'cuentas/emails/recuperacion_asunto.txt'
    success_url = reverse_lazy('recuperar')
    # Siempre la misma respuesta (anti-enumeración de cuentas).
    success_message = 'Si el correo pertenece a una cuenta activa, recibirás las instrucciones.'


class DonappRestablecerView(SuccessMessageMixin, PasswordResetConfirmView):
    template_name = 'cuentas/restablecer.html'
    form_class = DonappSetPasswordForm
    success_url = reverse_lazy('login')
    success_message = 'Contraseña restablecida. Ya puedes iniciar sesión.'
    post_reset_login = False

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        Usuario.objects.filter(pk=form.user.pk).update(debe_cambiar_clave=False)
        return respuesta
