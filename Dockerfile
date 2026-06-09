# syntax=docker/dockerfile:1
FROM python:3.11-slim

# Установка системных зависимостей: ffmpeg для обработки видео/аудио
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    gcc \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Копируем зависимости и устанавливаем
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем код
COPY . .

# Создаём директорию для данных
RUN mkdir -p /app/data

# Открываем порты: Streamlit
EXPOSE 8501

# Запускаем все каналы
CMD ["python", "-m", "run_all"]
