# Тесты CourseCraft AI

## Зависимости

```bash
pip install pytest pytest-asyncio
```

Или через requirements:
```bash
pip install -r requirements.txt
```

## Запуск тестов

### 1. Проверка конфигурации (быстро, без внешних вызовов)
```bash
pytest tests/test_bots.py tests/test_auth.py -v
```

### 2. Проверка подключений (требует запущенных сервисов)
```bash
# Все тесты
pytest -v

# Только LLM
pytest tests/test_llm_client.py -v

# Только Notion
pytest tests/test_notion.py -v

# Только пайплайн
pytest tests/test_pipeline.py -v

# Пропустить тяжёлые тесты
pytest -v -m "not slow"
```

## Что проверяют тесты

| Файл | Что проверяет |
|---|---|
| `test_llm_client.py` | Подключение к Ollama, генерация текста и JSON |
| `test_auth.py` | Whitelist email, авторизация, изоляция платформ |
| `test_ingest.py` | Сохранение файлов (текст, PDF, аудио, видео) |
| `test_pipeline.py` | Полный цикл: ingest → ТЗ → структура → quality |
| `test_notion.py` | Подключение к Notion API, создание тестовой страницы |
| `test_bots.py` | Валидность токенов Telegram и VK |

## Порядок тестирования

1. **Заполни `.env`** — без него тесты упадут.
2. **Запусти Ollama** (если `LLM_PROVIDER=ollama`):
   ```bash
   ollama run llama3.1
   ```
3. **Проверь конфигурацию:**
   ```bash
   pytest tests/test_bots.py tests/test_auth.py -v
   ```
4. **Проверь LLM:**
   ```bash
   pytest tests/test_llm_client.py -v
   ```
5. **Проверь Notion:**
   ```bash
   pytest tests/test_notion.py -v
   ```
6. **Проверь полный пайплайн:**
   ```bash
   pytest tests/test_pipeline.py -v
   ```

## Безопасность

Тесты **не отправляют реальных сообщений** в Telegram и VK — только проверяют валидность токенов и инициализацию ботов.

Тест `test_notion_create_and_delete_test_page` создаёт тестовую страницу в Notion, но **сразу архивирует её** после проверки.
