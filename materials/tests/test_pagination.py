from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import Group
from rest_framework.test import APITestCase

from users.models import User
from users.permissions import MODERATOR_GROUP
from ..models import Course, Lesson


class MaterialsPaginationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="pages@example.com")
        self.other = User.objects.create_user(email="other@example.com")
        self.client.force_authenticate(self.user)
        for model in (Course, Lesson):
            model.objects.bulk_create([model(title=f"Material {i}", owner=self.user) for i in range(105)])
            model.objects.create(title="Hidden", owner=self.other)

    def test_default_pages_and_navigation(self):
        for url, model in (("/api/courses/", Course), ("/api/lessons/", Lesson)):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["count"], 105)
                self.assertEqual(len(response.data["results"]), 10)
                self.assertIsNone(response.data["previous"])
                self.assertEqual(parse_qs(urlsplit(response.data["next"]).query)["page"], ["2"])
                first_ids = [item["id"] for item in response.data["results"]]
                second = self.client.get(url, {"page": 2})
                second_ids = [item["id"] for item in second.data["results"]]
                expected = list(model.objects.filter(owner=self.user).values_list("pk", flat=True)[:20])
                self.assertEqual(first_ids + second_ids, expected)
                self.assertIsNotNone(second.data["previous"])
                last = self.client.get(url, {"page": "last"})
                self.assertEqual(len(last.data["results"]), 5)
                self.assertIsNone(last.data["next"])

    def test_custom_size_and_maximum(self):
        for url in ("/api/courses/", "/api/lessons/"):
            for requested, expected in ((3, 3), (1000, 100), (0, 10), (-1, 10), ("bad", 10)):
                with self.subTest(url=url, page_size=requested):
                    response = self.client.get(url, {"page_size": requested})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(len(response.data["results"]), expected)
                    self.assertEqual(response.data["count"], 105)

    def test_invalid_page(self):
        for url in ("/api/courses/", "/api/lessons/"):
            for page in (0, -1, 999, "bad"):
                with self.subTest(url=url, page=page):
                    self.assertEqual(self.client.get(url, {"page": page}).status_code, 404)

    def test_empty_list_and_moderator_visibility(self):
        empty_user = User.objects.create_user(email="empty@example.com")
        self.client.force_authenticate(empty_user)
        for url in ("/api/courses/", "/api/lessons/"):
            self.assertEqual(self.client.get(url).data, {
                "count": 0, "next": None, "previous": None, "results": [],
            })
        empty_user.groups.add(Group.objects.create(name=MODERATOR_GROUP))
        for url in ("/api/courses/", "/api/lessons/"):
            response = self.client.get(url)
            self.assertEqual(response.data["count"], 106)
            self.assertEqual(len(response.data["results"]), 10)
