from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Course, Lesson


class MaterialsAPITests(APITestCase):
    def test_anonymous_crud(self):
        for resource, model in (("course", Course), ("lesson", Lesson)):
            with self.subTest(resource=resource):
                list_url = reverse(f"materials:{resource}-list")
                payload = {"title": "Introduction", "description": "First steps"}
                if resource == "lesson":
                    payload["video_url"] = "https://example.com/video"
                response = self.client.post(list_url, payload, format="json")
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
                response = self.client.put(detail_url, payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(model.objects.get(pk=pk).title, "Updated title")

                response = self.client.patch(detail_url, {"description": "New description"}, format="json")
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                instance = model.objects.get(pk=pk)
                self.assertEqual(instance.description, "New description")
                self.assertEqual(instance.title, "Updated title")

                response = self.client.delete(detail_url)
                self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
                self.assertFalse(model.objects.filter(pk=pk).exists())
                self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_404_NOT_FOUND)

    def test_title_is_required(self):
        for resource in ("course", "lesson"):
            with self.subTest(resource=resource):
                response = self.client.post(reverse(f"materials:{resource}-list"), {}, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("title", response.data)

    def test_invalid_video_url_is_rejected(self):
        response = self.client.post(
            reverse("materials:lesson-list"),
            {"title": "Introduction", "video_url": "invalid-url"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("video_url", response.data)
