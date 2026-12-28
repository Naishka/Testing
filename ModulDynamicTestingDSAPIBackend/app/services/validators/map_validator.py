from .selection import active
from typing import Any, Dict, List, Optional

from app.core.constants import MODE_NO_LLM
from app.services.clients.bot_response import extract_answer_text
from .base import BaseValidator

# Сколько карт из одного ответа проверяется (CLIP и LLM-проверки дорогие)
MAX_MAPS_PER_RESPONSE = 1


class MapValidator(BaseValidator):
    """
    Валидатор картографических ответов.

    Проверяет работоспособность ссылок на 2ГИС/Google/Яндекс, определяет провайдера,
    подтверждает через CLIP, что изображение действительно карта, и в режиме "llm"
    оценивает, соответствует ли карта вопросу.
    """

    def __init__(self, img_checker, map_classifier, map_semantic, text_checker):
        self.img_checker = img_checker
        self.classifier = map_classifier
        self.semantic = map_semantic
        self.text_checker = text_checker

    def _default_checks(self) -> Dict[str, Any]:
        check = self._create_check
        return {
            "gisLinkValidity": check("FAIL", "Работоспособность ГИС-ссылок", "Отсутствуют"),
            "mapProvider": check("INFO", "Тип сервиса", "Не определен"),
            "visualMapConfirmation": check("SKIPPED", "Визуальная валидация карты", "N/A"),
            "geoContextLlm": check("SKIPPED", "Гео-контекстное соответствие", "Пропущено"),
        }

    async def _check_map(self, url: str, geo_link: Optional[Dict[str, Any]], query: str,
                         bot_res: Dict[str, Any], mode: str) -> Dict[str, Any]:
        check = self._create_check
        checks = self._default_checks()

        if geo_link:
            checks["gisLinkValidity"] = check(
                "PASS" if geo_link["is_valid"] else "FAIL", "Работоспособность ГИС-ссылок",
                "Ок" if geo_link["is_valid"] else "Битая",
            )
            checks["mapProvider"] = check("INFO", "Тип сервиса", geo_link["provider"])
        else:
            checks["gisLinkValidity"] = check("SKIPPED", "Работоспособность ГИС-ссылок", "Не гео-формат")
            checks["mapProvider"] = check("INFO", "Тип сервиса", "N/A")

        # Визуальная проверка возможна, только если по URL лежит изображение
        if not (await self.img_checker.validate_url_and_size(url))["is_valid"]:
            checks["visualMapConfirmation"] = check("SKIPPED", "Визуальная валидация карты", "Пропуск (не изображение)")
            checks["geoContextLlm"] = check("SKIPPED", "Гео-контекстное соответствие", "Пропуск")
            return checks

        map_res = await self.classifier.is_it_a_map(url) if active("visualMapConfirmation") else {"is_passed": True}
        checks["visualMapConfirmation"] = check(
            "PASS" if map_res["is_passed"] else "FAIL", "Визуальная валидация карты",
            "Карта подтверждена" if map_res["is_passed"] else "Это не карта", map_res.get("details"),
        )

        if mode != MODE_NO_LLM and active("geoContextLlm"):
            context_res = await self.semantic.validate_map_context(query, extract_answer_text(bot_res), url)
            checks["geoContextLlm"] = self._create_llm_check(
                context_res, "Гео-контекстное соответствие", "Соответствует", "Не соответствует",
            )
        return checks

    async def validate(self, template: str, query: str, bot_res: Dict[str, Any], mode: str,
                       obj_name: str = "") -> List[Dict[str, Any]]:
        if not any(active(key) for key in ['gisLinkValidity', 'mapProvider', 'visualMapConfirmation', 'geoContextLlm']):
            return [self._scenario(template, query, None, bot_res, self._default_checks())]
        result_block = bot_res.get("result") or {}
        geo_links = await self.img_checker.check_geo_links(bot_res.get("static_map") or bot_res)
        img_urls = self.img_checker.extract_image_urls(bot_res)

        if not geo_links and not img_urls:
            return [self._scenario(template, query, {"info": "Нет карт", "result": result_block},
                                   bot_res, self._default_checks())]

        # Гео-ссылки и картинки объединяются: одну и ту же карту проверяем и технически, и визуально
        all_urls = list(dict.fromkeys([g["url"] for g in geo_links] + img_urls))
        results = []
        for idx, url in enumerate(all_urls[:MAX_MAPS_PER_RESPONSE]):
            geo_link = next((g for g in geo_links if g["url"] == url), None)
            checks = await self._check_map(url, geo_link, query, bot_res, mode)
            info = {"info": f"Карта {idx + 1} из {len(all_urls)}: {url}", "result": result_block}
            results.append(self._scenario(template, query, info, bot_res, checks))
        return results
