<#
.SYNOPSIS
    Скрипт выгружает базу данных проекта (схему и данные) в SQL-файл для переноса на другой ПК.

.DESCRIPTION
    Параметры подключения берутся из DATABASE_URL в файле .env. Скрипт находит pg_dump
    (в PATH или в "C:\Program Files\PostgreSQL\<версия>\bin"), выгружает базу в формате
    plain SQL без владельцев и прав (чтобы дамп восстанавливался под любым пользователем)
    и с командами DROP ... IF EXISTS перед созданием объектов.
    Пароль передаётся через переменную окружения PGPASSWORD и в консоль не выводится.

.PARAMETER EnvFile
    Путь к .env с DATABASE_URL. По умолчанию — .env в корне проекта.

.PARAMETER OutDir
    Каталог для дампа. По умолчанию — backups\db в корне проекта.

.PARAMETER ForDocker
    Дополнительно скопировать дамп в scripts\db\init\01_vatest.sql: контейнер postgres
    из docker-compose выполнит его при первом запуске.

.PARAMETER SchemaOnly
    Выгрузить только схему, без данных.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\db\export_db.ps1
    powershell -ExecutionPolicy Bypass -File scripts\db\export_db.ps1 -ForDocker
#>
param(
    [string]$EnvFile,
    [string]$OutDir,
    [switch]$ForDocker,
    [switch]$SchemaOnly
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "db_common.ps1")

$projectRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
if (-not $EnvFile) { $EnvFile = Join-Path $projectRoot ".env" }
if (-not $OutDir)  { $OutDir  = Join-Path $projectRoot "backups\db" }

$db = Get-DatabaseUrlFromEnv -EnvFile $EnvFile
$pgDump = Find-PgTool "pg_dump"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$suffix = if ($SchemaOnly) { "schema" } else { "full" }
$dumpFile = Join-Path $OutDir "$($db.Database)_$($suffix)_$stamp.sql"

Write-Host "Выгрузка базы '$($db.Database)' с $($db.Host):$($db.Port) ..."
$dumpArgs = @(
    "--host=$($db.Host)", "--port=$($db.Port)", "--username=$($db.User)", "--dbname=$($db.Database)",
    "--format=plain", "--encoding=UTF8", "--no-owner", "--no-privileges", "--clean", "--if-exists",
    "--file=$dumpFile"
)
if ($SchemaOnly) { $dumpArgs += "--schema-only" }

Invoke-WithPgPassword -Password $db.Password -Script { & $pgDump @dumpArgs }
if ($LASTEXITCODE -ne 0) { throw "pg_dump завершился с кодом $LASTEXITCODE" }

# pg_dump 17+ добавляет "SET transaction_timeout", которого нет в PostgreSQL 16 и ниже.
# Строка комментируется, чтобы дамп восстанавливался и на более старых серверах.
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$content = [System.IO.File]::ReadAllText($dumpFile, $utf8NoBom)
$content = $content -replace "(?m)^SET transaction_timeout", "-- SET transaction_timeout"
[System.IO.File]::WriteAllText($dumpFile, $content, $utf8NoBom)

$sizeKb = [math]::Round((Get-Item $dumpFile).Length / 1KB, 1)
Write-Host "Готово: $dumpFile ($sizeKb КБ)"

if ($ForDocker) {
    $initDir = Join-Path $PSScriptRoot "init"
    New-Item -ItemType Directory -Force -Path $initDir | Out-Null
    $dockerFile = Join-Path $initDir "01_vatest.sql"
    Copy-Item $dumpFile $dockerFile -Force
    Write-Host "Копия для Docker: $dockerFile"
}
