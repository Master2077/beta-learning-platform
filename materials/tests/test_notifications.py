from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.core import mail
from django.db import transaction
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from users.models import User
from users.permissions import MODERATOR_GROUP
from materials.models import Course, Subscription
from materials.tasks import send_course_update_email


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="courses@example.com",
)
class CourseNotificationTests(APITestCase):
    """Проверки постановки рассылки в очередь и выбора получателей."""

    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.subscriber = User.objects.create_user(email="subscriber@example.com")
        self.other = User.objects.create_user(email="other@example.com")
        self.moderator = User.objects.create_user(email="moderator@example.com")
        self.moderator.groups.add(Group.objects.create(name=MODERATOR_GROUP))
        self.course = Course.objects.create(title="Основы Python", owner=self.owner)
        Course.objects.filter(pk=self.course.pk).update(updated_at=timezone.now() - timedelta(hours=5))
        other_course = Course.objects.create(title="Другой курс", owner=self.other)
        Subscription.objects.create(user=self.owner, course=self.course)
        Subscription.objects.create(user=self.subscriber, course=self.course)
        Subscription.objects.create(user=self.other, course=other_course)
        self.url = f"/api/courses/{self.course.pk}/"
        self.client.force_authenticate(self.owner)

    def test_owner_and_moderator_updates_enqueue_after_commit(self):
        for user in (self.owner, self.moderator):
            for method in ("put", "patch"):
                with self.subTest(user=user.email, method=method):
                    Course.objects.filter(pk=self.course.pk).update(updated_at=timezone.now() - timedelta(hours=5))
                    self.client.force_authenticate(user)
                    with patch("materials.views.send_course_update_email.delay") as delay:
                        with self.captureOnCommitCallbacks(execute=True):
                            response = getattr(self.client, method)(self.url, {"title": "Новая версия"})
                            self.assertEqual(response.status_code, 200)
                            delay.assert_not_called()
                        delay.assert_called_once_with(self.course.pk)
                    self.course.refresh_from_db()
                    self.assertEqual(self.course.title, "Новая версия")

    def test_four_hour_boundary_and_timestamp_update(self):
        now = timezone.now()
        for elapsed, expected in (
            (timedelta(hours=3, minutes=59), False),
            (timedelta(hours=4), False),
            (timedelta(hours=4, seconds=1), True),
        ):
            with self.subTest(elapsed=elapsed):
                Course.objects.filter(pk=self.course.pk).update(updated_at=now - elapsed)
                with patch("materials.views.timezone.now", return_value=now):
                    with patch("materials.views.send_course_update_email.delay") as delay:
                        with self.captureOnCommitCallbacks(execute=True):
                            response = self.client.patch(self.url, {"description": "Изменения"})
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(delay.call_count, int(expected))
                self.course.refresh_from_db()
                self.assertEqual(self.course.updated_at, now)

    def test_each_update_restarts_the_four_hour_interval(self):
        now = timezone.now()
        with patch("materials.views.send_course_update_email.delay") as delay:
            for hours, expected_count in ((0, 1), (3, 1), (6, 1), (11, 2)):
                with patch("materials.views.timezone.now", return_value=now + timedelta(hours=hours)):
                    with self.captureOnCommitCallbacks(execute=True):
                        response = self.client.patch(self.url, {"description": f"Изменение {hours}"})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(delay.call_count, expected_count)

    def test_new_course_does_not_notify_immediately(self):
        course = Course.objects.create(title="Новый курс", owner=self.owner)
        with patch("materials.views.send_course_update_email.delay") as delay:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.patch(f"/api/courses/{course.pk}/", {"description": "Изменения"})
            self.assertEqual(response.status_code, 200)
            delay.assert_not_called()

    def test_invalid_or_forbidden_updates_do_not_enqueue(self):
        self.course.refresh_from_db()
        original_updated_at = self.course.updated_at
        for user, payload, expected in (
            (self.owner, {"title": ""}, 400),
            (self.other, {"title": "Изменения"}, 404),
            (None, {"title": "Изменения"}, 401),
        ):
            with self.subTest(expected=expected):
                self.client.force_authenticate(user)
                with patch("materials.views.send_course_update_email.delay") as delay:
                    with self.captureOnCommitCallbacks(execute=True):
                        self.assertEqual(self.client.patch(self.url, payload).status_code, expected)
                    delay.assert_not_called()
                self.course.refresh_from_db()
                self.assertEqual(self.course.updated_at, original_updated_at)

    def test_rollback_does_not_enqueue(self):
        with patch("materials.views.send_course_update_email.delay") as delay:
            with self.captureOnCommitCallbacks(execute=True):
                with transaction.atomic():
                    self.assertEqual(self.client.patch(self.url, {"title": "Откат"}).status_code, 200)
                    transaction.set_rollback(True)
            delay.assert_not_called()
        self.course.refresh_from_db()
        self.assertEqual(self.course.title, "Основы Python")

    def test_creation_does_not_enqueue(self):
        with patch("materials.views.send_course_update_email.delay") as delay:
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.client.post("/api/courses/", {"title": "Новый"}).status_code, 201)
            delay.assert_not_called()

    def test_task_sends_separate_emails_only_to_course_subscribers(self):
        self.assertEqual(send_course_update_email.run(self.course.pk), 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual({message.to[0] for message in mail.outbox}, {self.owner.email, self.subscriber.email})
        for message in mail.outbox:
            self.assertEqual(len(message.to), 1)
            self.assertIn(self.course.title, message.body)
            self.assertEqual(message.from_email, "courses@example.com")

    def test_unsubscribed_user_does_not_receive_email(self):
        Subscription.objects.filter(user=self.subscriber, course=self.course).delete()
        self.assertEqual(send_course_update_email.run(self.course.pk), 1)
        self.assertEqual(mail.outbox[0].to, [self.owner.email])

    def test_no_subscribers_or_deleted_course(self):
        Subscription.objects.filter(course=self.course).delete()
        with patch("materials.tasks.send_mass_mail") as send:
            self.assertEqual(send_course_update_email.run(self.course.pk), 0)
            course_id = self.course.pk
            self.course.delete()
            self.assertEqual(send_course_update_email.run(course_id), 0)
            send.assert_not_called()

    def test_mail_errors_are_not_hidden(self):
        with patch("materials.tasks.send_mass_mail", side_effect=OSError("SMTP unavailable")):
            with self.assertRaises(OSError):
                send_course_update_email.run(self.course.pk)
