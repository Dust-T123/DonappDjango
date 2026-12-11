"""Rendimiento mensual y escasez (personal de la Fundación)."""

import csv
from urllib.parse import quote

from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from cuentas.decorators import rol_requerido
from paneles.centro import analisis, escasez, rendimiento, riesgo


def _mes(texto):
    hoy = timezone.localdate()
    try:
        anio, mes = (int(x) for x in (texto or '').split('-'))
        if not (2020 <= anio <= hoy.year and 1 <= mes <= 12) or (anio, mes) > (hoy.year, hoy.month):
            raise ValueError
    except ValueError:
        return hoy.year, hoy.month, bool(texto)
    return anio, mes, False


def _opciones_meses(n=12):
    hoy = timezone.localdate()
    anio, mes, salida = hoy.year, hoy.month, []
    for _ in range(n):
        salida.append((f'{anio}-{mes:02d}', f'{rendimiento.MESES[mes - 1].capitalize()} {anio}'))
        anio, mes = rendimiento.mes_anterior(anio, mes)
    return salida


def contexto_rendimiento(request, completo):
    """Datos del panel de rendimiento. `completo`=True: informe de la Fundación; False: vista operativa."""
    anio, mes, invalido = _mes(request.GET.get('mes'))
    m = rendimiento.calcular(anio, mes)
    previo = rendimiento.calcular(*rendimiento.mes_anterior(anio, mes))
    filas, cumplidas = rendimiento.evaluar(m, previo)
    ctx = {
        'rd_m': m, 'rd_filas': filas, 'rd_cumplidas': cumplidas, 'rd_total': len(filas),
        'rd_meses': _opciones_meses(), 'rd_mes': f'{anio}-{mes:02d}', 'rd_invalido': invalido,
        'rd_escasez': escasez.panorama(), 'rd_recomendaciones': analisis.recomendaciones(),
        'rd_dias_descanso': escasez.DIAS_DESCANSO, 'rd_generado': timezone.now(),
        'rd_operacion': rendimiento.operacion(), 'rd_sin_visita': riesgo.recientes(),
    }
    if completo:
        ctx['rd_resumen'] = rendimiento.redactar(m, filas, cumplidas)
        ctx['rd_detalle'] = rendimiento.detalle(m)
    return ctx


@rol_requerido('asistente', 'administrador')
def rendimiento_view(request):
    """El informe vive dentro del panel; esta ruta solo exporta el CSV (y redirige si se abre a mano)."""
    if request.GET.get('formato') != 'csv':
        panel = 'dashboard_administrador' if request.user.rol == 'administrador' else 'dashboard_asistente'
        mes = request.GET.get('mes')
        return redirect(reverse(panel) + (f'?mes={quote(mes)}' if mes else '') + '#rendimiento')
    anio, mes, _ = _mes(request.GET.get('mes'))
    m = rendimiento.calcular(anio, mes)
    previo = rendimiento.calcular(*rendimiento.mes_anterior(anio, mes))
    filas, _c = rendimiento.evaluar(m, previo)
    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="rendimiento_{anio}-{mes:02d}.csv"'
    resp.write('\ufeff')
    w = csv.writer(resp)
    w.writerow(['Indicador', 'Valor', 'Meta', 'Cumplida', 'Cambio vs mes anterior', 'Por qué'])
    for f in filas:
        w.writerow([f['nombre'], f['valor'], f['meta'], 'sí' if f['cumplida'] else 'no', f['cambio'], f['porque']])
    return resp
