"""Обновление справочника при переходе на GigaChat без изменения истории."""
from pathlib import Path

from sqlalchemy import text


async def ensure_gigachat_method(connection):
    path = Path(__file__).resolve().parents[2] / "scripts/db/migrate_gigachat.sql"
    sql = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines()
                    if not line.lstrip().startswith("--"))
    for statement in sql.split(";"):
        if statement.strip():
            await connection.execute(text(statement))
