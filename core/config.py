import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# LLM Provider: anthropic | openai | ollama
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic")

# Anthropic
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# ProxyAPI (российский прокси для Anthropic Claude)
# Важно: base_url без /v1 на конце, SDK сам добавляет /v1/messages
PROXY_API_KEY = os.getenv("PROXY_API_KEY", "")
PROXY_BASE_URL = os.getenv("PROXY_BASE_URL", "https://api.proxyapi.ru/anthropic")

# OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Ollama (local)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")

# Gemini (Google)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash-latest")

# Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

# VK
VK_BOT_TOKEN = os.getenv("VK_BOT_TOKEN", "")

# Notion
NOTION_TOKEN = os.getenv("NOTION_TOKEN", "")
NOTION_PARENT_PAGE_ID = os.getenv("NOTION_PARENT_PAGE_ID", "")
NAME_SPACE = os.getenv("NAME_SPACE", "")

# Whisper
LOCAL_WHISPER = os.getenv("LOCAL_WHISPER", "false").lower() == "true"
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")

# Bot
BOT_DEBUG = os.getenv("BOT_DEBUG", "true").lower() == "true"
BOT_LOG_LEVEL = os.getenv("BOT_LOG_LEVEL", "INFO")

# Server
STREAMLIT_PORT = int(os.getenv("STREAMLIT_PORT", "8501"))
STREAMLIT_HOST = os.getenv("STREAMLIT_HOST", "0.0.0.0")
