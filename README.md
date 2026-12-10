# DonappDjango

Plataforma de donaciones (Django + PostgreSQL) para la fundación CES Waldorf, Ciudad Bolívar.

## Qué hace Donapp

- Tres paneles según quién ingresa; cada persona ve solo lo suyo y el sistema no menciona los demás perfiles.
- Donaciones, solicitudes de ayuda, stock por lotes, eventos y visitas domiciliarias, con filtros y paginación.
- **Rendimiento del mes** dentro del panel del equipo (resumen redactado, metas, ítems entregados y recibidos, y el porqué de cada cifra). El equipo de apoyo ve una versión operativa: lo que hay por hacer hoy.
- **Turno justo** cuando muchas personas piden lo mismo (prioridad verificada, descanso, antigüedad y cupo parejo).
- **Mi granito de arena**: cada persona ve su aporte del mes, con los ítems donados o recibidos.
- **Copia de seguridad** por secciones, con aviso al administrador cuando toca hacerla y por qué.
- Carga masiva en segundo plano con progreso, claves temporales por correo, código por correo tras varios intentos fallidos, centro de ayuda y tickets de soporte.

## Con Docker (recomendado)

Necesitas Docker Desktop, Git y el archivo `.env` (pídelo al equipo; nunca se sube al repositorio).

```powershell
git clone https://github.com/Dust-T123/DonappDjango.git
cd DonappDjango
git checkout Emi
docker compose up -d --build
.\scripts\cargar_seed.ps1     # solo con una base nueva: borra y recarga los datos de ejemplo
```

Abrir <http://localhost:8000/>. No uses `docker compose down -v`: borra la base de datos.
El `.env` usa `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `EMAIL_*` y `SOPORTE_EMAIL`;
si una clave lleva el signo `$`, escríbelo como `$$`. Para producción mira `docs/DESPLIEGUE.md`.

## Requisitos (sin Docker)

- Python 3.13
- Git
- PostgreSQL (incluye `psql`) y, opcionalmente, pgAdmin
- Archivo `.env` con los datos de conexión (no está en el repositorio; pídelo al equipo)

## Puesta en marcha en un computador nuevo

Todos los comandos son para PowerShell, desde la carpeta del proyecto.

### 1. Clonar y entrar a la rama de trabajo

```powershell
git clone https://github.com/Dust-T123/DonappDjango.git
cd DonappDjango
git checkout <tu-rama>
```

### 2. Entorno virtual y dependencias

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Si PowerShell bloquea la activación:
`Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`

### 3. Archivo `.env`

Copia el `.env` a la raíz del proyecto (junto a `manage.py`). Debe llamarse exactamente `.env`
y contener los datos de tu PostgreSQL local (nombre de la BD, usuario, contraseña, host y puerto).

### 4. Crear la base de datos vacía

En pgAdmin: clic derecho en **Databases → Create → Database**, con el mismo nombre que
el `.env` (por ejemplo `Donapp`). O por consola:

```powershell
& "C:\Program Files\PostgreSQL\<version>\bin\psql.exe" -U postgres -c "CREATE DATABASE \"Donapp\";"
```

### 5. Crear las tablas

```powershell
py manage.py migrate
```

### 6. Cargar los datos iniciales

```powershell
& "C:\Program Files\PostgreSQL\<version>\bin\psql.exe" -U postgres -d Donapp -f seed_donapp.sql
```

Ajusta `<version>` a la carpeta que exista en `C:\Program Files\PostgreSQL`.
El script se puede volver a ejecutar cuando quieras: borra los datos de las tablas `core_*`
y los vuelve a cargar.

Con Docker en Windows **no** uses `Get-Content seed_donapp.sql | docker exec ...`: PowerShell
daña las tildes (`Tel??fonos`). Usa `powershell -ExecutionPolicy Bypass -File scripts\cargar_seed.ps1`.

### 7. Ejecutar

```powershell
py manage.py runserver
```

Abrir <http://127.0.0.1:8000/>.

## Usuarios de prueba

| Rol           | Correo                    | Contraseña             |
|---------------|---------------------------|------------------------|
| Administrador | emisantvega@gmail.com     | la de Emily            |
| Administrador | duvantimote16@gmail.com   | la de Duvan            |
| Donante       | pepito@correo.com         | `pepito`               |
| Asistente     | asistente@correo.com      | `asistente`            |

Los datos de ejemplo incluyen 42 categorías, 2 eventos, 2 donaciones, 2 solicitudes y 1 visita domiciliaria.

## Estructura del proyecto

El código está dividido en apps por dominio. Cada una tiene sus propios modelos, formularios, vistas, URLs,
plantillas, archivos estáticos, migraciones y pruebas.

| App | Responsabilidad |
|---|---|
| `core` | Infraestructura compartida: plantilla base, diseño, utilidades, correo genérico. **No tiene modelos ni depende de otras apps.** |
| `cuentas` | Usuarios y roles, inicio de sesión, registro, recuperación de contraseña, seguridad de sesión, correcciones de datos personales |
| `categorias` | Categorías de donaciones y solicitudes |
| `donaciones` | Donaciones y su relación con el donante |
| `solicitudes` | Solicitudes de ayuda |
| `eventos` | Eventos de la fundación |
| `visitas` | Visitas domiciliarias y su bitácora |
| `paneles` | Los tres dashboards (donante, asistente, administrador): reúnen datos de varios dominios |
| `publico` | Página de inicio, términos y la API pública (`/api/...`) |

Las apps solo pueden depender de las que están "debajo" (una prueba lo verifica). Detalle, diagrama y guía para
agregar funcionalidades en [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md).

## Si ya tienes una base de datos creada con la versión anterior

La versión anterior tenía una sola app (`core`). Las tablas **conservan su nombre** (`core_usuario`, ...), así que
no se mueve ningún dato; solo hay que avisarle a Django que las migraciones iniciales de las apps nuevas ya
están aplicadas. Haz primero una copia de seguridad de la base y luego:

```powershell
py manage.py adoptar_migraciones_core --dry-run   # solo informa
py manage.py adoptar_migraciones_core
py manage.py migrate
```

Si la base es nueva no hace falta: basta con `py manage.py migrate`. Si el comando dice que faltan migraciones
de `core`, primero pon la base al día con el código anterior (`git checkout <commit anterior>` y `py manage.py migrate`).

## Pruebas

```powershell
py manage.py test                    # todas
py manage.py test cuentas            # solo una app
```

Las pruebas de `core/tests/test_arquitectura.py` hacen fallar la ejecución si una app importa de una capa que no debe.

## Notas

- Django usa las tablas `core_*` (el prefijo es histórico: las apps ya no se llaman `core`, pero las tablas
  conservan el nombre para no tocar los datos). Las tablas sin ese prefijo (`usuario`, `categoria`, ...) vienen
  de un volcado antiguo de PostgreSQL y **no se usan**; no hace falta restaurarlo.
- Nunca subas el `.env` al repositorio.
- Antes de empezar a trabajar: `git pull origin <tu-rama>`. Al terminar:
  `git add .`, `git commit -m "mensaje"`, `git push origin <tu-rama>`.

## Problemas frecuentes

- `InconsistentMigrationHistory ... admin.0001_initial is applied before its dependency cuentas.0001_initial`:
  la base viene de la versión anterior; ejecuta primero `py manage.py adoptar_migraciones_core` (ver arriba).
- `No module named 'xxx'`: el entorno virtual no está activo o faltan dependencias
  (`pip install -r requirements.txt`).
- `password authentication failed`: la contraseña del `.env` no coincide con la de tu PostgreSQL.
- La página muestra `+0` y no hay usuarios: falta el paso 6 (cargar `seed_donapp.sql`).
