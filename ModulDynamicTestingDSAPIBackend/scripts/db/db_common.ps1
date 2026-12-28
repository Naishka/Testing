# Общие функции для export_db.ps1 и import_db.ps1. Файл подключается через dot-sourcing.

function Get-DatabaseUrlFromEnv {
    <#
        Функция читает DATABASE_URL из .env и разбирает его на части.
        Поддерживается формат postgresql[+asyncpg]://user:password@host:port/database.
    #>
    param([Parameter(Mandatory)] [string]$EnvFile)

    if (-not (Test-Path $EnvFile)) { throw "Файл $EnvFile не найден" }
    $line = Get-Content $EnvFile -Encoding UTF8 | Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } | Select-Object -First 1
    if (-not $line) { throw "В $EnvFile нет переменной DATABASE_URL" }

    $url = ($line -split '=', 2)[1].Trim().Trim('"').Trim("'")
    if ($url -notmatch '^postgres(?:ql)?(?:\+\w+)?://(?<user>[^:@/]+)(?::(?<pass>[^@]*))?@(?<host>[^:/]+)(?::(?<port>\d+))?/(?<db>[^?\s]+)') {
        throw "Не удалось разобрать DATABASE_URL (ожидается postgresql+asyncpg://user:pass@host:port/db)"
    }
    return [pscustomobject]@{
        User     = [uri]::UnescapeDataString($Matches.user)
        Password = [uri]::UnescapeDataString($Matches.pass)
        Host     = $Matches.host
        Port     = $(if ($Matches.port) { $Matches.port } else { "5432" })
        Database = $Matches.db
    }
}

function Find-PgTool {
    <#
        Функция возвращает путь к утилите PostgreSQL (pg_dump, psql, createdb).
        Сначала ищет в PATH, затем в самой новой версии из "C:\Program Files\PostgreSQL".
    #>
    param([Parameter(Mandatory)] [string]$Name)

    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $candidates = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\$Name.exe" -ErrorAction SilentlyContinue |
        Sort-Object { [int]($_.Directory.Parent.Name -replace '\D', '') } -Descending
    if ($candidates) { return $candidates[0].FullName }
    throw "Утилита $Name не найдена. Установите PostgreSQL или добавьте его каталог bin в PATH."
}

function Invoke-WithPgPassword {
    <#
        Функция выполняет блок кода с паролем в переменной PGPASSWORD и затем
        восстанавливает её прежнее значение, чтобы пароль не оставался в окружении.
    #>
    param([string]$Password, [Parameter(Mandatory)] [scriptblock]$Script)

    $previous = $env:PGPASSWORD
    try {
        if ($Password) { $env:PGPASSWORD = $Password }
        & $Script
    }
    finally {
        $env:PGPASSWORD = $previous
    }
}
