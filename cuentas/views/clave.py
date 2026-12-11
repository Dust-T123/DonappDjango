"""Cambio obligatorio de la contraseña temporal en el primer ingreso."""

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render


@login_required
def cambiar_clave_inicial(request):
    if not request.user.debe_cambiar_clave:
        return redirect('login_exitoso')
    form = PasswordChangeForm(request.user, request.POST or None)
    for campo, texto in (('old_password', 'Contraseña temporal'), ('new_password1', 'Nueva contraseña'),
                         ('new_password2', 'Repite la nueva contraseña')):
        form.fields[campo].label = texto
    if request.method == 'POST' and form.is_valid():
        if form.cleaned_data['new_password1'] == form.cleaned_data['old_password']:
            form.add_error('new_password1', 'La nueva contraseña debe ser distinta de la temporal.')
        else:
            usuario = form.save(commit=False)
            usuario.debe_cambiar_clave = False
            usuario.save()
            update_session_auth_hash(request, usuario)
            messages.success(request, 'Listo, tu contraseña quedó actualizada.')
            return redirect('login_exitoso')
    return render(request, 'cuentas/cambiar_clave.html', {'form': form})
