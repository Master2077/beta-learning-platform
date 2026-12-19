from celery import shared_task
from django.conf import settings
from django.core.mail import send_mass_mail

from .models import Course, Subscription


@shared_task
def send_course_update_email(course_id):
    """Отправляет отдельное письмо каждому подписчику обновлённого курса."""
    course = Course.objects.filter(pk=course_id).first()
    if course is None:
        return 0

    emails = list(
        Subscription.objects.filter(course_id=course_id)
        .exclude(user__email="")
        .values_list("user__email", flat=True)
        .distinct()
    )
    if not emails:
        return 0

    messages = [
        (
            "Обновление материалов курса",
            f'Материалы курса «{course.title}» обновлены. Зайдите в курс, чтобы ознакомиться с изменениями.',
            settings.DEFAULT_FROM_EMAIL,
            [email],
        )
        for email in emails
    ]
    return send_mass_mail(messages, fail_silently=False)
