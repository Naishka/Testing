-- Сохраняет существующие записи и добавляет поддержку запросов без конкретного объекта.
CREATE TABLE IF NOT EXISTS public.labeled_dataset_runs (
    id UUID PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status TEXT NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    request_snapshot JSONB NOT NULL,
    summary JSONB,
    error TEXT
);
CREATE TABLE IF NOT EXISTS public.labeled_dataset_samples (
    run_id UUID NOT NULL REFERENCES public.labeled_dataset_runs(id) ON DELETE CASCADE,
    sample_id TEXT NOT NULL,
    input TEXT NOT NULL,
    expected JSONB NOT NULL,
    split TEXT NOT NULL,
    provenance JSONB NOT NULL,
    PRIMARY KEY (run_id, sample_id)
);
CREATE TABLE IF NOT EXISTS public.labeled_dataset_comparisons (
    id UUID PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES public.labeled_dataset_runs(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    request_snapshot JSONB NOT NULL,
    result JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS public.test_run_configs (
    session_id UUID PRIMARY KEY REFERENCES public.test_sessions(id) ON DELETE CASCADE,
    snapshot JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE IF EXISTS public.generated_questions ALTER COLUMN object_id DROP NOT NULL;

CREATE TABLE IF NOT EXISTS public.dataset_actions (
    id TEXT PRIMARY KEY,
    modality TEXT NOT NULL CHECK (modality IN ('text', 'image', 'map')),
    grammatical_case TEXT NOT NULL CHECK (grammatical_case IN ('nomn', 'gent', 'datv', 'accs', 'ablt', 'loct')),
    forms TEXT[] NOT NULL CHECK (cardinality(forms) > 0),
    preposition TEXT NOT NULL DEFAULT '',
    punctuation TEXT NOT NULL CHECK (punctuation IN ('.', '?')),
    sort_order INTEGER NOT NULL DEFAULT 0
);
INSERT INTO public.dataset_actions (id, modality, grammatical_case, forms, preposition, punctuation, sort_order)
VALUES
    ('describe', 'text', 'loct', ARRAY['Расскажи', 'Сообщи'], 'о', '.', 10),
    ('information', 'text', 'loct', ARRAY['Что известно'], 'о', '?', 20),
    ('show', 'image', 'accs', ARRAY['Покажи', 'Отобрази'], '', '.', 30),
    ('appearance', 'image', 'nomn', ARRAY['Как выглядит'], '', '?', 40),
    ('location', 'map', 'nomn', ARRAY['Где встречается'], '', '?', 50),
    ('map', 'map', 'accs', ARRAY['Покажи', 'Отобрази'], 'на карте', '.', 60)
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS launch_configurations (
    id BIGSERIAL PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('generation', 'testing')),
    name TEXT NOT NULL,
    parameters JSONB NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1
);
