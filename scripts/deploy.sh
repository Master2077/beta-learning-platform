#!/usr/bin/env bash
# Запускается workflow по SSH; .env и volumes остаются на сервере.
set -euo pipefail

revision="${1:?Commit SHA is required}"
[[ "$revision" =~ ^[0-9a-f]{40}$ ]] || exit 1
cd "$HOME/beta-learning-platform"
test -f .env

# Не затираем ручные изменения на сервере.
git diff --quiet
git diff --cached --quiet
git fetch origin main
if [[ "$(git rev-parse origin/main)" != "$revision" ]]; then
    echo "В main уже есть более новый коммит; этот деплой пропущен."
    exit 0
fi
git switch main
git merge --ff-only "$revision"
test "$(git rev-parse HEAD)" = "$revision"

sudo -n docker compose config --quiet
# Сборка до перезапуска: ошибка скачивания не остановит работающие контейнеры.
sudo -n docker compose build
sudo -n docker compose up -d

# Обновление адреса upstream и применение конфигурации Nginx.
sudo -n docker compose exec -T nginx nginx -t
sudo -n docker compose exec -T nginx nginx -s reload

for attempt in $(seq 1 30); do
    if sudo -n docker compose exec -T nginx wget -q -O /dev/null http://127.0.0.1/swagger/ \
        && sudo -n docker compose exec -T nginx wget -q -O /dev/null http://127.0.0.1/static/drf-yasg/style.css \
        && sudo -n docker compose exec -T worker celery -A config inspect ping --timeout=10; then
        sudo -n docker compose ps -a
        echo "Деплой завершён: $revision"
        exit 0
    fi
    sleep 5
done
echo "Приложение не прошло HTTP-проверку после деплоя." >&2
exit 1
