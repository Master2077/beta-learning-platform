from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework.test import APITestCase

from users.models import User
from users.permissions import MODERATOR_GROUP
from ..models import Course, Subscription


class SubscriptionTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="subscriber@example.com")
        self.other = User.objects.create_user(email="other@example.com")
        self.course = Course.objects.create(title="Python", owner=self.user)
        self.url = reverse("materials:course-subscribe", args=[self.course.pk])
        self.client.force_authenticate(self.user)

    def test_post_toggles_subscription_and_ignores_submitted_user(self):
        for expected_status, subscribed in ((201, True), (200, False), (201, True)):
            response = self.client.post(self.url, {"user": self.other.pk})
            self.assertEqual(response.status_code, expected_status)
            self.assertEqual(response.data["is_subscribed"], subscribed)
            self.assertEqual(response.data["course"], self.course.pk)
            self.assertEqual(Subscription.objects.filter(user=self.user, course=self.course).exists(), subscribed)
            self.assertFalse(Subscription.objects.filter(user=self.other).exists())

    def test_requires_authentication_and_rejects_foreign_or_missing_courses(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(self.url).status_code, 401)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(self.url).status_code, 404)
        self.assertEqual(self.client.post(reverse("materials:course-subscribe", args=[99999])).status_code, 404)
        self.assertFalse(Subscription.objects.exists())

    def test_moderator_can_subscribe_without_changing_other_subscriptions(self):
        self.other.groups.add(Group.objects.create(name=MODERATOR_GROUP))
        existing = Subscription.objects.create(user=self.user, course=self.course)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(self.url).status_code, 201)
        self.assertEqual(Subscription.objects.filter(course=self.course).count(), 2)
        self.assertEqual(self.client.post(self.url).status_code, 200)
        self.assertTrue(Subscription.objects.filter(pk=existing.pk).exists())

    def test_database_rejects_duplicate_subscription(self):
        Subscription.objects.create(user=self.user, course=self.course)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Subscription.objects.create(user=self.user, course=self.course)
        self.assertEqual(Subscription.objects.count(), 1)

    def test_subscriptions_are_removed_with_user_or_course(self):
        Subscription.objects.create(user=self.user, course=self.course)
        self.course.delete()
        self.assertFalse(Subscription.objects.exists())
        course = Course.objects.create(title="Another", owner=self.other)
        Subscription.objects.create(user=self.user, course=course)
        self.user.delete()
        self.assertFalse(Subscription.objects.exists())
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())

    def test_get_does_not_toggle_subscription(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertFalse(Subscription.objects.exists())

    def test_course_detail_reflects_subscription_toggle(self):
        detail = reverse("materials:course-detail", args=[self.course.pk])
        self.assertIs(self.client.get(detail).data["is_subscribed"], False)
        self.client.post(self.url)
        self.assertIs(self.client.get(detail).data["is_subscribed"], True)
        self.client.post(self.url)
        self.assertIs(self.client.get(detail).data["is_subscribed"], False)

    def test_course_list_reports_only_current_users_subscriptions(self):
        second = Course.objects.create(title="Another", owner=self.user)
        Subscription.objects.create(user=self.user, course=self.course)
        Subscription.objects.create(user=self.other, course=second)
        response = self.client.get(reverse("materials:course-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item["id"]: item["is_subscribed"] for item in response.data["results"]},
            {self.course.pk: True, second.pk: False},
        )
        self.other.groups.add(Group.objects.create(name=MODERATOR_GROUP))
        self.client.force_authenticate(self.other)
        response = self.client.get(reverse("materials:course-list"))
        self.assertEqual(
            {item["id"]: item["is_subscribed"] for item in response.data["results"]},
            {self.course.pk: False, second.pk: True},
        )

    def test_subscription_flag_is_read_only(self):
        response = self.client.post('/api/courses/', {"title": "New", "is_subscribed": True})
        self.assertEqual(response.status_code, 201)
        self.assertIs(response.data["is_subscribed"], False)
        response = self.client.patch(
            reverse("materials:course-detail", args=[self.course.pk]), {"is_subscribed": True},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIs(response.data["is_subscribed"], False)
        self.assertFalse(Subscription.objects.exists())
