# Тестирование и деплой через GitHub Actions

Workflow `.github/workflows/deploy.yml` запускается на каждый push, pull request
и вручную через Actions → Tests and deploy → Run workflow.
Этапы: test → lint → build → deploy. Тесты используют отдельный PostgreSQL в GitHub; линтер Ruff проверяет ошибки E9/F63/F7/F82, затем проверяются сборка, HTTP и статика с DEBUG=False. Деплой
выполняется только для main после успешных тестов; параллельные деплои запрещены.
Изменения из других веток только тестируются.

## Подготовка сервера

Проект должен находиться в `/home/deploy35-2/beta-learning-platform`, ветка main.
Файл `.env` уже должен быть заполнен на сервере. Он не передаётся через GitHub.
Docker Compose должен быть установлен. Проверьте по SSH:

```bash
cd ~/beta-learning-platform
git status --short
git fetch origin main
sudo -n docker compose version
```

Последняя команда должна работать без ввода пароля. Если sudo требует пароль,
workflow остановится. Администратор может через `sudo visudo` разрешить этому
пользователю запуск `/usr/bin/docker` без пароля:

```text
deploy35-2 ALL=(root) NOPASSWD: /usr/bin/docker
```

Docker даёт фактически административные права: используйте отдельный ключ
для Actions и не открывайте доступ к нему другим пользователям.
Скрипт не затирает изменённые отслеживаемые файлы на сервере: такие изменения
нужно сначала сохранить в Git или исправить вручную.

## Отдельный ключ для GitHub Actions

На своём ПК в PowerShell выполните:

```powershell
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\github_actions_learning" -C "github-actions-learning"
```

Для этого автоматического ключа оставьте passphrase пустой (Enter дважды).
Не перезаписывайте существующие ключи. Откройте публичную часть:

```powershell
Get-Content "$env:USERPROFILE\.ssh\github_actions_learning.pub"
```

На сервере добавьте эту строку в конец файла, сохраняя прежние ключи:

```bash
mkdir -p ~/.ssh
chmod 700 ~/.ssh
nano ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

Проверьте новый ключ с ПК:

```powershell
ssh -i "$env:USERPROFILE\.ssh\github_actions_learning" deploy35-2@153.51.169.22
```

## Secrets репозитория

На GitHub: Settings → Secrets and variables → Actions → New repository secret.

| Secret | Значение |
| --- | --- |
| DEPLOY_HOST | 153.51.169.22 (текущий публичный IP) |
| DEPLOY_USER | deploy35-2 |
| DEPLOY_SSH_KEY | Полное содержимое закрытого github_actions_learning, включая BEGIN/END |
| DEPLOY_KNOWN_HOSTS | Строка с публичным SSH-ключом сервера, см. ниже |

Закрытый ключ вводите только в GitHub Secret, не в код и не в сообщения чата.
Его можно открыть локально командой:

```powershell
Get-Content "$env:USERPROFILE\.ssh\github_actions_learning"
```

Получите публичный ключ сервера через уже доверенное SSH-подключение:

```bash
awk '{print "153.51.169.22 " $1 " " $2}' /etc/ssh/ssh_host_ed25519_key.pub
```

Полученную строку целиком сохраните в DEPLOY_KNOWN_HOSTS. Workflow проверяет
подлинность сервера и не отключает StrictHostKeyChecking.
Если IP или ключ сервера изменится, обновите соответствующие Secrets.
Внешний доступ к SSH на порту 22 должен быть разрешён для runner GitHub:
правило только для домашнего IP не позволит Actions подключиться.

## Первый запуск

Сначала настройте Secrets, затем отправьте workflow, scripts/deploy.sh,
.gitattributes и документацию в GitHub. После push в main откройте Actions.
Ожидаются четыре успешных задания: test, lint, build, deploy.

Скрипт обновляет только коммит, прошедший тесты. Если origin/main уже ушла вперёд,
устаревший деплой пропускается. Сначала собираются образы, затем выполняется
Compose up, включая миграции. Volumes и .env не удаляются.
После запуска проверяются Nginx, Swagger и ответ Celery worker.
Автоматический откат миграций не реализован; перед изменением схемы БД нужна резервная копия.

При ошибке откройте красный шаг в Actions. Секреты и содержимое .env не публикуйте.
На сервере можно проверить `sudo docker compose ps -a` и журналы конкретного сервиса.
Workflow не заменяет настройку Gunicorn и HTTPS: Gunicorn настроен, но HTTPS пока отсутствует.
