from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal


class Course(models.Model):
    updated_at = models.DateTimeField("дата последнего обновления", auto_now=True)
    price = models.DecimalField(
        "цена в USD", max_digits=8, decimal_places=2, default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00")), MaxValueValidator(Decimal("999999.99"))],
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        related_name="courses", verbose_name="владелец", null=True, blank=True,
    )
    title = models.CharField("название", max_length=255)
    preview = models.ImageField("превью", upload_to="courses/previews/", blank=True)
    description = models.TextField("описание", blank=True)

    class Meta:
        verbose_name = "курс"
        verbose_name_plural = "курсы"
        ordering = ["pk"]

    def __str__(self):
        return self.title


class Subscription(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="subscriptions", verbose_name="пользователь",
    )
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE,
        related_name="subscriptions", verbose_name="курс",
    )

    class Meta:
        verbose_name = "подписка"
        verbose_name_plural = "подписки"
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["user", "course"], name="unique_user_course_subscription"),
        ]

    def __str__(self):
        return f"{self.user_id}: {self.course_id}"


class Lesson(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        related_name="lessons", verbose_name="владелец", null=True, blank=True,
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.SET_NULL,
        related_name="lessons",
        verbose_name="курс",
        null=True,
        blank=True,
    )
    title = models.CharField("название", max_length=255)
    description = models.TextField("описание", blank=True)
    preview = models.ImageField("превью", upload_to="lessons/previews/", blank=True)
    video_url = models.URLField("ссылка на видео", max_length=500, blank=True)

    class Meta:
        verbose_name = "урок"
        verbose_name_plural = "уроки"
        ordering = ["pk"]

    def __str__(self):
        return self.title
