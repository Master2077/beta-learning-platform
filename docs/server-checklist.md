# Применение изменений и проверка сервера

## До объединения PR

На сервере откройте `~/beta-learning-platform/.env` и установите `DEBUG=False`.
Сохраните существующие секреты, DB_NAME/DB_USER/DB_PASSWORD и адреса db/redis.
ALLOWED_HOSTS должен содержать публичный IP (или домен), localhost и 127.0.0.1.
Не копируйте шаблон поверх рабочего .env. .env.template содержит только образцы;
.env.example оставлен для совместимости. Шаблоны должны совпадать.

После объединения PR в main Actions выполнит test → lint → build → deploy.
Новый сервис migrate также выполняет collectstatic. Статика хранится в static_data,
Nginx читает её и media через volumes только для чтения. Старые volumes БД не удаляются.
Не запускайте `docker compose down -v` на рабочем сервере.

## Сеть

В Yandex Cloud для группы, назначенной этой ВМ, сначала добавьте входящие правила:

- TCP 22: ваш текущий публичный IP /32; также нужен доступ для GitHub runner.
- TCP 80: 0.0.0.0/0.
- TCP 443: только после настройки HTTPS.

Стандартные GitHub-hosted runners имеют меняющиеся IP. Варианты: runner со статическим
IP/VPN либо доступ TCP 22 из интернета с авторизацией только ключом. Не ограничивайте
22 только домашним адресом, если используете стандартный runner: деплой перестанет работать.
Сохраните открытую SSH-сессию и проверьте новую сессию перед изменением правил.
После добавления нужных разрешений удалите правило Any от 0.0.0.0/0.
Исходящий трафик нужен для DNS, GitHub, Docker Hub, SMTP и Stripe.
5432, 6379, 8000 в Compose не публикуются и не требуют входящих правил.

Не меняйте SSH-конфигурацию вслепую. Проверить текущую можно так:

```bash
sudo sshd -T | grep -E 'pubkeyauthentication|passwordauthentication|permitrootlogin'
```

Авторизация ключом должна быть включена. Перед отключением паролей убедитесь,
что ручной ключ и ключ Actions работают. HTTPS остаётся отдельной настройкой:
не передавайте пароли и JWT через публичный HTTP.

## Проверки после деплоя

```bash
cd ~/beta-learning-platform
sudo docker compose ps -a
sudo docker compose exec nginx nginx -t
sudo docker compose exec web python -m gunicorn --version
sudo docker compose exec web python manage.py shell -c 'from django.conf import settings; print("DEBUG:", settings.DEBUG)'
curl -I -H 'Host: 153.51.169.22' http://127.0.0.1/swagger/
curl -I -H 'Host: 153.51.169.22' http://127.0.0.1/static/drf-yasg/style.css
sudo docker compose exec worker celery -A config inspect ping
```

Ожидаются 200 для HTML и CSS, DEBUG: False, pong worker, migrate Exited (0).
Внешний запрос с ПК к http://153.51.169.22/swagger/ также должен дать 200.

## Автоперезапуск

restart: unless-stopped восстанавливает контейнеры после завершения процесса;
статус unhealthy сам по себе не перезапускает контейнер.
Проверять сбой лучше в момент отсутствия запросов:

```bash
sudo docker compose exec -T web sh -c 'kill -TERM 1'
sleep 15
sudo docker compose ps web
curl -I -H 'Host: 153.51.169.22' http://127.0.0.1/swagger/
```

Проверка восстановления после перезагрузки ВМ (SSH разорвётся):

```bash
sudo systemctl enable docker
sudo reboot
```

После повторного подключения проверьте Compose, HTTP и worker командами выше.
Остановленные вручную контейнеры по политике unless-stopped не запускаются автоматически.
При проверках не удаляйте volumes. Результаты реальной проверки следует приложить к PR.

## PR

Ветка codex/deployment-hardening → main. Включите Dockerfile, Compose, Nginx,
workflow, настройки, шаблоны, зависимости, тесты и инструкции текущего изменения.
poetry.lock пока не добавляйте: он был создан ранее и не синхронизирован с зависимостями.
Прежние коммиты и старую аватарку в истории не переписываем: текущая версия их не содержит.
Для полной очистки истории нужен отдельный согласованный процесс, не force push этого PR.
