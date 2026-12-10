"""Cargas masivas en segundo plano con progreso.

Un hilo procesa el archivo mientras el navegador consulta el avance. El estado vive en memoria del
proceso (suficiente para un servidor; con varios procesos habría que usar Redis/Celery).
Solo se permite una carga a la vez y solo quien la inició puede ver su resultado.
"""

import logging
import threading
import uuid

from django.db import close_old_connections

from . import carga

logger = logging.getLogger(__name__)
_LOCK = threading.Lock()
_TRABAJOS = {}
MAX_GUARDADOS = 20
SINCRONO = False  # las pruebas lo activan para no depender de otro hilo y otra conexión


def iniciar(hojas, actor, simular):
    total = sum(len(v) for k, v in hojas.items() if not k.startswith('?'))
    tid = uuid.uuid4().hex
    estado = {'estado': 'procesando', 'hecho': 0, 'total': total, 'usuario': actor.pk}
    with _LOCK:
        while len(_TRABAJOS) >= MAX_GUARDADOS:
            _TRABAJOS.pop(next(iter(_TRABAJOS)))
        _TRABAJOS[tid] = estado

    def avanzar(hecho, _total):
        estado['hecho'] = hecho

    def correr():
        try:
            estado['informe'] = carga.importar(hojas, actor, simular, avanzar)
            estado['hecho'] = total
            estado['estado'] = 'terminado'
        except carga.ErrorDeCarga as e:
            estado.update(estado='error', error=str(e))
        except Exception as e:  # nunca dejar el trabajo colgado
            logger.exception('Falló la carga masiva')
            estado.update(estado='error', error='La carga no se pudo completar por un problema del sistema. No se perdió nada: intenta de nuevo y, si se repite, avisa al equipo técnico.')
        finally:
            if not SINCRONO:
                close_old_connections()

    if SINCRONO:
        correr()
    else:
        threading.Thread(target=correr, daemon=True).start()
    return tid


def estado(tid, usuario):
    t = _TRABAJOS.get(tid)
    if not t or t['usuario'] != usuario.pk:
        return None
    salida = {k: v for k, v in t.items() if k != 'usuario'}
    if t['estado'] != 'procesando':
        with _LOCK:
            _TRABAJOS.pop(tid, None)  # las contraseñas temporales se entregan una sola vez
    return salida
