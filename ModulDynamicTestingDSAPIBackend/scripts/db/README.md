# Перенос базы данных VATest на другой ПК

Скрипты переносят **схему и все данные** PostgreSQL-базы проекта. Дамп создаётся
в формате plain SQL без владельцев и прав, поэтому восстанавливается под любым
пользователем и на PostgreSQL 15–17.

| Файл | Назначение |
|---|---|
| `export_db.ps1` | Выгрузка базы в `backups\db\<db>_full_<дата>.sql` |
| `import_db.ps1` | Создание базы и загрузка дампа на целевом ПК |
| `db_common.ps1` | Общие функции (разбор `DATABASE_URL`, поиск `pg_dump`/`psql`) |
| `init/` | Сюда кладётся дамп для автозагрузки в Docker |

Нужны утилиты PostgreSQL (`pg_dump`, `psql`, `createdb`): скрипты ищут их в `PATH`
и в `C:\Program Files\PostgreSQL\<версия>\bin`. Пароль берётся из `DATABASE_URL`
и передаётся через `PGPASSWORD`, в консоль он не выводится.

## Вариант 1. Windows + установленный PostgreSQL

1. На исходном ПК (параметры подключения берутся из `.env`):
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\db\export_db.ps1
   ```
2. Скопируйте полученный `.sql` на новый ПК.
3. На новом ПК установите PostgreSQL, пропишите в `.env` строку `DATABASE_URL` с его
   параметрами и выполните:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\db\import_db.ps1 -DumpFile VATest_full_<дата>.sql -EnvFile .env
   ```
   Без `-EnvFile` параметры задаются явно: `-DbHost localhost -Port 5432 -User postgres -DbName VATest`
   (пароль будет запрошен).

Если база с таким именем уже существует, импорт останавливается: дамп содержит
`DROP ... IF EXISTS` и перезапишет таблицы. Для осознанной перезаписи добавьте `-Force`.
В конце скрипт выводит число строк в основных таблицах для сверки с исходной базой.

## Вариант 2. Docker

1. На исходном ПК:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\db\export_db.ps1 -ForDocker
   ```
   Дамп дополнительно копируется в `scripts\db\init\01_vatest.sql`.
2. Перенесите проект вместе с `scripts\db\init\01_vatest.sql`, задайте в `.env`
   `POSTGRES_PASSWORD` (и при необходимости `POSTGRES_DB`/`POSTGRES_USER`).
3. `docker compose up -d --build` — при **первом** запуске (пустой том `pgdata`)
   контейнер postgres сам выполнит дамп. Чтобы загрузить дамп заново, удалите том:
   `docker compose down -v` (это сотрёт данные контейнерной БД).

## Только схема

`export_db.ps1 -SchemaOnly` выгружает структуру без данных, например для чистой установки.
