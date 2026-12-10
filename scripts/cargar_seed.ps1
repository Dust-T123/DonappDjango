# Carga seed_donapp.sql sin danar las tildes. OJO: borra y recarga los datos core_*.
$ErrorActionPreference = "Stop"
$c = "donapp-postgres"
$copia = "antes_seed_{0}.dump" -f (Get-Date -Format "yyyyMMdd_HHmmss")
New-Item -ItemType Directory -Force respaldos | Out-Null
docker exec $c sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" -f /tmp/antes.dump'
if ($LASTEXITCODE) { throw "No se pudo hacer la copia; no se cargo nada." }
docker cp "${c}:/tmp/antes.dump" "respaldos/$copia"
if ($LASTEXITCODE) { throw "No se pudo guardar la copia; no se cargo nada." }
docker cp seed_donapp.sql "${c}:/tmp/seed.sql"
if ($LASTEXITCODE) { throw "No se pudo copiar el seed." }
docker exec $c sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /tmp/seed.sql'
if ($LASTEXITCODE) { throw "Fallo la carga del seed." }
"Listo. Copia previa en respaldos/$copia"
