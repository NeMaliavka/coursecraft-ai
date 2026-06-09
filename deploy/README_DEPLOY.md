# CourseCraft AI — Руководство по деплою

Бот работает одновременно на трёх каналах:
- **Telegram** — через aiogram
- **VK** — через vkbottle
- **Streamlit Web** — на порту `8501`

## Способ 1: Docker (рекомендуется)

### Требования
- Docker Engine >= 24.0
- Docker Compose >= 2.20
- 2 GB RAM, 10 GB диска

### Шаги

1. **Клонируйте репозиторий**
   ```bash
   git clone https://github.com/your-org/coursecraft-ai.git
   cd coursecraft-ai
   ```

2. **Создайте `.env`**
   ```bash
   cp .env.example .env
   nano .env
   ```
   Заполните все переменные (API-ключи, токены, ID страницы Notion).

3. **Запустите**
   ```bash
   docker compose up -d --build
   ```

4. **Проверьте статус**
   ```bash
   docker compose ps
   docker compose logs -f
   ```

5. **Обновление**
   ```bash
   docker compose down
   git pull
   docker compose up -d --build
   ```

### Порты
- `8501` — Streamlit веб-интерфейс

### Логи
```bash
docker compose logs -f --tail 100
```

---

## Способ 2: Systemd на Ubuntu (bare-metal)

### Требования
- Ubuntu 22.04+
- Python 3.11+
- ffmpeg

### Шаги

1. **Запустите скрипт деплоя**
   ```bash
   chmod +x deploy/deploy.sh
   ./deploy/deploy.sh
   ```

2. **Или вручную:**
   ```bash
   sudo apt-get update && sudo apt-get install -y python3-pip python3-venv git ffmpeg curl

   sudo mkdir -p /opt/coursecraft-ai
   sudo git clone <repo> /opt/coursecraft-ai
   cd /opt/coursecraft-ai

   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt

   # Создать .env
   cp .env.example .env
   nano .env

   # Установить сервис
   sudo cp deploy/coursecraft-ai.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now coursecraft-ai
   ```

3. **Управление сервисом**
   ```bash
   sudo systemctl status coursecraft-ai
   sudo systemctl restart coursecraft-ai
   sudo journalctl -u coursecraft-ai -f
   ```

---

## Проверка работы

### Telegram
1. Найдите бота по имени
2. Отправьте `/start`
3. Отправьте `/new_course` или просто текст

### VK
1. Убедитесь, что группа включена и токен валиден
2. Напишите боту в сообщения группы

### Streamlit
Откройте в браузере:
```
http://<IP-VPS>:8501
```

---

## Требуемые переменные окружения

| Переменная | Описание |
|---|---|
| `LLM_PROVIDER` | Провайдер LLM: `anthropic`, `openai` или `ollama` |
| `ANTHROPIC_API_KEY` | API-ключ Anthropic (Claude) — если LLM_PROVIDER=anthropic |
| `OPENAI_API_KEY` | API-ключ OpenAI — если LLM_PROVIDER=openai |
| `OLLAMA_BASE_URL` | URL Ollama API (по умолчанию `http://localhost:11434`) |
| `OLLAMA_MODEL` | Название модели в Ollama (например `llama3.1`) |
| `TELEGRAM_BOT_TOKEN` | Токен Telegram-бота от @BotFather |
| `VK_BOT_TOKEN` | Токен группы VK (управление сообщениями) |
| `NOTION_TOKEN` | Интеграционный токен Notion |
| `NOTION_PARENT_PAGE_ID` | ID страницы Notion, куда публиковать курсы |
| `NAME_SPACE` | Имя пространства Notion (Method Claude / ZeroCoder) — для логов и идентификации |
| `STREAMLIT_PORT` | Порт веб-интерфейса (по умолчанию 8501) |
| `STREAMLIT_HOST` | Хост для Streamlit (по умолчанию 0.0.0.0) |

---

## Настройка Ollama (локальные LLM)

Если вы используете **Ollama** вместо Anthropic / OpenAI:

1. **Установите Ollama** на VPS:
   ```bash
   curl -fsSL https://ollama.com/install.sh | sh
   ```

2. **Запустите нужную модель** (например, llama3.1):
   ```bash
   ollama run llama3.1
   ```

3. **Проверьте API**:
   ```bash
   curl http://localhost:11434/api/tags
   ```

4. **В `.env` укажите**:
   ```env
   LLM_PROVIDER=ollama
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_MODEL=llama3.1
   ```

> **Важно:** Ollama и CourseCraft AI могут работать в одном Docker Compose, если добавить сервис `ollama`. Для bare-metal установите Ollama отдельно.

---

## Авторизация по email

Доступ ко всем каналам (Telegram, VK, Streamlit) ограничен **whitelist email-адресов**.

### Управление списком

Файл с разрешёнными email: `data/allowed_emails.txt`
```
admin@example.com
methodist@example.com
```

> **Без кавычек.** Просто чистый email на строку. Если написать `"admin@example.com"` — email не пройдёт валидацию.

- Один email на строку.
- Комментарии начинаются с `#`.
- Привязки `user_id → email` сохраняются в `data/auth_bindings.json`.

### Поток авторизации

1. Пользователь открывает бота / сайт.
2. Вводит email.
3. Бот проверяет email в `allowed_emails.txt`.
4. Если email есть — привязывает `user_id` к email и даёт доступ.
5. Если нет — отказывает и просит обратиться к администратору.

### Добавить email

Просто допишите в `data/allowed_emails.txt` и перезапустите бота:
```bash
echo "new@example.com" >> data/allowed_emails.txt
```

В Docker:
```bash
docker compose exec methodist-bot bash -c 'echo "new@example.com" >> data/allowed_emails.txt'
```

## Устранение неполадок

### Бот не отвечает
- Проверьте `journalctl -u coursecraft-ai -n 100`
- Проверьте `.env` и токены
- Убедитесь, что порты открыты в UFW/iptables

### Streamlit не доступен
- Проверьте `netstat -tlnp | grep 8501`
- Убедитесь, что `STREAMLIT_HOST=0.0.0.0`
- Проверьте firewall

### VK бот не отвечает
- Убедитесь, что в настройках группы включены «Сообщения сообщества»
- Проверьте, что токен имеет scope `messages`

---

## Тестирование перед запуском

Все тесты находятся в `tests/`. Запускайте **перед** запуском бота, чтобы убедиться, что всё настроено.

### Установка pytest
```bash
pip install pytest pytest-asyncio
```

### Быстрая проверка конфигурации (без внешних вызовов)
```bash
pytest tests/test_bots.py tests/test_auth.py -v
```

### Проверка всех подключений
```bash
pytest -v
```

### Только конкретный провайдер
```bash
pytest tests/test_llm_client.py -v       # LLM
pytest tests/test_notion.py -v           # Notion API
pytest tests/test_pipeline.py -v         # Полный пайплайн
```

### Порядок тестирования
1. **Конфигурация** — `pytest tests/test_bots.py tests/test_auth.py -v`
2. **LLM** — убедитесь, что Ollama/Anthropic отвечает.
3. **Notion** — проверка создания тестовой страницы (сразу удаляется).
4. **Пайплайн** — полный цикл ingest → ТЗ → структура → quality.

---

## Архитектура процесса

```
Пользователь
   ├─ Telegram ──┐
   ├─ VK ─────────┼─→ CoursePipeline (tz_builder → structure_generator → quality_gate → notion_publisher)
   └─ Streamlit ──┘
                        ↓
                   Notion API
```
