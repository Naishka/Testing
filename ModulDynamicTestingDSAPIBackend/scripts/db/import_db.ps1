<#
.SYNOPSIS
    Скрипт восстанавливает базу данных проекта из SQL-дампа, созданного export_db.ps1.

.DESCRIPTION
    Скрипт создаёт базу (если её нет) и выполняет дамп через psql с ON_ERROR_STOP,
    поэтому любая ошибка прерывает восстановление. Если база уже существует,
    скрипт останавливается: дамп содержит DROP ... IF EXISTS и перезапишет таблицы.
    Чтобы восстановить поверх существующей базы, передайте -Force.

    Пароль берётся из параметра -EnvFile (DATABASE_URL целевой машины), из переменной
    PGPASSWORD или запрашивается интерактивно.

.PARAMETER DumpFile
    Путь к SQL-файлу дампа.

.PARAMETER EnvFile
    .env целевой машины: из DATABASE_URL берутся хост, порт, пользователь, пароль и имя базы.
    Если не указан, используются параметры -DbHost/-Port/-User/-DbName.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\db\import_db.ps1 -DumpFile backups\db\VATest_full_20261016.sql -EnvFile .env
    powershell -ExecutionPolicy Bypass -File scripts\db\import_db.ps1 -DumpFile dump.sql -DbHost localhost -Port 5432 -User postgres -DbName VATest
#>
param(
    [Parameter(Mandatory)] [string]$DumpFile,
    [string]$EnvFile,
    [string]$DbHost = "localhost",
    [string]$Port = "5432",
    [string]$User = "postgres",
    [string]$DbName = "VATest",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "db_common.ps1")

if (-not (Test-Path $DumpFile)) { throw "Файл дампа $DumpFile не найден" }

$password = $env:PGPASSWORD
if ($EnvFile) {
    $db = Get-DatabaseUrlFromEnv -EnvFile $EnvFile
    $DbHost, $Port, $User, $DbName, $password = $db.Host, $db.Port, $db.User, $db.Database, $db.Password
}
if (-not $password) {
    $secure = Read-Host "Пароль пользователя $User" -AsSecureString
    $password = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
}

$psql = Find-PgTool "psql"
$createdb = Find-PgTool "createdb"
$conn = @("--host=$DbHost", "--port=$Port", "--username=$User")

# Запрос для контроля: число строк в основных таблицах после восстановления
$countSql = @"
SELECT 'users' AS table_name, count(*) FROM users
UNION ALL SELECT 'virtual_assistants', count(*) FROM virtual_assistants
UNION ALL SELECT 'test_sessions', count(*) FROM test_sessions
UNION ALL SELECT 'test_cases', count(*) FROM test_cases
UNION ALL SELECT 'validation_checks', count(*) FROM validation_checks;
"@

Invoke-WithPgPassword -Password $password -Script {
    $exists = & $psql @conn --dbname=postgres --tuples-only --no-align `
        --command="SELECT 1 FROM pg_database WHERE datname = '$DbName'"
    if ($LASTEXITCODE -ne 0) { throw "Не удалось подключиться к PostgreSQL на ${DbHost}:${Port}" }

    if ("$exists".Trim() -eq "1") {
        if (-not $Force) {
            throw "База '$DbName' уже существует. Восстановление перезапишет её таблицы; повторите с -Force, если это нужно."
        }
        Write-Host "База '$DbName' существует, восстановление поверх неё (-Force)."
    }
    else {
        Write-Host "Создание базы '$DbName' ..."
        & $createdb @conn --encoding=UTF8 --template=template0 $DbName
        if ($LASTEXITCODE -ne 0) { throw "createdb завершился с кодом $LASTEXITCODE" }
    }

    Write-Host "Загрузка дампа $DumpFile ..."
    & $psql @conn --dbname=$DbName --set=ON_ERROR_STOP=1 --quiet --file=$DumpFile | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "psql завершился с кодом $LASTEXITCODE — восстановление прервано" }

    Write-Host "Число строк в основных таблицах:"
    & $psql @conn --dbname=$DbName --command=$countSql
}
Write-Host "Готово. Укажите в .env: DATABASE_URL=postgresql+asyncpg://${User}:<пароль>@${DbHost}:${Port}/${DbName}"
