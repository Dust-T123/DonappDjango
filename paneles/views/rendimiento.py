"""Rendimiento mensual y escasez (personal de la Fundación)."""

import csv

from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from cuentas.decorators import rol_requerido
from paneles.centro import analisis, escasez, rendimiento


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


@rol_requerido('asistente', 'administrador')
def rendimiento_view(request):
    anio, mes, invalido = _mes(request.GET.get('mes'))
    m = rendimiento.calcular(anio, mes)
    previo = rendimiento.calcular(*rendimiento.mes_anterior(anio, mes))
    filas, cumplidas = rendimiento.evaluar(m, previo)
    if request.GET.get('formato') == 'csv':
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="rendimiento_{anio}-{mes:02d}.csv"'
        resp.write('﻿')
        w = csv.writer(resp)
        w.writerow(['Indicador', 'Valor', 'Meta', 'Cumplida', 'Cambio vs mes anterior'])
        for f in filas:
            w.writerow([f['nombre'], f['valor'], f['meta'], 'sí' if f['cumplida'] else 'no', f['cambio']])
        return resp
    return render(request, 'paneles/rendimiento.html', {
        'm': m, 'filas': filas, 'cumplidas': cumplidas, 'total_metas': len(filas),
        'resumen': rendimiento.redactar(m, filas, cumplidas), 'meses': _opciones_meses(),
        'mes_actual': f'{anio}-{mes:02d}', 'mes_invalido': invalido,
        'escasez': escasez.panorama(), 'recomendaciones': analisis.recomendaciones(),
        'dias_descanso': escasez.DIAS_DESCANSO, 'generado': timezone.now(),
    })
