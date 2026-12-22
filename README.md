# Учебная платформа REST

Настройка автоматических тестов и деплоя: [GitHub Actions](docs/github-actions.md).
Настройки сети и проверка восстановления: [проверки сервера](docs/server-checklist.md).

Django REST Framework: курсы, уроки, подписки, JWT, тестовая оплата Stripe
и фоновые задачи Celery. Docker Compose запускает весь учебный стенд.
Django обслуживается Gunicorn; Nginx проксирует API и раздаёт статику и media.

## Подготовка

Установите и запустите Docker Desktop с Linux containers. Выполняйте команды
из корня репозитория. Python, PostgreSQL и Redis на компьютере для этого не нужны.

Если `.env` ещё нет:

```powershell
Copy-Item .env.template .env
```

Существующий `.env` не перезаписывайте. Дополните его по шаблону `.env.template`.
Укажите свои `DJANGO_SECRET_KEY` и `DB_PASSWORD`. Для Docker нужны такие адреса:

```dotenv
DB_HOST=db
DB_PORT=5432
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2
DEBUG=False
ALLOWED_HOSTS=localhost,127.0.0.1
HTTP_PORT=80
```

`127.0.0.1` внутри контейнера означает сам контейнер. Поэтому адреса локального
PostgreSQL и Redis на порту 6380 здесь не подходят. Старый Redis другого проекта
можно оставить: Compose не публикует порты PostgreSQL и Redis на компьютер.
База Docker изначально пустая: данные прежней локальной БД автоматически не переносятся.
Остановите ранее запущенные вручную Django, worker и Beat. Если порт 80 занят,
измените HTTP_PORT и адреса возврата Stripe в `.env`.

## Запуск одной командой

```powershell
docker compose up -d --build
```

После готовности PostgreSQL сервис `migrate` применяет миграции. Затем запускаются
сборка статики, web, worker и Beat; они также ожидают готовности Redis. Nginx запускается после
успешной проверки готовности web и проксирует запросы на `web:8000`.
Состояние `Exited (0)` у `migrate` означает успешное завершение.

```powershell
docker compose ps -a
docker compose logs --tail=100 web worker beat migrate
```

При стандартном порте доступны:

- Swagger: http://localhost/swagger/
- ReDoc: http://localhost/redoc/
- Админ-панель: http://localhost/admin/

Создайте администратора и группу модераторов:

```powershell
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py create_groups
```

Для входа через API получите JWT на `/api/token/`. В Swagger нажмите Authorize
и введите `Bearer <access>`.

## Сервисы и данные

| Сервис | Назначение | Порты и данные |
| --- | --- | --- |
| nginx | Входящие HTTP-запросы | HTTP_PORT:80, конфигурация nginx/default.conf только для чтения |
| web | Django API | expose 8000, volume media_data |
| db | PostgreSQL 17 | expose 5432, volume postgres_data |
| redis | Брокер и результаты Celery | expose 6379, AOF и volume redis_data |
| migrate | Миграции | Входящих портов нет |
| worker | Выполнение задач | Входящих портов нет |
| beat | Периодическое расписание | Входящих портов нет, volume beat_data |

Worker работает в Linux с обычным пулом процессов; `-P eventlet` здесь не нужен.
Beat запускается в одном экземпляре. Расписание задано в `CELERY_BEAT_SCHEDULE`:
проверка неактивных пользователей ежедневно в 03:00 Europe/Moscow.

Рассылка ставится в очередь после обновления курса, если предыдущее обновление
было более четырёх часов назад. По шаблону письма выводятся в журнал worker.
Для реальной доставки задайте `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`,
`EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`.
Для оплаты укажите тестовый `STRIPE_SECRET_KEY`.

После изменения `.env` пересоздайте контейнеры:

```powershell
docker compose up -d --force-recreate
```

## Проверки и обслуживание

```powershell
docker compose config --quiet
docker compose exec nginx nginx -t
docker compose exec redis redis-cli ping
docker compose exec worker celery -A config inspect ping
docker compose exec web python manage.py check
docker compose exec web python manage.py test
docker compose logs -f worker beat
```

Тесты работают с отдельной тестовой БД, подменяют доставку писем и запросы Stripe.
Для проверки фоновой задачи откройте shell:

```powershell
docker compose exec web python manage.py shell
```

```python
from materials.tasks import send_course_update_email
send_course_update_email.delay(2)  # Замените 2 на ID своего курса.
```

Вызов отправляет письма подписчикам при включённом SMTP и обходит проверку четырёх
часов в контроллере. В журнале worker должны появиться `received` и `succeeded`.
Для проверки полного сценария обновите курс через Swagger после четырёх часов без изменений.

Обновление кода: `docker compose up -d --build`.
Остановка: `docker compose down` — volumes и данные сохраняются.
`docker compose down -v` **удаляет volumes вместе с данными**.
Volumes не заменяют резервное копирование. Изменение DB_USER/DB_PASSWORD в `.env`
не меняет учётные данные уже инициализированного PostgreSQL.

Образ устанавливает зависимости из `pyproject.toml`. Старый `requirements.txt`
содержит локальные Windows-пути, а текущий `poetry.lock` не содержит Redis extra,
поэтому они не используются для Linux-образа. Диапазоны версий разрешаются при сборке.

## Обновление удалённого сервера с Nginx

Сначала отправьте изменения конфигурации в GitHub и объедините их в ветку,
которую разворачиваете. На сервере выполните:

```bash
cd ~/beta-learning-platform
git pull --ff-only origin main
nano .env
```

Добавьте `HTTP_PORT=80` и публичный IP или домен в `ALLOWED_HOSTS`, сохранив
`localhost,127.0.0.1` для проверки готовности. Старый WEB_PORT больше не используется.
При необходимости обновите STRIPE_SUCCESS_URL и STRIPE_CANCEL_URL под внешний адрес.
Не перезаписывайте остальные секреты и параметры существующей базы.

Если Nginx ранее был установлен непосредственно на этой ВМ, освободите порт 80:

```bash
sudo systemctl disable --now nginx
```

Если такого системного сервиса нет, этот шаг пропустите. Затем:

```bash
sudo docker compose config --quiet
sudo docker compose up -d --build
sudo docker compose exec nginx nginx -t
sudo docker compose ps -a
curl -I -H "Host: ВАШ_ПУБЛИЧНЫЙ_IP" http://127.0.0.1/swagger/
```

В группе безопасности Yandex Cloud разрешите входящий TCP 80; если включён
локальный firewall, разрешите HTTP и в нём. Порты 8000, 5432, 6379 не публикуются.
Откройте `http://ВАШ_ПУБЛИЧНЫЙ_IP/swagger/`. При ошибке:

```bash
sudo docker compose logs --tail=80 nginx web
```

HTTPS ещё не настроен. Gunicorn и раздача статики через Nginx настроены; DEBUG=False. Не передавайте пароли и JWT через публичный HTTP.

## Git и PR

Ветка доработок деплоя: `codex/deployment-hardening`, целевая ветка PR: `main`.
Проверьте `git diff --stat origin/main...HEAD`: там должны быть только изменения
задания. Если видны предыдущие домашние работы, сначала завершите их PR в main
и актуализируйте ветку.

В Git не должны попадать `.env`, `.coverage`, виртуальные окружения, пользовательские
файлы media и состояние Beat. `.gitignore` не убирает уже добавленные файлы из индекса:
используйте `git rm --cached <путь>` для исключения из Git с сохранением локального файла.
