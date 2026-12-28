from sqlalchemy import text

from app.core.database import AsyncSessionLocal


async def claim_attempt(attempt_id, assistant_name):
    async with AsyncSessionLocal.begin() as db:
        return bool(await db.scalar(text(
            "INSERT INTO dynamic_launch_attempts (id, assistant_name) VALUES (:id, :name) "
            "ON CONFLICT (id) DO NOTHING RETURNING id"
        ), {"id": attempt_id, "name": assistant_name}))


async def reject_attempt(attempt_id, status_code, message):
    async with AsyncSessionLocal.begin() as db:
        await db.execute(text(
            "UPDATE dynamic_launch_attempts SET status_code = :status, message = :message WHERE id = :id"
        ), {"id": attempt_id, "status": status_code, "message": message})


async def get_attempt(attempt_id):
    async with AsyncSessionLocal() as db:
        return (await db.execute(text(
            "SELECT a.status_code, a.message, s.id AS session_id, s.status AS session_status "
            "FROM dynamic_launch_attempts a LEFT JOIN test_sessions s ON s.id = a.id "
            "WHERE a.id = :id"
        ), {"id": attempt_id})).mappings().one_or_none()


async def list_rejected_attempts():
    async with AsyncSessionLocal() as db:
        return (await db.execute(text(
            "SELECT a.id AS attempt_id, a.assistant_name, a.started_at, a.message "
            "FROM dynamic_launch_attempts a WHERE a.status_code IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM test_sessions s WHERE s.id = a.id)"
        ))).mappings().all()


async def ensure_launch_schema(connection):
    await connection.execute(text("""
        CREATE TABLE IF NOT EXISTS dynamic_launch_attempts (
            id uuid PRIMARY KEY,
            assistant_name text NOT NULL,
            started_at timestamptz NOT NULL DEFAULT now(),
            status_code integer,
            message text
        )
    """))
    # Startup runs with one FastAPI worker. Existing claimed but unlinked starts
    # cannot still be running after the previous process exited.
    await connection.execute(text("""
        UPDATE dynamic_launch_attempts a
        SET status_code = 503, message = 'Сервер остановился до регистрации сессии'
        WHERE a.status_code IS NULL AND NOT EXISTS (SELECT 1 FROM test_sessions s WHERE s.id = a.id)
    """))
