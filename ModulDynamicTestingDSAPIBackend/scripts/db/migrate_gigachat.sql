-- Выполнить один раз в существующей БД VATest.
-- Старые методы и результаты сохраняются, GigaChat получает отдельный id.
INSERT INTO public.generation_methods (id, code_name, display_name, description)
VALUES (7, 'llm_gigachat', 'LLM Генерация (GigaChat)', 'Генерация через API GigaChat')
ON CONFLICT (id) DO UPDATE
SET code_name = EXCLUDED.code_name, display_name = EXCLUDED.display_name,
    description = EXCLUDED.description;

SELECT setval('public.generation_methods_id_seq', GREATEST(
    (SELECT MAX(id) FROM public.generation_methods),
    (SELECT last_value FROM public.generation_methods_id_seq)
), true);
