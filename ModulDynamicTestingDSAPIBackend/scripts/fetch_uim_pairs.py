"""Клиент выгрузки Baikal для запуска из системы классификаторов."""
import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import UUID

API_PREFIX = "/api/v1/pipeline_testing"
FORMAT_VERSION = "uim-mva/1"


def fetch_pairs(base_url, source, source_id, token=None):
    """Получить полный документ УИМ МВА за один запрос."""
    route = f"datasets/runs/{source_id}" if source == "dataset" else f"result/{source_id}"
    url = f"{base_url.rstrip('/')}{API_PREFIX}/{route}/uim"
    request = Request(url, headers={"Accept": "application/json"})
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload["format_version"] != FORMAT_VERSION:
        raise ValueError(f"Формат выгрузки {payload['format_version']} не поддерживается")
    info = payload["source"]
    if info["kind"] != source or info["id"] != str(source_id):
        raise ValueError("Получена выгрузка другого запуска")
    if not isinstance(payload["items"], list) or payload.get("next_offset") is not None:
        raise ValueError("Сервер не вернул полный набор пар")
    return payload


def confirmed_classes(references, pairs):
    """Подготовить строки text/class только для фраз с подтверждённой меткой."""
    labels = {}
    for reference in references:
        text, label = reference["text"].strip(), reference["class"].strip()
        if not text or not label:
            raise ValueError("Подтверждённая разметка должна содержать непустые text и class")
        key = " ".join(text.casefold().split())
        if key in labels and labels[key] != label:
            raise ValueError(f"Для фразы «{text}» указаны разные классы")
        labels[key] = label

    result = []
    emitted = set()
    for pair in pairs:
        text = pair["question"]
        key = " ".join(text.casefold().split())
        if pair.get("review_status") == "rejected" or key in emitted or key not in labels:
            continue
        emitted.add(key)
        result.append({"text": text, "class": labels[key]})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="Базовый адрес Baikal, например http://localhost:3000")
    parser.add_argument("source", choices=("dataset", "session"))
    parser.add_argument("source_id", type=UUID)
    parser.add_argument("--split", choices=("train", "validation", "test"),
                        help="Получить только указанную часть размеченного набора")
    parser.add_argument("--classifier-reference", type=Path,
                        help="JSON с подтверждёнными строками text/class для выгрузки классификатора")
    args = parser.parse_args()
    base = urlsplit(args.base_url)
    if base.scheme not in ("http", "https") or not base.hostname or base.username is not None or base.query or base.fragment:
        parser.error("Укажите базовый HTTP(S)-адрес без логина, query и fragment")
    if args.split and args.source != "dataset":
        parser.error("--split применяется только к размеченным наборам")

    try:
        payload = fetch_pairs(args.base_url, args.source, args.source_id, os.environ.get("BAIKAL_API_TOKEN"))
        if args.split:
            payload["items"] = [pair for pair in payload["items"] if pair.get("split") == args.split]
        if args.classifier_reference:
            references = json.loads(args.classifier_reference.read_text(encoding="utf-8-sig"))
            result = confirmed_classes(references, payload["items"])
            if not result:
                raise ValueError("В выбранной выгрузке нет вопросов с подтверждённым классом")
        else:
            result = payload
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(1, f"Выгрузка не получена — {exc}\n")

    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
