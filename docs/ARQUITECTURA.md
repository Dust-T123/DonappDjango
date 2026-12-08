# Arquitectura

## Capas y dependencias

```
                  paneles        publico          <- componen varios dominios
                     |              |
        +------------+--------------+------------+
        |            |              |            |
   donaciones   solicitudes      eventos      visitas   <- dominios (independientes entre sí)
        |            |              |            |
        +--------+---+              |            |
                 |                  |            |
             categorias             |            |
                 |                  |            |
                 +------------------+------------+
                                    |
                                 cuentas                <- usuarios, roles, seguridad de acceso
                                    |
                                  core                  <- infraestructura (sin modelos)
```

Una app solo puede importar de las que tiene "debajo". Se comprueba automáticamente en
`core/tests/test_arquitectura.py` (también detecta ciclos). Las importaciones **dentro de una función** se permiten
(son "diferidas"; por ejemplo, el comando `diagnosticar_bd` de `core` usa `cuentas` solo al ejecutarse).

| App | Contiene |
|---|---|
| `core` | `layouts/app.html`, estilos y JS del sistema de diseño, `vistas.py` (ayudantes de vistas), `utils.py`, `notificaciones.py` (correo genérico), `testing.py` (ayudantes de pruebas), comandos `diagnosticar_bd` y `adoptar_migraciones_core` |
| `cuentas` | `Usuario`, `CorreccionDatos`, `decorators.py` (`rol_requerido`), `middleware.py` (sesión segura), `hashes.py`, login/registro/recuperación, perfil, gestión de usuarios y correcciones |
| `categorias` | `Categoria` |
| `donaciones` | `Donacion`, `DonacionUsuario` |
| `solicitudes` | `Solicitud` |
| `eventos` | `Evento` |
| `visitas` | `VisitaDomiciliaria`, `VisitaObservacion` |
| `paneles` | Vistas de los tres dashboards, sus plantillas (incluidas las compartidas por asistente y administrador) y su JS/CSS |
| `publico` | Inicio, términos y `api.py` |

## Convenciones

- **Rutas:** cada app declara sus URLs en su `urls.py`; `config/urls.py` solo las incluye. Los **nombres** de ruta
  (`{% url 'dashboard_usuario' %}`) son globales y no cambian al mover una vista de app.
- **Plantillas:** `<app>/templates/<app>/...` y se referencian como `'<app>/...'`.
- **Estáticos:** en la app que los usa; si los usan varias, en `core`. En las plantillas se siguen pidiendo como
  `{% static 'assets/...' %}`.
- **Tablas:** conservan el prefijo histórico `core_` (`db_table` explícito en cada modelo). No las renombres sin
  una migración pensada: el seed y las bases existentes dependen de esos nombres.
- **Pruebas:** junto a la app que prueban (`<app>/tests/`). Las de varios dominios (paneles) están en
  `paneles/tests/`; las transversales (seguridad, arquitectura, diagnóstico) en `core/tests/`.

## Cómo agregar algo nuevo

**Un campo o una regla en un modelo existente:** edita el modelo en su app, `py manage.py makemigrations <app>`,
revisa la migración y agrégale una prueba.

**Un dominio nuevo (por ejemplo, `inventario`):**

1. `py manage.py startapp inventario` y agrégalo a `INSTALLED_APPS`.
2. Modelos en `inventario/models.py`, con `db_table` explícito si quieres un nombre fijo.
3. `urls.py` propio y una línea `path('', include('inventario.urls'))` en `config/urls.py`.
4. Registra en `PERMITIDO` (`core/tests/test_arquitectura.py`) de qué apps puede depender.
5. Si debe aparecer en un dashboard, agrégalo a `paneles` (que sí puede importar de todos los dominios), no al revés.

**Qué NO hacer:** que un dominio importe de otro dominio (`donaciones` ↔ `solicitudes`), o que `core` importe de
cualquier otra app. Si dos dominios necesitan algo común, súbelo a `core` (si no tiene modelos) o a `cuentas`.

## Bases de datos existentes

Ver "Si ya tienes una base de datos creada con la versión anterior" en el `README`.
