from django.contrib.auth.models import AbstractUser
from django.db import models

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

    def __str__(self):
        return self.email
