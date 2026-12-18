from datetime import timedelta

from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone


@shared_task
def deactivate_inactive_users():
    """Блокирует пользователей, последний вход которых был более 30 дней назад.

    Пользователи без даты последнего входа не блокируются: для них
    невозможно определить срок отсутствия по полю last_login.
    """
    cutoff = timezone.now() - timedelta(days=30)
    return get_user_model().objects.filter(
        is_active=True,
        last_login__lt=cutoff,
    ).update(is_active=False)
