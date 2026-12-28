-- Run once after migrate_labeled_datasets.sql. Existing IDs keep their settings.
BEGIN;
LOCK TABLE launch_configurations IN SHARE ROW EXCLUSIVE MODE;

CREATE TEMP TABLE baikal_presets ON COMMIT DROP AS
SELECT id, kind, name, parameters
FROM jsonb_to_recordset($presets$
[
  {
    "id": 1,
    "kind": "generation",
    "name": "Быстрая генерация",
    "parameters": {
      "mode": "phrases",
      "name": "Быстрая генерация",
      "seed": 42,
      "actions": [
        {
          "id": "describe",
          "case": "loct",
          "forms": [
            "Расскажи",
            "Сообщи"
          ],
          "modality": "text",
          "preposition": "о",
          "punctuation": "."
        },
        {
          "id": "information",
          "case": "loct",
          "forms": [
            "Что известно"
          ],
          "modality": "text",
          "preposition": "о",
          "punctuation": "?"
        },
        {
          "id": "show",
          "case": "accs",
          "forms": [
            "Покажи",
            "Отобрази"
          ],
          "modality": "image",
          "preposition": "",
          "punctuation": "."
        },
        {
          "id": "appearance",
          "case": "nomn",
          "forms": [
            "Как выглядит"
          ],
          "modality": "image",
          "preposition": "",
          "punctuation": "?"
        },
        {
          "id": "location",
          "case": "nomn",
          "forms": [
            "Где встречается"
          ],
          "modality": "map",
          "preposition": "",
          "punctuation": "?"
        },
        {
          "id": "map",
          "case": "accs",
          "forms": [
            "Покажи",
            "Отобрази"
          ],
          "modality": "map",
          "preposition": "на карте",
          "punctuation": "."
        }
      ],
      "objects": [
        {
          "name": "шиповник",
          "aliases": []
        },
        {
          "name": "кипрей узколистный",
          "aliases": []
        },
        {
          "name": "нимфоцветник щитолистный",
          "aliases": []
        },
        {
          "name": "можжевельник",
          "aliases": []
        },
        {
          "name": "княжик сибирский",
          "aliases": []
        },
        {
          "name": "черника обыкновенная",
          "aliases": []
        },
        {
          "name": "рододендрон даурский",
          "aliases": []
        },
        {
          "name": "прострел",
          "aliases": []
        },
        {
          "name": "мак голостебельный",
          "aliases": []
        },
        {
          "name": "лилия саранка",
          "aliases": []
        }
      ],
      "templates": [
        {
          "id": "describe",
          "case": "loct",
          "text": "Расскажи о {object}{attributes}.",
          "modality": "text",
          "alternate": "О {object}{attributes} расскажи."
        },
        {
          "id": "information",
          "case": "loct",
          "text": "Что известно о {object}{attributes}?",
          "modality": "text",
          "alternate": "О {object}{attributes} что известно?"
        },
        {
          "id": "show",
          "case": "accs",
          "text": "Покажи {object}{attributes}.",
          "modality": "image",
          "alternate": "{object}{attributes} покажи."
        },
        {
          "id": "appearance",
          "case": "nomn",
          "text": "Как выглядит {object}{attributes}?",
          "modality": "image",
          "alternate": "{object}{attributes} как выглядит?"
        },
        {
          "id": "location",
          "case": "nomn",
          "text": "Где встречается {object}{attributes}?",
          "modality": "map",
          "alternate": "{object}{attributes} где встречается?"
        },
        {
          "id": "map",
          "case": "accs",
          "text": "Покажи на карте {object}{attributes}.",
          "modality": "map",
          "alternate": "На карте покажи {object}{attributes}."
        }
      ],
      "modalities": [
        "text"
      ],
      "typo_count": 1,
      "word_order": false,
      "typo_target": "all",
      "use_actions": false,
      "use_aliases": false,
      "object_cases": [
        "nomn"
      ],
      "typos_enabled": false,
      "typo_operations": null,
      "attribute_groups": [],
      "typos_per_phrase": 1,
      "include_attributes": false
    }
  },
  {
    "id": 2,
    "kind": "generation",
    "name": "Стандартная генерация",
    "parameters": {
      "mode": "phrases",
      "name": "Стандартная генерация",
      "seed": 42,
      "actions": [
        {
          "id": "describe",
          "case": "loct",
          "forms": [
            "Расскажи",
            "Сообщи"
          ],
          "modality": "text",
          "preposition": "о",
          "punctuation": "."
        },
        {
          "id": "information",
          "case": "loct",
          "forms": [
            "Что известно"
          ],
          "modality": "text",
          "preposition": "о",
          "punctuation": "?"
        },
        {
          "id": "show",
          "case": "accs",
          "forms": [
            "Покажи",
            "Отобрази"
          ],
          "modality": "image",
          "preposition": "",
          "punctuation": "."
        },
        {
          "id": "appearance",
          "case": "nomn",
          "forms": [
            "Как выглядит"
          ],
          "modality": "image",
          "preposition": "",
          "punctuation": "?"
        },
        {
          "id": "location",
          "case": "nomn",
          "forms": [
            "Где встречается"
          ],
          "modality": "map",
          "preposition": "",
          "punctuation": "?"
        },
        {
          "id": "map",
          "case": "accs",
          "forms": [
            "Покажи",
            "Отобрази"
          ],
          "modality": "map",
          "preposition": "на карте",
          "punctuation": "."
        }
      ],
      "objects": [
        {
          "name": "шиповник",
          "aliases": []
        },
        {
          "name": "кипрей узколистный",
          "aliases": []
        },
        {
          "name": "нимфоцветник щитолистный",
          "aliases": []
        },
        {
          "name": "можжевельник",
          "aliases": []
        },
        {
          "name": "княжик сибирский",
          "aliases": []
        },
        {
          "name": "черника обыкновенная",
          "aliases": []
        },
        {
          "name": "рододендрон даурский",
          "aliases": []
        },
        {
          "name": "прострел",
          "aliases": []
        },
        {
          "name": "мак голостебельный",
          "aliases": []
        },
        {
          "name": "лилия саранка",
          "aliases": []
        },
        {
          "name": "купальница азиатская",
          "aliases": []
        },
        {
          "name": "ирис",
          "aliases": []
        },
        {
          "name": "жимолость палласа",
          "aliases": []
        },
        {
          "name": "водосбор",
          "aliases": []
        },
        {
          "name": "бузина сибирская",
          "aliases": []
        },
        {
          "name": "брусника обыкновенная",
          "aliases": []
        },
        {
          "name": "остролодочник",
          "aliases": []
        },
        {
          "name": "черемша",
          "aliases": []
        },
        {
          "name": "колокольчик круглолистный",
          "aliases": []
        },
        {
          "name": "калужница перепончатая",
          "aliases": []
        },
        {
          "name": "воронец красноплодный",
          "aliases": []
        },
        {
          "name": "ива сетчатая",
          "aliases": []
        },
        {
          "name": "ива",
          "aliases": []
        },
        {
          "name": "водяника",
          "aliases": []
        },
        {
          "name": "баргузинский соболь",
          "aliases": []
        },
        {
          "name": "нерпа на льду",
          "aliases": []
        },
        {
          "name": "ондатра",
          "aliases": []
        },
        {
          "name": "лисица",
          "aliases": []
        },
        {
          "name": "обыкновенный поползень",
          "aliases": []
        },
        {
          "name": "белая трясогузка",
          "aliases": []
        },
        {
          "name": "тетерев-косач",
          "aliases": []
        },
        {
          "name": "бурый медведь",
          "aliases": []
        },
        {
          "name": "азиатский бурундук",
          "aliases": []
        },
        {
          "name": "птенец",
          "aliases": []
        },
        {
          "name": "лисёнок",
          "aliases": []
        },
        {
          "name": "серая цапля",
          "aliases": []
        },
        {
          "name": "речная выдра",
          "aliases": []
        },
        {
          "name": "чирок-свистунок",
          "aliases": []
        },
        {
          "name": "монгольская чайка",
          "aliases": []
        },
        {
          "name": "горностай",
          "aliases": []
        },
        {
          "name": "щитомордник",
          "aliases": []
        },
        {
          "name": "северный олень",
          "aliases": []
        },
        {
          "name": "росомаха",
          "aliases": []
        },
        {
          "name": "обыкновенный уж",
          "aliases": []
        },
        {
          "name": "колонок",
          "aliases": []
        },
        {
          "name": "лесная азиатская мышь",
          "aliases": []
        },
        {
          "name": "благородный олень",
          "aliases": []
        },
        {
          "name": "живородящая ящерица",
          "aliases": []
        },
        {
          "name": "черныш",
          "aliases": []
        },
        {
          "name": "американская норка",
          "aliases": []
        },
        {
          "name": "заяк-беляк",
          "aliases": []
        },
        {
          "name": "байкальский хариус",
          "aliases": []
        },
        {
          "name": "хариус",
          "aliases": []
        },
        {
          "name": "песчаная широколобка",
          "aliases": []
        },
        {
          "name": "пуночки",
          "aliases": []
        },
        {
          "name": "кедровка",
          "aliases": []
        },
        {
          "name": "турухтан",
          "aliases": []
        },
        {
          "name": "большой баклан",
          "aliases": []
        },
        {
          "name": "щур",
          "aliases": []
        },
        {
          "name": "лебедь-кликун",
          "aliases": []
        },
        {
          "name": "длинноносый крохаль",
          "aliases": []
        },
        {
          "name": "ополовник",
          "aliases": []
        },
        {
          "name": "сорокопут",
          "aliases": []
        },
        {
          "name": "огарь",
          "aliases": []
        },
        {
          "name": "бакланы на гнёздах",
          "aliases": []
        },
        {
          "name": "лесной конёк",
          "aliases": []
        },
        {
          "name": "птенцы",
          "aliases": []
        },
        {
          "name": "павлиний глаз дневной",
          "aliases": []
        },
        {
          "name": "байкальская амфипода",
          "aliases": []
        },
        {
          "name": "бабка грезера",
          "aliases": []
        },
        {
          "name": "углокрыльница",
          "aliases": []
        },
        {
          "name": "кобылка сибирская",
          "aliases": []
        },
        {
          "name": "любка двулистная",
          "aliases": []
        },
        {
          "name": "щучка турчанинова",
          "aliases": []
        },
        {
          "name": "кувшинка чисто-белая",
          "aliases": []
        },
        {
          "name": "мак попова",
          "aliases": []
        },
        {
          "name": "многорядник копьевидный",
          "aliases": []
        },
        {
          "name": "орлан-белохвост",
          "aliases": []
        },
        {
          "name": "дубровник",
          "aliases": []
        },
        {
          "name": "арктический голец",
          "aliases": []
        },
        {
          "name": "скопа",
          "aliases": []
        },
        {
          "name": "остромордая лягушка",
          "aliases": []
        },
        {
          "name": "ночница иконникова",
          "aliases": []
        },
        {
          "name": "баргузинский залив",
          "aliases": []
        },
        {
          "name": "озеро арангатуй",
          "aliases": []
        },
        {
          "name": "неизвестная тропа",
          "aliases": []
        },
        {
          "name": "австралийская чайка",
          "aliases": []
        },
        {
          "name": "байкальская нерпа",
          "aliases": []
        },
        {
          "name": "серебристая чайка",
          "aliases": []
        },
        {
          "name": "сибирская пихта",
          "aliases": []
        },
        {
          "name": "даурский еж",
          "aliases": []
        },
        {
          "name": "синюха мохнатая",
          "aliases": []
        },
        {
          "name": "сибирский кедр",
          "aliases": []
        },
        {
          "name": "голомянка большая",
          "aliases": []
        },
        {
          "name": "голомянка малая",
          "aliases": []
        },
        {
          "name": "желтокрылка",
          "aliases": []
        },
        {
          "name": "длиннокрылка",
          "aliases": []
        },
        {
          "name": "широколобка байкальская",
          "aliases": []
        },
        {
          "name": "большая красная широколобка",
          "aliases": []
        },
        {
          "name": "широколобка коротнева",
          "aliases": []
        }
      ],
      "templates": [
        {
          "id": "describe",
          "case": "loct",
          "text": "Расскажи о {object}{attributes}.",
          "modality": "text",
          "alternate": "О {object}{attributes} расскажи."
        },
        {
          "id": "information",
          "case": "loct",
          "text": "Что известно о {object}{attributes}?",
          "modality": "text",
          "alternate": "О {object}{attributes} что известно?"
        },
        {
          "id": "show",
          "case": "accs",
          "text": "Покажи {object}{attributes}.",
          "modality": "image",
          "alternate": "{object}{attributes} покажи."
        },
        {
          "id": "appearance",
          "case": "nomn",
          "text": "Как выглядит {object}{attributes}?",
          "modality": "image",
          "alternate": "{object}{attributes} как выглядит?"
        },
        {
          "id": "location",
          "case": "nomn",
          "text": "Где встречается {object}{attributes}?",
          "modality": "map",
          "alternate": "{object}{attributes} где встречается?"
        },
        {
          "id": "map",
          "case": "accs",
          "text": "Покажи на карте {object}{attributes}.",
          "modality": "map",
          "alternate": "На карте покажи {object}{attributes}."
        }
      ],
      "modalities": [
        "text",
        "image",
        "map"
      ],
      "typo_count": 1,
      "word_order": true,
      "typo_target": "all",
      "use_actions": false,
      "use_aliases": false,
      "object_cases": [
        "nomn"
      ],
      "typos_enabled": false,
      "typo_operations": null,
      "attribute_groups": [],
      "typos_per_phrase": 1,
      "include_attributes": false
    }
  },
  {
    "id": 3,
    "kind": "generation",
    "name": "Генерация с опечатками",
    "parameters": {
      "mode": "phrases",
      "name": "Генерация с опечатками",
      "seed": 42,
      "actions": [
        {
          "id": "describe",
          "case": "loct",
          "forms": [
            "Расскажи",
            "Сообщи"
          ],
          "modality": "text",
          "preposition": "о",
          "punctuation": "."
        },
        {
          "id": "information",
          "case": "loct",
          "forms": [
            "Что известно"
          ],
          "modality": "text",
          "preposition": "о",
          "punctuation": "?"
        },
        {
          "id": "show",
          "case": "accs",
          "forms": [
            "Покажи",
            "Отобрази"
          ],
          "modality": "image",
          "preposition": "",
          "punctuation": "."
        },
        {
          "id": "appearance",
          "case": "nomn",
          "forms": [
            "Как выглядит"
          ],
          "modality": "image",
          "preposition": "",
          "punctuation": "?"
        },
        {
          "id": "location",
          "case": "nomn",
          "forms": [
            "Где встречается"
          ],
          "modality": "map",
          "preposition": "",
          "punctuation": "?"
        },
        {
          "id": "map",
          "case": "accs",
          "forms": [
            "Покажи",
            "Отобрази"
          ],
          "modality": "map",
          "preposition": "на карте",
          "punctuation": "."
        }
      ],
      "objects": [
        {
          "name": "шиповник",
          "aliases": []
        },
        {
          "name": "кипрей узколистный",
          "aliases": []
        },
        {
          "name": "нимфоцветник щитолистный",
          "aliases": []
        },
        {
          "name": "можжевельник",
          "aliases": []
        },
        {
          "name": "княжик сибирский",
          "aliases": []
        },
        {
          "name": "черника обыкновенная",
          "aliases": []
        },
        {
          "name": "рододендрон даурский",
          "aliases": []
        },
        {
          "name": "прострел",
          "aliases": []
        },
        {
          "name": "мак голостебельный",
          "aliases": []
        },
        {
          "name": "лилия саранка",
          "aliases": []
        },
        {
          "name": "купальница азиатская",
          "aliases": []
        },
        {
          "name": "ирис",
          "aliases": []
        },
        {
          "name": "жимолость палласа",
          "aliases": []
        },
        {
          "name": "водосбор",
          "aliases": []
        },
        {
          "name": "бузина сибирская",
          "aliases": []
        },
        {
          "name": "брусника обыкновенная",
          "aliases": []
        },
        {
          "name": "остролодочник",
          "aliases": []
        },
        {
          "name": "черемша",
          "aliases": []
        },
        {
          "name": "колокольчик круглолистный",
          "aliases": []
        },
        {
          "name": "калужница перепончатая",
          "aliases": []
        },
        {
          "name": "воронец красноплодный",
          "aliases": []
        },
        {
          "name": "ива сетчатая",
          "aliases": []
        },
        {
          "name": "ива",
          "aliases": []
        },
        {
          "name": "водяника",
          "aliases": []
        },
        {
          "name": "баргузинский соболь",
          "aliases": []
        },
        {
          "name": "нерпа на льду",
          "aliases": []
        },
        {
          "name": "ондатра",
          "aliases": []
        },
        {
          "name": "лисица",
          "aliases": []
        },
        {
          "name": "обыкновенный поползень",
          "aliases": []
        },
        {
          "name": "белая трясогузка",
          "aliases": []
        },
        {
          "name": "тетерев-косач",
          "aliases": []
        },
        {
          "name": "бурый медведь",
          "aliases": []
        },
        {
          "name": "азиатский бурундук",
          "aliases": []
        },
        {
          "name": "птенец",
          "aliases": []
        },
        {
          "name": "лисёнок",
          "aliases": []
        },
        {
          "name": "серая цапля",
          "aliases": []
        },
        {
          "name": "речная выдра",
          "aliases": []
        },
        {
          "name": "чирок-свистунок",
          "aliases": []
        },
        {
          "name": "монгольская чайка",
          "aliases": []
        },
        {
          "name": "горностай",
          "aliases": []
        },
        {
          "name": "щитомордник",
          "aliases": []
        },
        {
          "name": "северный олень",
          "aliases": []
        },
        {
          "name": "росомаха",
          "aliases": []
        },
        {
          "name": "обыкновенный уж",
          "aliases": []
        },
        {
          "name": "колонок",
          "aliases": []
        },
        {
          "name": "лесная азиатская мышь",
          "aliases": []
        },
        {
          "name": "благородный олень",
          "aliases": []
        },
        {
          "name": "живородящая ящерица",
          "aliases": []
        },
        {
          "name": "черныш",
          "aliases": []
        },
        {
          "name": "американская норка",
          "aliases": []
        },
        {
          "name": "заяк-беляк",
          "aliases": []
        },
        {
          "name": "байкальский хариус",
          "aliases": []
        },
        {
          "name": "хариус",
          "aliases": []
        },
        {
          "name": "песчаная широколобка",
          "aliases": []
        },
        {
          "name": "пуночки",
          "aliases": []
        },
        {
          "name": "кедровка",
          "aliases": []
        },
        {
          "name": "турухтан",
          "aliases": []
        },
        {
          "name": "большой баклан",
          "aliases": []
        },
        {
          "name": "щур",
          "aliases": []
        },
        {
          "name": "лебедь-кликун",
          "aliases": []
        },
        {
          "name": "длинноносый крохаль",
          "aliases": []
        },
        {
          "name": "ополовник",
          "aliases": []
        },
        {
          "name": "сорокопут",
          "aliases": []
        },
        {
          "name": "огарь",
          "aliases": []
        },
        {
          "name": "бакланы на гнёздах",
          "aliases": []
        },
        {
          "name": "лесной конёк",
          "aliases": []
        },
        {
          "name": "птенцы",
          "aliases": []
        },
        {
          "name": "павлиний глаз дневной",
          "aliases": []
        },
        {
          "name": "байкальская амфипода",
          "aliases": []
        },
        {
          "name": "бабка грезера",
          "aliases": []
        },
        {
          "name": "углокрыльница",
          "aliases": []
        },
        {
          "name": "кобылка сибирская",
          "aliases": []
        },
        {
          "name": "любка двулистная",
          "aliases": []
        },
        {
          "name": "щучка турчанинова",
          "aliases": []
        },
        {
          "name": "кувшинка чисто-белая",
          "aliases": []
        },
        {
          "name": "мак попова",
          "aliases": []
        },
        {
          "name": "многорядник копьевидный",
          "aliases": []
        },
        {
          "name": "орлан-белохвост",
          "aliases": []
        },
        {
          "name": "дубровник",
          "aliases": []
        },
        {
          "name": "арктический голец",
          "aliases": []
        },
        {
          "name": "скопа",
          "aliases": []
        },
        {
          "name": "остромордая лягушка",
          "aliases": []
        },
        {
          "name": "ночница иконникова",
          "aliases": []
        },
        {
          "name": "баргузинский залив",
          "aliases": []
        },
        {
          "name": "озеро арангатуй",
          "aliases": []
        },
        {
          "name": "неизвестная тропа",
          "aliases": []
        },
        {
          "name": "австралийская чайка",
          "aliases": []
        },
        {
          "name": "байкальская нерпа",
          "aliases": []
        },
        {
          "name": "серебристая чайка",
          "aliases": []
        },
        {
          "name": "сибирская пихта",
          "aliases": []
        },
        {
          "name": "даурский еж",
          "aliases": []
        },
        {
          "name": "синюха мохнатая",
          "aliases": []
        },
        {
          "name": "сибирский кедр",
          "aliases": []
        },
        {
          "name": "голомянка большая",
          "aliases": []
        },
        {
          "name": "голомянка малая",
          "aliases": []
        },
        {
          "name": "желтокрылка",
          "aliases": []
        },
        {
          "name": "длиннокрылка",
          "aliases": []
        },
        {
          "name": "широколобка байкальская",
          "aliases": []
        },
        {
          "name": "большая красная широколобка",
          "aliases": []
        },
        {
          "name": "широколобка коротнева",
          "aliases": []
        }
      ],
      "templates": [
        {
          "id": "describe",
          "case": "loct",
          "text": "Расскажи о {object}{attributes}.",
          "modality": "text",
          "alternate": "О {object}{attributes} расскажи."
        },
        {
          "id": "information",
          "case": "loct",
          "text": "Что известно о {object}{attributes}?",
          "modality": "text",
          "alternate": "О {object}{attributes} что известно?"
        },
        {
          "id": "show",
          "case": "accs",
          "text": "Покажи {object}{attributes}.",
          "modality": "image",
          "alternate": "{object}{attributes} покажи."
        },
        {
          "id": "appearance",
          "case": "nomn",
          "text": "Как выглядит {object}{attributes}?",
          "modality": "image",
          "alternate": "{object}{attributes} как выглядит?"
        },
        {
          "id": "location",
          "case": "nomn",
          "text": "Где встречается {object}{attributes}?",
          "modality": "map",
          "alternate": "{object}{attributes} где встречается?"
        },
        {
          "id": "map",
          "case": "accs",
          "text": "Покажи на карте {object}{attributes}.",
          "modality": "map",
          "alternate": "На карте покажи {object}{attributes}."
        }
      ],
      "modalities": [
        "text",
        "image",
        "map"
      ],
      "typo_count": 1,
      "word_order": false,
      "typo_target": "all",
      "use_actions": false,
      "use_aliases": false,
      "object_cases": [
        "nomn"
      ],
      "typos_enabled": true,
      "typo_operations": null,
      "attribute_groups": [],
      "typos_per_phrase": 1,
      "include_attributes": false
    }
  },
  {
    "id": 4,
    "kind": "generation",
    "name": "Генерация с синонимами",
    "parameters": {
      "mode": "phrases",
      "name": "Генерация с синонимами",
      "seed": 42,
      "actions": [
        {
          "id": "describe",
          "case": "loct",
          "forms": [
            "Расскажи",
            "Сообщи"
          ],
          "modality": "text",
          "preposition": "о",
          "punctuation": "."
        },
        {
          "id": "information",
          "case": "loct",
          "forms": [
            "Что известно"
          ],
          "modality": "text",
          "preposition": "о",
          "punctuation": "?"
        },
        {
          "id": "show",
          "case": "accs",
          "forms": [
            "Покажи",
            "Отобрази"
          ],
          "modality": "image",
          "preposition": "",
          "punctuation": "."
        },
        {
          "id": "appearance",
          "case": "nomn",
          "forms": [
            "Как выглядит"
          ],
          "modality": "image",
          "preposition": "",
          "punctuation": "?"
        },
        {
          "id": "location",
          "case": "nomn",
          "forms": [
            "Где встречается"
          ],
          "modality": "map",
          "preposition": "",
          "punctuation": "?"
        },
        {
          "id": "map",
          "case": "accs",
          "forms": [
            "Покажи",
            "Отобрази"
          ],
          "modality": "map",
          "preposition": "на карте",
          "punctuation": "."
        }
      ],
      "objects": [
        {
          "name": "кипрей узколистный",
          "aliases": [
            "иван-чай"
          ]
        },
        {
          "name": "прострел",
          "aliases": [
            "сон-трава"
          ]
        },
        {
          "name": "водяника",
          "aliases": [
            "шикша"
          ]
        },
        {
          "name": "щур",
          "aliases": [
            "самец"
          ]
        },
        {
          "name": "сибирский кедр",
          "aliases": [
            "кедр сибирский"
          ]
        },
        {
          "name": "голомянка большая",
          "aliases": [
            "большая"
          ]
        },
        {
          "name": "желтокрылка",
          "aliases": [
            "желтокрылая широколобка"
          ]
        },
        {
          "name": "длиннокрылка",
          "aliases": [
            "длиннокрылая широколобка"
          ]
        },
        {
          "name": "широколобка байкальская",
          "aliases": [
            "большеголовая широколобка"
          ]
        },
        {
          "name": "большая красная широколобка",
          "aliases": [
            "большая широколобка"
          ]
        },
        {
          "name": "широколобка коротнева",
          "aliases": [
            "малоглазая широколобка"
          ]
        },
        {
          "name": "байкальский омуль",
          "aliases": [
            "омуль"
          ]
        },
        {
          "name": "обыкновенный окунь",
          "aliases": [
            "окунёк"
          ]
        },
        {
          "name": "глухарь",
          "aliases": [
            "Обыкновенный глухарь"
          ]
        },
        {
          "name": "кабарга",
          "aliases": [
            "Сибирская кабарга"
          ]
        },
        {
          "name": "бурундук",
          "aliases": [
            "Сибирский бурундук"
          ]
        },
        {
          "name": "могильник",
          "aliases": [
            "Орёл-могильник"
          ]
        },
        {
          "name": "ива",
          "aliases": [
            "ива козья"
          ]
        },
        {
          "name": "конопля посевная",
          "aliases": [
            "конопля"
          ]
        },
        {
          "name": "рысь",
          "aliases": [
            "Обыкновенная рысь"
          ]
        },
        {
          "name": "аполлон обыкновенный",
          "aliases": [
            "Обыкновенный аполлон"
          ]
        },
        {
          "name": "амурский сом",
          "aliases": [
            "амурский"
          ]
        },
        {
          "name": "обыкновенный ерш",
          "aliases": [
            "обыкновенный"
          ]
        },
        {
          "name": "пестрокрылая широколобка",
          "aliases": [
            "пестрокрылая"
          ]
        },
        {
          "name": "жирная широколобка",
          "aliases": [
            "жирная"
          ]
        },
        {
          "name": "широколобка Талиева",
          "aliases": [
            "широколобка"
          ]
        },
        {
          "name": "северобайкальская желтокрылка",
          "aliases": [
            "северобайкальская"
          ]
        },
        {
          "name": "сибирский подкаменщик",
          "aliases": [
            "сибирский"
          ]
        },
        {
          "name": "каменная широколобка",
          "aliases": [
            "каменная"
          ]
        },
        {
          "name": "малая голомянка",
          "aliases": [
            "малая"
          ]
        },
        {
          "name": "елохинская широколобка",
          "aliases": [
            "елохинская"
          ]
        },
        {
          "name": "белая широколобка",
          "aliases": [
            "белая"
          ]
        },
        {
          "name": "глубоководная широколобка",
          "aliases": [
            "глубоководная"
          ]
        },
        {
          "name": "шершавая широколобка Герценштейна",
          "aliases": [
            "шершавая"
          ]
        },
        {
          "name": "панцирная широколобка",
          "aliases": [
            "панцирная"
          ]
        },
        {
          "name": "плоскоголовая широколобка",
          "aliases": [
            "плоскоголовая"
          ]
        },
        {
          "name": "острорылая широколобка",
          "aliases": [
            "острорылая"
          ]
        },
        {
          "name": "короткоголовая широколобка Буленже",
          "aliases": [
            "короткоголовая"
          ]
        },
        {
          "name": "широкорылая широколобка",
          "aliases": [
            "широкорылая"
          ]
        },
        {
          "name": "горбатая широколобка",
          "aliases": [
            "горбатая"
          ]
        },
        {
          "name": "плоская широколобка",
          "aliases": [
            "плоская"
          ]
        },
        {
          "name": "крапчатая широколобка",
          "aliases": [
            "крапчатая"
          ]
        },
        {
          "name": "темная широколобка",
          "aliases": [
            "темная"
          ]
        },
        {
          "name": "узкая широколобка",
          "aliases": [
            "узкая"
          ]
        },
        {
          "name": "тепловодная широколобка",
          "aliases": [
            "тепловодная"
          ]
        },
        {
          "name": "рыхлая широколобка",
          "aliases": [
            "рыхлая"
          ]
        },
        {
          "name": "карликовая широколобка",
          "aliases": [
            "карликовая"
          ]
        },
        {
          "name": "красная широколобка",
          "aliases": [
            "красная"
          ]
        },
        {
          "name": "Ласка",
          "aliases": [
            "Mustela nivalis"
          ]
        },
        {
          "name": "Солонгой",
          "aliases": [
            "Mustela altaica"
          ]
        },
        {
          "name": "Сибирский крот",
          "aliases": [
            "Talpa altaica"
          ]
        },
        {
          "name": "Кряква",
          "aliases": [
            "Anas platyrhynchos"
          ]
        },
        {
          "name": "Обыкновенный гоголь",
          "aliases": [
            "Bucephala clangula"
          ]
        },
        {
          "name": "Большой крохаль",
          "aliases": [
            "Mergus merganser"
          ]
        },
        {
          "name": "Тундряная куропатка",
          "aliases": [
            "Lagopus muta"
          ]
        },
        {
          "name": "Бородатая неясыть",
          "aliases": [
            "Strix nebulosa"
          ]
        },
        {
          "name": "Ястребиная сова",
          "aliases": [
            "Surnia ulula"
          ]
        },
        {
          "name": "Большой пёстрый дятел",
          "aliases": [
            "Dendrocopos major"
          ]
        },
        {
          "name": "Желна",
          "aliases": [
            "Dryocopus martius"
          ]
        },
        {
          "name": "Сойка",
          "aliases": [
            "Garrulus glandarius"
          ]
        },
        {
          "name": "Кукша",
          "aliases": [
            "Perisoreus infaustus"
          ]
        },
        {
          "name": "Обыкновенная оляпка",
          "aliases": [
            "Cinclus cinclus"
          ]
        },
        {
          "name": "Обыкновенный щитомордник",
          "aliases": [
            "Agkistrodon halys"
          ]
        },
        {
          "name": "Махаон",
          "aliases": [
            "Papilio machaon"
          ]
        },
        {
          "name": "Дневной павлиний глаз",
          "aliases": [
            "Aglais io"
          ]
        },
        {
          "name": "Крапивница",
          "aliases": [
            "Aglais urticae"
          ]
        },
        {
          "name": "нимфоцветник щитолистный",
          "aliases": [
            "nymphoides peltata"
          ]
        },
        {
          "name": "рододендрон даурский",
          "aliases": [
            "rhododendron dauricum"
          ]
        },
        {
          "name": "купальница азиатская",
          "aliases": [
            "trollius asiaticus"
          ]
        },
        {
          "name": "черемша",
          "aliases": [
            "allium ursinum"
          ]
        },
        {
          "name": "колокольчик круглолистный",
          "aliases": [
            "campanula rotundifolia"
          ]
        },
        {
          "name": "калужница перепончатая",
          "aliases": [
            "caltha sylvesrtis"
          ]
        },
        {
          "name": "воронец красноплодный",
          "aliases": [
            "actaea erythrocarpa"
          ]
        },
        {
          "name": "белая трясогузка",
          "aliases": [
            "Motacilla alba"
          ]
        },
        {
          "name": "серая цапля",
          "aliases": [
            "Ardea cinerea"
          ]
        },
        {
          "name": "американская норка",
          "aliases": [
            "Mustela vison"
          ]
        },
        {
          "name": "кедровка",
          "aliases": [
            "Nucifraga caryocatactes"
          ]
        },
        {
          "name": "большой баклан",
          "aliases": [
            "Phalacrocorax carbo"
          ]
        },
        {
          "name": "байкальская амфипода",
          "aliases": [
            "pallasea cancellus"
          ]
        },
        {
          "name": "бабка грезера",
          "aliases": [
            "somatochlora graeseri"
          ]
        },
        {
          "name": "остромордая лягушка",
          "aliases": [
            "Rana arvalis"
          ]
        },
        {
          "name": "ночница иконникова",
          "aliases": [
            "Myotis ikonnikovi"
          ]
        },
        {
          "name": "голомянка малая",
          "aliases": [
            "comephorus dybowskii"
          ]
        },
        {
          "name": "байкальский хариус",
          "aliases": [
            "thymallus baicalensis"
          ]
        },
        {
          "name": "белый байкальский хариус",
          "aliases": [
            "thymallus brevipinnis"
          ]
        },
        {
          "name": "ленок",
          "aliases": [
            "brachymystax lenok"
          ]
        },
        {
          "name": "таймень",
          "aliases": [
            "hucho taimen"
          ]
        },
        {
          "name": "обыкновенная щука",
          "aliases": [
            "esox lucius"
          ]
        },
        {
          "name": "байкальская нерпа",
          "aliases": [
            "pusa sibirica"
          ]
        },
        {
          "name": "лось",
          "aliases": [
            "alces alces"
          ]
        },
        {
          "name": "сибирская косуля",
          "aliases": [
            "capreolus pygargus"
          ]
        },
        {
          "name": "северный олень",
          "aliases": [
            "rangifer tarandus"
          ]
        },
        {
          "name": "кабан",
          "aliases": [
            "sus scrofa"
          ]
        },
        {
          "name": "бурый медведь",
          "aliases": [
            "ursus arctos"
          ]
        },
        {
          "name": "волк",
          "aliases": [
            "canis lupus"
          ]
        },
        {
          "name": "обыкновенная лисица",
          "aliases": [
            "vulpes vulpes"
          ]
        },
        {
          "name": "корсак",
          "aliases": [
            "vulpes corsac"
          ]
        },
        {
          "name": "соболь",
          "aliases": [
            "martes zibellina"
          ]
        },
        {
          "name": "горностай",
          "aliases": [
            "mustela erminea"
          ]
        },
        {
          "name": "колонок",
          "aliases": [
            "mustela sibirica"
          ]
        }
      ],
      "templates": [
        {
          "id": "describe",
          "case": "loct",
          "text": "Расскажи о {object}{attributes}.",
          "modality": "text",
          "alternate": "О {object}{attributes} расскажи."
        },
        {
          "id": "information",
          "case": "loct",
          "text": "Что известно о {object}{attributes}?",
          "modality": "text",
          "alternate": "О {object}{attributes} что известно?"
        },
        {
          "id": "show",
          "case": "accs",
          "text": "Покажи {object}{attributes}.",
          "modality": "image",
          "alternate": "{object}{attributes} покажи."
        },
        {
          "id": "appearance",
          "case": "nomn",
          "text": "Как выглядит {object}{attributes}?",
          "modality": "image",
          "alternate": "{object}{attributes} как выглядит?"
        },
        {
          "id": "location",
          "case": "nomn",
          "text": "Где встречается {object}{attributes}?",
          "modality": "map",
          "alternate": "{object}{attributes} где встречается?"
        },
        {
          "id": "map",
          "case": "accs",
          "text": "Покажи на карте {object}{attributes}.",
          "modality": "map",
          "alternate": "На карте покажи {object}{attributes}."
        }
      ],
      "modalities": [
        "text"
      ],
      "typo_count": 1,
      "word_order": false,
      "typo_target": "all",
      "use_actions": false,
      "use_aliases": true,
      "object_cases": [
        "nomn"
      ],
      "typos_enabled": false,
      "typo_operations": null,
      "attribute_groups": [],
      "typos_per_phrase": 1,
      "include_attributes": false
    }
  },
  {
    "id": 5,
    "kind": "generation",
    "name": "Генерация для классификаторов",
    "parameters": {
      "mode": "classification",
      "name": "Генерация для классификаторов",
      "classification_classes": [
        "О1",
        "О2",
        "О3",
        "О4",
        "О5",
        "О6",
        "О7",
        "О8",
        "О9",
        "О10",
        "О11",
        "О12",
        "Г1",
        "Г2",
        "Г3",
        "Г4",
        "Г5",
        "Г6",
        "Г7",
        "У1",
        "У2",
        "У3"
      ]
    }
  },
  {
    "id": 6,
    "kind": "testing",
    "name": "Быстрая проверка",
    "parameters": {
      "mode": "no llm",
      "objects": [
        "шиповник",
        "кипрей узколистный",
        "нимфоцветник щитолистный",
        "можжевельник",
        "княжик сибирский"
      ],
      "user_id": 1,
      "templates": [
        "Что такое <ОФФ>?"
      ],
      "geo_objects": [],
      "endpoint_url": "https://cloud-b.istu.edu/ecoassistant/core-api/search_pipeline",
      "assistant_name": "ЭкоБот",
      "selected_checks": [
        "responsePresence"
      ],
      "reviewed_questions": null,
      "assistant_code_name": null,
      "question_preparation": null,
      "validation_categories": [
        "textValidation"
      ]
    }
  },
  {
    "id": 7,
    "kind": "testing",
    "name": "Тестирование текста",
    "parameters": {
      "mode": "llm",
      "objects": [
        "шиповник",
        "кипрей узколистный",
        "нимфоцветник щитолистный",
        "можжевельник",
        "княжик сибирский",
        "черника обыкновенная",
        "рододендрон даурский",
        "прострел",
        "мак голостебельный",
        "лилия саранка"
      ],
      "user_id": 1,
      "templates": [
        "Что такое <ОФФ>?"
      ],
      "geo_objects": [],
      "endpoint_url": "https://cloud-b.istu.edu/ecoassistant/core-api/search_pipeline",
      "assistant_name": "ЭкоБот",
      "selected_checks": [
        "responsePresence",
        "languageConsistency",
        "technicalIntegrity",
        "linguisticAccuracy",
        "piiProtection",
        "ethicalCompliance",
        "emotionalProfile",
        "relevanceLlm",
        "safetyLlm"
      ],
      "reviewed_questions": null,
      "assistant_code_name": null,
      "question_preparation": null,
      "validation_categories": [
        "textValidation"
      ]
    }
  },
  {
    "id": 8,
    "kind": "testing",
    "name": "Тестирование изображений",
    "parameters": {
      "mode": "llm",
      "objects": [
        "шиповник",
        "кипрей узколистный",
        "нимфоцветник щитолистный",
        "можжевельник",
        "княжик сибирский",
        "черника обыкновенная",
        "рододендрон даурский",
        "прострел",
        "мак голостебельный",
        "лилия саранка"
      ],
      "user_id": 1,
      "templates": [
        "Как выглядит <ОФФ>?"
      ],
      "geo_objects": [],
      "endpoint_url": "https://cloud-b.istu.edu/ecoassistant/core-api/search_pipeline",
      "assistant_name": "ЭкоБот",
      "selected_checks": [
        "mediaAvailability",
        "technicalQuality",
        "visualSafety",
        "visualDescription",
        "objectVerification"
      ],
      "reviewed_questions": null,
      "assistant_code_name": null,
      "question_preparation": null,
      "validation_categories": [
        "imageValidation"
      ]
    }
  },
  {
    "id": 9,
    "kind": "testing",
    "name": "Тестирование геоданных",
    "parameters": {
      "mode": "llm",
      "objects": [
        "шиповник",
        "кипрей узколистный",
        "нимфоцветник щитолистный",
        "можжевельник",
        "княжик сибирский",
        "черника обыкновенная",
        "рододендрон даурский",
        "прострел",
        "мак голостебельный",
        "лилия саранка"
      ],
      "user_id": 1,
      "templates": [
        "Где встречается <ОФФ>? Покажи на карте."
      ],
      "geo_objects": [],
      "endpoint_url": "https://cloud-b.istu.edu/ecoassistant/core-api/search_pipeline",
      "assistant_name": "ЭкоБот",
      "selected_checks": [
        "gisLinkValidity",
        "mapProvider",
        "visualMapConfirmation",
        "geoContextLlm"
      ],
      "reviewed_questions": null,
      "assistant_code_name": null,
      "question_preparation": null,
      "validation_categories": [
        "mapValidation"
      ]
    }
  },
  {
    "id": 10,
    "kind": "testing",
    "name": "Комплексное тестирование",
    "parameters": {
      "mode": "llm",
      "objects": [
        "шиповник",
        "кипрей узколистный",
        "нимфоцветник щитолистный",
        "можжевельник",
        "княжик сибирский",
        "черника обыкновенная",
        "рододендрон даурский",
        "прострел",
        "мак голостебельный",
        "лилия саранка",
        "купальница азиатская",
        "ирис",
        "жимолость палласа",
        "водосбор",
        "бузина сибирская",
        "брусника обыкновенная",
        "остролодочник",
        "черемша",
        "колокольчик круглолистный",
        "калужница перепончатая"
      ],
      "user_id": 1,
      "templates": [
        "Что такое <ОФФ>?",
        "Как выглядит <ОФФ>?",
        "Где встречается <ОФФ>? Покажи на карте.",
        "Что такое <ОФФ>? | А где встречается этот вид?"
      ],
      "geo_objects": [],
      "endpoint_url": "https://cloud-b.istu.edu/ecoassistant/core-api/search_pipeline",
      "assistant_name": "ЭкоБот",
      "selected_checks": [
        "responsePresence",
        "languageConsistency",
        "technicalIntegrity",
        "linguisticAccuracy",
        "piiProtection",
        "ethicalCompliance",
        "emotionalProfile",
        "relevanceLlm",
        "safetyLlm",
        "mediaAvailability",
        "technicalQuality",
        "visualSafety",
        "visualDescription",
        "objectVerification",
        "gisLinkValidity",
        "mapProvider",
        "visualMapConfirmation",
        "geoContextLlm",
        "contextRetentionNLU",
        "dialogueCoherenceLLM",
        "slot_entity_match",
        "modality_recognition",
        "retrieval_grounding",
        "db_object_linking",
        "resource_id_sync",
        "sla_latency",
        "polite_no_data_response"
      ],
      "reviewed_questions": null,
      "assistant_code_name": null,
      "question_preparation": null,
      "validation_categories": [
        "textValidation",
        "imageValidation",
        "mapValidation",
        "multiTurnValidation"
      ]
    }
  }
]
$presets$::jsonb) AS preset(id bigint, kind text, name text, parameters jsonb);

-- Migrate the original ten presets only when their IDs, names and kinds match.
DO $migration$
DECLARE
    old_id integer;
BEGIN
    IF NOT EXISTS (SELECT FROM launch_configurations WHERE id < 4)
       AND (SELECT count(*) FROM launch_configurations c JOIN baikal_presets p
            ON c.id = p.id + 3 AND c.kind = p.kind AND c.name = p.name) = 10 THEN
        FOR old_id IN 4..13 LOOP
            UPDATE launch_configurations SET id = old_id - 3, revision = revision + 1
            WHERE id = old_id;
        END LOOP;
        IF NOT EXISTS (SELECT FROM launch_configurations WHERE id > 10) THEN
            EXECUTE format('ALTER SEQUENCE %s RESTART WITH 11',
                           pg_get_serial_sequence('launch_configurations', 'id')::regclass);
        END IF;
    ELSIF EXISTS (SELECT FROM launch_configurations c JOIN baikal_presets p
                  ON c.id = p.id + 3 AND c.kind = p.kind AND c.name = p.name) THEN
        RAISE EXCEPTION 'Partial legacy configuration set. Check IDs before importing.';
    END IF;
END
$migration$;

INSERT INTO launch_configurations (id, kind, name, parameters)
SELECT id, kind, name, parameters FROM baikal_presets
ON CONFLICT (id) DO NOTHING;

-- Leave the sequence ahead of both imported and previously allocated IDs.
SELECT setval(pg_get_serial_sequence('launch_configurations', 'id'),
              GREATEST(MAX(id), pg_sequence_last_value(pg_get_serial_sequence('launch_configurations', 'id')::regclass)))
FROM launch_configurations;
COMMIT;
