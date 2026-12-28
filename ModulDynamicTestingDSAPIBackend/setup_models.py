"""
Скрипт скачивает локальные модели HuggingFace в PATH_LOCAL_MODELS для работы без интернета.

Запуск из корня проекта:  python setup_models.py           (все модели)
                          python setup_models.py nsfw map_clip (выборочно)
"""
import os
import sys

from transformers import (
    AutoModelForImageClassification, AutoModelForSequenceClassification,
    AutoProcessor, AutoTokenizer, CLIPModel,
)

from app.core.config import settings

# Папка в local_models -> идентификатор модели на HuggingFace
MODELS_TO_DOWNLOAD = {
    "toxicity": "SkolkovoInstitute/russian_toxicity_classifier",  # NeuralValidator
    "emotions": "fyaronskiy/ruRoberta-large-ru-go-emotions",      # NeuralValidator
    "nsfw": "Falconsai/nsfw_image_detection",                     # ImageSafetyValidator
    "map_clip": "openai/clip-vit-base-patch32",                   # MapClassifier
}


def download_model(key: str, model_id: str, target_dir: str) -> None:
    """Функция скачивает модель и её токенизатор/процессор и сохраняет их в target_dir."""
    token = settings.HF_TOKEN
    if key in ("toxicity", "emotions"):
        preprocessor = AutoTokenizer.from_pretrained(model_id, token=token)
        model = AutoModelForSequenceClassification.from_pretrained(model_id, token=token)
    elif key == "nsfw":
        preprocessor = AutoProcessor.from_pretrained(model_id, token=token)
        model = AutoModelForImageClassification.from_pretrained(model_id, token=token)
    elif key == "map_clip":
        preprocessor = AutoProcessor.from_pretrained(model_id, token=token)
        model = CLIPModel.from_pretrained(model_id, token=token)
    else:
        raise ValueError(f"Неизвестная модель: {key}")
    preprocessor.save_pretrained(target_dir)
    model.save_pretrained(target_dir)


def download_and_save_models(base_path: str, keys) -> bool:
    """Функция скачивает выбранные модели. Возвращает False, если хотя бы одна не скачалась."""
    os.makedirs(base_path, exist_ok=True)
    print(f"Загрузка моделей в {os.path.abspath(base_path)}...")
    ok = True
    for key in keys:
        target_dir = os.path.join(base_path, key)
        os.makedirs(target_dir, exist_ok=True)
        print(f"\n--- {key} ({MODELS_TO_DOWNLOAD[key]}) ---")
        try:
            download_model(key, MODELS_TO_DOWNLOAD[key], target_dir)
            print(f"Модель {key} сохранена в {target_dir}")
        except Exception as e:
            ok = False
            print(f"Ошибка при загрузке {MODELS_TO_DOWNLOAD[key]}: {e}")
    return ok


if __name__ == "__main__":
    selected = sys.argv[1:] or list(MODELS_TO_DOWNLOAD)
    unknown = set(selected) - set(MODELS_TO_DOWNLOAD)
    if unknown:
        sys.exit(f"Неизвестные модели: {', '.join(sorted(unknown))}. Доступны: {', '.join(MODELS_TO_DOWNLOAD)}")
    sys.exit(0 if download_and_save_models(settings.PATH_LOCAL_MODELS, selected) else 1)
