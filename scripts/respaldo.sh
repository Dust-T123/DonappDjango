#!/bin/sh
# Copia de seguridad en producción; programar a diario con cron:  0 2 * * * /ruta/scripts/respaldo.sh
set -e
mkdir -p respaldos
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U "$DB_USER" "$DB_NAME" | gzip > "respaldos/donapp_$(date +%Y%m%d_%H%M).sql.gz"
find respaldos -name '*.sql.gz' -mtime +14 -delete
