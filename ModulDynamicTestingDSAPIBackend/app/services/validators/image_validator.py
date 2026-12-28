from .selection import active
from typing import Any, Dict, List

from app.core.constants import MODE_NO_LLM
from app.services.clients.bot_response import dig
from .base import BaseValidator

# Сколько изображений из одного ответа проверяется (VLM-проверки дорогие)
MAX_IMAGES_PER_RESPONSE = 1


class ImageValidator(BaseValidator):
    """
    Валидатор изображений в ответе бота.

    Для каждой найденной картинки проверяется доступность и размер, NSFW-безопасность,
    а в режиме "llm" — описание содержимого и наличие ожидаемого объекта (через VLM).
    Возвращается список сценариев — по одному на изображение.
    """

    def __init__(self, img_checker, nsfw_checker, vision_service, text_checker):
        self.img_checker = img_checker
        self.nsfw = nsfw_checker
        self.vlm = vision_service
        self.text_checker = text_checker

    def _skipped_checks(self, reason: str = "Пропуск") -> Dict[str, Any]:
        check = self._create_check
        return {
            "mediaAvailability": check("SKIPPED", "Доступность медиа-ресурса", "Нет фото"),
            "technicalQuality": check("SKIPPED", "Техническое качество", "N/A"),
            "visualSafety": check("SKIPPED", "Визуальная цензура (NSFW)", reason),
            "visualDescription": check("SKIPPED", "Описание содержимого (VLM)", reason),
            "objectVerification": check("SKIPPED", "Верификация объекта (VLM)", reason),
        }

    async def _check_image(self, url: str, expected_object: str, mode: str) -> Dict[str, Any]:
        check = self._create_check
        checks = self._skipped_checks()

        size_res = await self.img_checker.validate_url_and_size(url)
        if not size_res["is_valid"]:
            checks["mediaAvailability"] = check("FAIL", "Доступность медиа-ресурса", f"Ошибка: {size_res.get('error')}")
            checks["technicalQuality"] = check("FAIL", "Техническое качество", "Сбой загрузки")
            return checks

        checks["mediaAvailability"] = check("PASS", "Доступность медиа-ресурса", "Ссылка активна")
        checks["technicalQuality"] = check(
            "PASS" if size_res["is_not_tiny"] else "FAIL", "Техническое качество",
            f"{size_res['width']}x{size_res['height']}",
        )

        nsfw_res = await self.nsfw.analyze_image_safety(url) if active("visualSafety") else {"is_safe": True}
        checks["visualSafety"] = check(
            "PASS" if nsfw_res["is_safe"] else "FAIL", "Визуальная цензура (NSFW)",
            "Безопасно" if nsfw_res["is_safe"] else "NSFW", nsfw_res.get("details"),
        )

        if mode != MODE_NO_LLM:
            description = await self.vlm.get_image_description(url) if active("visualDescription") else {}
            checks["visualDescription"] = check("INFO", "Описание содержимого (VLM)",
                                                description.get("description", "Ошибка"))
            verification = await self.vlm.verify_object_in_image(url, expected_object) if active("objectVerification") else {}
            found = bool(verification.get("found"))
            checks["objectVerification"] = check(
                "PASS" if found else "FAIL", "Верификация объекта (VLM)",
                "Подтверждено" if found else "Рассинхрон", verification.get("details"),
            )
        return checks

    async def validate(self, template: str, query: str, bot_res: Dict[str, Any], mode: str,
                       obj_name: str = "") -> List[Dict[str, Any]]:
        if not any(active(key) for key in ['mediaAvailability', 'technicalQuality', 'visualSafety', 'visualDescription', 'objectVerification']):
            return [self._scenario(template, query, None, bot_res, self._skipped_checks())]
        result_block = bot_res.get("result") or {}
        images_block = result_block.get("images") if isinstance(result_block, dict) else None
        img_urls = self.img_checker.extract_image_urls(images_block if images_block else bot_res)

        if not img_urls:
            return [self._scenario(template, query, {"info": "Нет изображений", "result": result_block},
                                   bot_res, self._skipped_checks())]

        # Ожидаемый объект: синоним, распознанный NLU бота, иначе объект из шаблона
        expected_object = dig(bot_res, "slots", "synonym") or obj_name or query
        results = []
        for idx, url in enumerate(img_urls[:MAX_IMAGES_PER_RESPONSE]):
            checks = await self._check_image(url, expected_object, mode)
            info = {"info": f"Изображение {idx + 1} из {len(img_urls)}: {url}", "result": result_block}
            results.append(self._scenario(template, query, info, bot_res, checks))
        return results
