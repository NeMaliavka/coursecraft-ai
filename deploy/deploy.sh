#!/bin/bash
# CourseCraft AI — деплой на VPS (Ubuntu)
set -e

PROJECT_DIR="/opt/coursecraft-ai"
SERVICE_NAME="coursecraft-ai"
REPO_URL="https://github.com/your-org/coursecraft-ai.git"

echo "=== CourseCraft AI Deploy ==="

# 1. Обновление системы
echo "[1/8] Updating system..."
sudo apt-get update && sudo apt-get upgrade -y

# 2. Установка зависимостей
echo "[2/8] Installing dependencies..."
sudo apt-get install -y python3-pip python3-venv git ffmpeg curl

# 3. Клонирование / обновление репозитория
echo "[3/8] Cloning/updating repository..."
if [ -d "$PROJECT_DIR" ]; then
    cd "$PROJECT_DIR"
    git pull
else
    sudo mkdir -p "$PROJECT_DIR"
    sudo git clone "$REPO_URL" "$PROJECT_DIR"
    sudo chown -R ubuntu:ubuntu "$PROJECT_DIR"
fi

cd "$PROJECT_DIR"

# 4. Создание виртуального окружения
echo "[4/8] Setting up Python venv..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 5. Проверка .env
echo "[5/8] Checking .env..."
if [ ! -f ".env" ]; then
    echo "⚠️  .env not found! Copy .env.example and fill it:"
    echo "   cp .env.example .env"
    echo "   nano .env"
    exit 1
fi

# 6. Установка systemd service
echo "[6/8] Installing systemd service..."
sudo cp deploy/coursecraft-ai.service /etc/systemd/system/
sudo systemctl daemon-reload

# 7. Запуск сервиса
echo "[7/8] Starting service..."
sudo systemctl enable "$SERVICE_NAME"
sudo systemctl restart "$SERVICE_NAME"

# 8. Проверка статуса
echo "[8/8] Checking status..."
sleep 3
sudo systemctl status "$SERVICE_NAME" --no-pager

echo ""
echo "=== Deploy complete ==="
echo "Service: sudo systemctl status $SERVICE_NAME"
echo "Logs:    sudo journalctl -u $SERVICE_NAME -f"
echo "Streamlit: http://$(hostname -I | awk '{print $1}'):8501"
