from datetime import datetime, timedelta, timezone as datetime_timezone
from unittest.mock import patch

from django.conf import settings
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from config.celery import app
from users.models import User
from users.tasks import deactivate_inactive_users


class InactiveUserTaskTests(APITestCase):
    """Проверяет блокировку по дате входа и последующую авторизацию."""

    def setUp(self):
        self.now = datetime(2026, 12, 18, 0, 0, tzinfo=datetime_timezone.utc)
        self.password = "Strong-test-password-123"
        self.stale = User.objects.create_user(
            email="stale@example.com", password=self.password,
            last_login=self.now - timedelta(days=30, seconds=1),
        )
        self.recent = User.objects.create_user(
            email="recent@example.com", password=self.password,
            last_login=self.now - timedelta(days=29),
        )
        self.boundary = User.objects.create_user(
            email="boundary@example.com", last_login=self.now - timedelta(days=30),
        )
        self.never_logged_in = User.objects.create_user(email="new@example.com")
        self.inactive = User.objects.create_user(
            email="inactive@example.com", is_active=False,
            last_login=self.now - timedelta(days=60),
        )

    def run_task(self):
        with patch("users.tasks.timezone.now", return_value=self.now):
            return deactivate_inactive_users.run()

    def test_only_users_absent_more_than_30_days_are_blocked(self):
        self.assertEqual(self.run_task(), 1)
        for user, expected in (
            (self.stale, False), (self.recent, True), (self.boundary, True),
            (self.never_logged_in, True), (self.inactive, False),
        ):
            with self.subTest(email=user.email):
                user.refresh_from_db()
                self.assertEqual(user.is_active, expected)
        self.assertEqual(self.run_task(), 0)

    def test_successful_jwt_login_updates_last_login(self):
        before = self.recent.last_login
        response = self.client.post("/api/token/", {
            "email": self.recent.email, "password": self.password,
        })
        self.assertEqual(response.status_code, 200)
        self.recent.refresh_from_db()
        self.assertGreater(self.recent.last_login, before)

    def test_failed_login_does_not_update_last_login(self):
        before = self.stale.last_login
        response = self.client.post("/api/token/", {
            "email": self.stale.email, "password": "wrong",
        })
        self.assertEqual(response.status_code, 401)
        self.stale.refresh_from_db()
        self.assertEqual(self.stale.last_login, before)

    def test_blocked_user_cannot_log_in_or_use_existing_access_token(self):
        token = str(RefreshToken.for_user(self.stale).access_token)
        self.run_task()
        self.assertEqual(self.client.post("/api/token/", {
            "email": self.stale.email, "password": self.password,
        }).status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.client.get("/api/courses/").status_code, 401)

    def test_beat_schedule_and_timezone(self):
        app.autodiscover_tasks(force=True)
        entry = settings.CELERY_BEAT_SCHEDULE["deactivate-inactive-users-daily"]
        self.assertIn(entry["task"], app.tasks)
        self.assertEqual(entry["schedule"].hour, {3})
        self.assertEqual(entry["schedule"].minute, {0})
        self.assertEqual(entry["schedule"].day_of_week, set(range(7)))
        self.assertEqual(settings.TIME_ZONE, "Europe/Moscow")
        self.assertEqual(app.conf.timezone, settings.TIME_ZONE)
        self.assertTrue(settings.USE_TZ)
