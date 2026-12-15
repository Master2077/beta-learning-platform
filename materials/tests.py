from django.urls import reverse
from django.contrib.auth.models import Group
from django.core.management import call_command
from io import StringIO
from rest_framework import status
from rest_framework.test import APITestCase
from users.models import User
from users.permissions import MODERATOR_GROUP

from .models import Course, Lesson


class MaterialsAPITests(APITestCase):
    def setUp(self):
        user = User.objects.create_user(email="student@example.com", password="Test-pass-7836")
        response = self.client.post(reverse("users:token_obtain_pair"), {
            "email": user.email, "password": "Test-pass-7836",
        })
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")

    def test_authenticated_crud(self):
        for resource, model in (("course", Course), ("lesson", Lesson)):
            with self.subTest(resource=resource):
                list_url = reverse(f"materials:{resource}-list")
                payload = {"title": "Introduction", "description": "First steps"}
                if resource == "lesson":
                    payload["video_url"] = "https://example.com/video"
                create_url = reverse("materials:lesson-create") if resource == "lesson" else list_url
                response = self.client.post(create_url, payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_201_CREATED)
                pk = response.data["id"]
                detail_url = reverse(f"materials:{resource}-detail", args=[pk])

                response = self.client.get(list_url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual([item["id"] for item in response.data], [pk])
                response = self.client.get(detail_url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                for field, value in payload.items():
                    self.assertEqual(response.data[field], value)

                payload["title"] = "Updated title"
                update_url = reverse("materials:lesson-update", args=[pk]) if resource == "lesson" else detail_url
                response = self.client.put(update_url, payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(model.objects.get(pk=pk).title, "Updated title")

                response = self.client.patch(update_url, {"description": "New description"}, format="json")
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                instance = model.objects.get(pk=pk)
                self.assertEqual(instance.description, "New description")
                self.assertEqual(instance.title, "Updated title")

                delete_url = reverse("materials:lesson-delete", args=[pk]) if resource == "lesson" else detail_url
                response = self.client.delete(delete_url)
                self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
                self.assertFalse(model.objects.filter(pk=pk).exists())
                self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_404_NOT_FOUND)

    def test_title_is_required(self):
        for resource in ("course", "lesson"):
            with self.subTest(resource=resource):
                response = self.client.post(reverse("materials:lesson-create" if resource == "lesson" else "materials:course-list"), {}, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("title", response.data)

    def test_invalid_video_url_is_rejected(self):
        response = self.client.post(
            reverse("materials:lesson-create"),
            {"title": "Introduction", "video_url": "invalid-url"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("video_url", response.data)


class ModeratorPermissionsTests(APITestCase):
    def setUp(self):
        call_command("create_groups", stdout=StringIO())
        self.group = Group.objects.get(name=MODERATOR_GROUP)
        self.user = User.objects.create_user(email="moderator@example.com")
        self.user.groups.add(self.group)
        self.client.force_authenticate(self.user)

    def test_group_command_is_repeatable_and_sets_only_expected_permissions(self):
        call_command("create_groups", stdout=StringIO())
        self.assertEqual(Group.objects.filter(name=MODERATOR_GROUP).count(), 1)
        self.assertSetEqual(set(self.group.permissions.values_list("codename", flat=True)), {
            "view_course", "change_course", "view_lesson", "change_lesson",
        })

    def test_moderator_can_read_and_edit_but_cannot_create_or_delete(self):
        for resource, model in (("course", Course), ("lesson", Lesson)):
            with self.subTest(resource=resource):
                obj = model.objects.create(title="Existing material")
                list_url = reverse(f"materials:{resource}-list")
                detail_url = reverse(f"materials:{resource}-detail", args=[obj.pk])
                create_url = reverse("materials:lesson-create") if resource == "lesson" else list_url
                update_url = reverse("materials:lesson-update", args=[obj.pk]) if resource == "lesson" else detail_url
                delete_url = reverse("materials:lesson-delete", args=[obj.pk]) if resource == "lesson" else detail_url
                self.assertEqual(self.client.get(list_url).status_code, 200)
                self.assertEqual(self.client.get(detail_url).status_code, 200)
                self.assertEqual(self.client.put(update_url, {"title": "Edited"}).status_code, 200)
                self.assertEqual(self.client.patch(update_url, {"description": "Updated"}).status_code, 200)
                obj.refresh_from_db()
                self.assertEqual(obj.title, "Edited")
                self.assertEqual(obj.description, "Updated")
                self.assertEqual(self.client.post(create_url, {"title": "Forbidden"}).status_code, 403)
                self.assertFalse(model.objects.filter(title="Forbidden").exists())
                self.assertEqual(self.client.delete(delete_url).status_code, 403)
                self.assertTrue(model.objects.filter(pk=obj.pk).exists())

    def test_group_removal_restores_creation(self):
        self.user.groups.remove(self.group)
        self.assertEqual(self.client.post(reverse("materials:course-list"), {"title": "Allowed"}).status_code, 201)
