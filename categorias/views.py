"""Gestión de categorías."""

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from categorias.forms import CategoriaForm
from categorias.models import Categoria
from core.vistas import a_panel, primer_error
from cuentas.decorators import rol_requerido
from cuentas.utils import PANEL_ADMIN, volver_al_panel


@rol_requerido('asistente', 'administrador')
@require_POST
def categoria_crear(request):
    form = CategoriaForm(request.POST)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'categorias')
    Categoria.objects.create(nombre=form.cleaned_data['nombre_categoria'], creado_por=request.user)
    messages.success(request, 'Categoría creada.')
    return volver_al_panel(request, 'categorias')


@rol_requerido('asistente', 'administrador')
@require_POST
def categoria_editar(request, pk):
    categoria = get_object_or_404(Categoria, pk=pk)
    form = CategoriaForm(request.POST, excluir_pk=categoria.pk)
    if not form.is_valid():
        messages.error(request, primer_error(form))
        return volver_al_panel(request, 'categorias')
    categoria.nombre = form.cleaned_data['nombre_categoria']
    categoria.save()
    messages.success(request, 'Categoría actualizada.')
    return volver_al_panel(request, 'categorias')


@rol_requerido('administrador')
@require_POST
def categoria_eliminar(request, pk):
    categoria = get_object_or_404(
        Categoria.objects.annotate(d=Count('donaciones', distinct=True), s=Count('solicitudes', distinct=True)), pk=pk)
    if categoria.d or categoria.s:
        messages.error(request, 'No se puede eliminar una categoría que tiene donaciones o solicitudes asociadas.')
        return a_panel(PANEL_ADMIN, 'categorias')
    categoria.delete()
    messages.success(request, 'Categoría eliminada.')
    return a_panel(PANEL_ADMIN, 'categorias')
