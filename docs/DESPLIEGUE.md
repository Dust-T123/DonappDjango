# Despliegue y operación

## Arquitectura
Capas con dependencias verificadas por `core/tests/test_arquitectura.py`:
`core` → `cuentas`/`categorias` → `donaciones`/`solicitudes`/`eventos`/`visitas` → `paneles` (paneles por rol y Centro Donapp) → `publico`.

## Roles
Donante (donaciones, solicitudes, visitas), Asistente (gestión, stock, Centro Donapp) y Administrador (todo lo anterior + usuarios y correcciones).

## Producción
1. `cp .env.example .env` y edita `SECRET_KEY`, `ALLOWED_HOSTS`, `DB_PASSWORD`. Con HTTPS activo: `HTTPS=True` y `CSRF_TRUSTED_ORIGINS=https://tu-dominio`.
2. `docker compose -f docker-compose.prod.yml up -d --build` (gunicorn x3 + nginx + PostgreSQL; migra y recolecta estáticos al iniciar).
3. Datos iniciales: `docker compose -f docker-compose.prod.yml exec db psql -U $DB_USER -d $DB_NAME -f -  < seed_donapp.sql`.
4. Copia de seguridad: `docker compose -f docker-compose.prod.yml exec db pg_dump -U $DB_USER $DB_NAME > respaldo.sql` (programarla a diario).

## Pruebas
`docker exec -it donapp-contenedor python manage.py test --noinput`

## Carga masiva y escalabilidad
- Centro Donapp → Cargas: simular y luego cargar (máx. 500 filas por archivo, 5 MB), con progreso en segundo plano.
- Las tablas grandes se paginan en el servidor (25 filas).
- Límite conocido: el progreso de la carga vive en memoria del proceso; con varios procesos gunicorn usar Redis/Celery.

## Copia de seguridad desde la aplicación
El panel de administración tiene «Copia de seguridad»: una ventana permite **elegir las secciones** que se necesitan
(usuarios, categorías, donaciones, solicitudes, movimientos de stock, eventos, visitas, tickets, bitácora y avisos, correcciones)
y descarga un `.json.gz` (una por minuto y administrador; queda en el log con las secciones pedidas).

- Si una sección necesita otra para poder restaurarse (por ejemplo, donaciones necesita usuarios y categorías), se incluye sola y la ventana lo indica.
- «Quitar las contraseñas cifradas» deja la copia útil para consultar datos, pero no para restaurar accesos.
- No incluye los archivos subidos (imágenes de eventos y documentos de identidad): respáldalos aparte (`media/` y `storage_privado/`).
- Contiene datos personales: guárdala cifrada y fuera del servidor.

Restaurar en una base vacía:
`gunzip donapp_respaldo_*.json.gz && python manage.py migrate && python manage.py loaddata donapp_respaldo_*.json`.
Para respaldos programados y grandes sigue siendo preferible `pg_dump` (`scripts/respaldo.sh`).
