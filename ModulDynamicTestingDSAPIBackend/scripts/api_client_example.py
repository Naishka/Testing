"""
Пример клиента API тестирования: запускает сессию, ждёт завершения и сохраняет отчёт.

Для защищённого прокси можно задать переменную окружения BAIKAL_TOKEN.
Запуск из корня проекта:
    python scripts/api_client_example.py --objects "Эдельвейс" "Осина" --mode "no llm"
"""
import argparse
import json
import os
import time
from pathlib import Path

import httpx

BASE_URL = os.getenv("BAIKAL_API_URL", "http://127.0.0.1:5050/api/v1").rstrip("/") + "/pipeline_testing"


def main() -> None:
    parser = argparse.ArgumentParser(description="Запуск сессии динамического тестирования через API")
    parser.add_argument("--objects", nargs="+", required=True, help="Объекты флоры и фауны")
    parser.add_argument("--templates", nargs="*", default=[], help="Шаблоны с <ОФФ>; пусто — из Excel")
    parser.add_argument("--geo", nargs="*", default=[], help="Геообъекты для <Геообъект>")
    parser.add_argument("--mode", default="llm", choices=["llm", "no llm"])
    parser.add_argument("--user-id", type=int, default=1)
    parser.add_argument("--out", default="result.json", help="Куда сохранить JSON-отчёт")
    args = parser.parse_args()

    token = os.getenv("BAIKAL_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with httpx.Client(headers=headers, timeout=60.0) as client:
        response = client.post(f"{BASE_URL}/start", json={
            "mode": args.mode,
            "user_id": args.user_id,
            "assistant_name": "Байкал ЭкоБот",
            "assistant_code_name": "ecobot_v1",
            "objects": args.objects,
            "templates": args.templates,
            "geo_objects": args.geo,
        })
        response.raise_for_status()
        session_id = response.json()["session_id"]
        print(f"Сессия запущена: {session_id}")

        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            status = client.get(f"{BASE_URL}/status/{session_id}").raise_for_status().json()
            print(f"Статус: {status['status']} | Прогресс: {status['progress']}%")
            if status["status"] in ("completed", "failed"):
                break
            time.sleep(5)
        else:
            raise SystemExit(f"Превышено время ожидания сессии {session_id}")
        if status["status"] == "failed":
            raise SystemExit(status.get("error") or "Тестирование завершилось с ошибкой")

        report = client.get(f"{BASE_URL}/result/{session_id}/json").raise_for_status().json()
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Отчёт сохранён в {args.out}")


if __name__ == "__main__":
    main()
