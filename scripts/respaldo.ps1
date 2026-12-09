# Copia de seguridad de la base de datos (desarrollo). Uso: .\scripts\respaldo.ps1
$ruta = "respaldos"; New-Item -ItemType Directory -Force $ruta | Out-Null
$archivo = "$ruta\donapp_$(Get-Date -Format yyyyMMdd_HHmm).sql"
docker exec donapp-postgres pg_dump -U postgres Donapp | Out-File -Encoding utf8 $archivo
Write-Host "Respaldo creado: $archivo"
# Restaurar: Get-Content $archivo | docker exec -i donapp-postgres psql -U postgres -d Donapp
