FROM python:3.12-slim

# Системные пакеты для сборки зависимостей (pymorphy/natasha, asyncpg)
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gcc g++ libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Зависимости ставятся отдельным слоем, чтобы не пересобирать их при каждом изменении кода
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

# Каталоги монтируются томами из docker-compose; здесь создаются на случай запуска без томов
RUN mkdir -p local_models results logs doc

EXPOSE 5050

# main.py лежит в корне проекта, поэтому модуль приложения — main:app.
# Один воркер: реестр задач ACTIVE_JOBS хранится в памяти процесса.
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "5050", "--workers", "1"]
