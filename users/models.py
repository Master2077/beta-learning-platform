from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from .managers import UserManager


class User(AbstractUser):
    username = None
    email = models.EmailField("email", unique=True)
    phone = models.CharField("телефон", max_length=30, blank=True)
    city = models.CharField("город", max_length=150, blank=True)
    avatar = models.ImageField("аватарка", upload_to="users/avatars/", blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"
        ordering = ["pk"]

    def __str__(self):
        return self.email


class Payment(models.Model):
    class Status(models.TextChoices):
        UNKNOWN = "unknown", "Не проверен"
        UNPAID = "unpaid", "Не оплачен"
        PAID = "paid", "Оплачен"
        NO_PAYMENT_REQUIRED = "no_payment_required", "Оплата не требуется"

    class SessionStatus(models.TextChoices):
        UNKNOWN = "unknown", "Не проверена"
        OPEN = "open", "Открыта"
        COMPLETE = "complete", "Завершена"
        EXPIRED = "expired", "Истекла"

    class Method(models.TextChoices):
        CASH = "cash", "Наличные"
        TRANSFER = "transfer", "Перевод на счет"
        STRIPE = "stripe", "Stripe"

    user = models.ForeignKey("users.User", on_delete=models.PROTECT, related_name="payments")
    payment_date = models.DateTimeField(default=timezone.now)
    course = models.ForeignKey("materials.Course", on_delete=models.PROTECT, null=True, blank=True, related_name="payments")
    lesson = models.ForeignKey("materials.Lesson", on_delete=models.PROTECT, null=True, blank=True, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=8, choices=Method.choices)
    currency = models.CharField("валюта", max_length=3, blank=True)
    stripe_product_id = models.CharField("продукт Stripe", max_length=255, blank=True)
    stripe_price_id = models.CharField("цена Stripe", max_length=255, blank=True)
    stripe_session_id = models.CharField("сессия Stripe", max_length=255, blank=True)
    payment_url = models.URLField("ссылка на оплату", max_length=2048, blank=True)
    payment_status = models.CharField("статус оплаты", max_length=20, choices=Status.choices, default=Status.UNKNOWN)
    session_status = models.CharField("статус сессии", max_length=10, choices=SessionStatus.choices, default=SessionStatus.UNKNOWN)
    status_checked_at = models.DateTimeField("время проверки статуса", null=True, blank=True)

    class Meta:
        verbose_name = "платеж"
        verbose_name_plural = "платежи"
        ordering = ["-payment_date", "-pk"]
        constraints = [
            models.CheckConstraint(condition=(models.Q(course__isnull=False, lesson__isnull=True) | models.Q(course__isnull=True, lesson__isnull=False)), name="payment_exactly_one_target"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="payment_positive_amount"),
        ]
