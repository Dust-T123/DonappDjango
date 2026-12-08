# Centro Donapp: decisiones, stock, prioridad y cargas masivas

Este documento resume cómo decide el sistema y dónde está cada pieza (para la sustentación y para mantenerlo).

## Capas (todo dentro de `core/`)

| Archivo | Responsabilidad |
|---|---|
| `decisiones.py` | **Motor de decisiones.** Evalúa cada aprobación/rechazo/cancelación y responde con *bloqueos*, *excepciones*, *avisos* e *información*. Aplica el cambio y sincroniza stock, bitácora y avisos en una transacción. |
| `stock.py` | Inventario apto/no apto, coincidencia de artículos, reservas (primero lo que vence antes), devoluciones y entregas. |
| `prioridad.py` | La prioridad solo **cuenta** si una visita domiciliaria realizada la verificó (vigencia 365 días). |
| `avisos.py` | Notificaciones dentro del sistema (no dependen del correo). |
| `guia.py` | Guía «qué hacer y cómo» según el rol y los datos reales. |
| `automatizacion.py` | Revisión automática: vencimientos, visitas de verificación, solicitudes con stock, déficit, esperas largas. |
| `carga.py` | Carga masiva e inicial desde Excel, CSV y PDF, con simulación previa; plantilla y exportaciones. |
| `analisis.py` | Consultas con filtros multicriterio, demanda frente a stock y recomendaciones. |
| `views/centro.py` | Capa JSON del panel flotante «Centro Donapp». |
| `static/assets/js/centro.js` | Interfaz del Centro y asistente de decisión dentro de los modales. |

## Reglas que el sistema aplica solo

**Solicitudes (aprobar)**
- Bloquea si no hay stock **apto** del ítem, o si no alcanza la cantidad pedida.
- Bloquea si el solicitante está inactivo o la solicitud no tiene categoría.
- La prioridad debe estar **verificada por visita**. Si no, solo un administrador puede autorizar una excepción con justificación escrita (mín. 20 caracteres) que queda en la bitácora del donante.
- Advierte (hay que confirmar): prioridad baja, solicitantes de mayor prioridad esperando el mismo ítem, reparto inequitativo según la cantidad de personas en espera, entrega que agota el stock, entregas aprobadas sin retirar, entrega reciente, rechazos previos, verificación por vencer.
- Al aprobar **reserva** unidades (FEFO); al rechazar/cancelar las **devuelve**; al completar las marca **entregadas**.

**Donaciones (aprobar)**
- Alimentos, bebidas y medicinas exigen fecha de vencimiento (categorías marcadas o detectadas por nombre).
- No se reciben vencidos. Si vence en menos de 7 días (`DONAPP_DIAS_MIN_VIGENCIA`) se aprueba solo con confirmación y entra directo a la **lista de no aptos**.
- Sin unidades no se aprueba. Un lote con unidades reservadas no se puede retirar.

**Visitas**
- Cerrar como «realizada» exige asignar la prioridad observada y una observación (mín. 20 caracteres; 40 si es urgente/alta). Eso verifica la prioridad del donante.
- Al crear una solicitud sin prioridad verificada, el sistema programa solo la visita de verificación.

**Usuarios y otras aprobaciones**
- No se desactiva al último administrador activo. Desactivar un donante con entregas pendientes pide confirmar.
- Cambiar la prioridad a mano la deja «declarada» (sin verificar) hasta una nueva visita.
- Correcciones de datos: doble control, documento duplicado bloqueado.

## Cómo confirmar un aviso
En el modal aparece el asistente de decisión con una casilla de confirmación. Sin JavaScript, el mismo guardado repetido (dentro de 10 minutos) cuenta como confirmación.

## Cargas masivas
Panel flotante → **Cargas**. Hojas/tablas: `categorias`, `usuarios`, `stock`, `donaciones`, `solicitudes` (la plantilla descargable trae los encabezados). Cada fila pasa por las mismas validaciones que los formularios. «Simular» no guarda nada. Los usuarios importados reciben una contraseña temporal que se muestra **una sola vez** (descargable en CSV). Las solicitudes entran siempre como pendientes. Los PDF deben contener tablas con texto (no imágenes escaneadas).

## Automatizaciones
Se ejecutan al abrir el Centro (máx. cada 10 min), con el botón «Ejecutar revisión» o por consola:

```
python manage.py automatizar_donapp
```

## Ajustes opcionales en `config/settings.py`
`DONAPP_DIAS_MIN_VIGENCIA` (7), `DONAPP_STOCK_BAJO` (5), `DONAPP_VIGENCIA_PRIORIDAD_DIAS` (365).
