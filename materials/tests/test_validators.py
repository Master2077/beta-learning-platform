from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from users.models import User
from ..models import Course, Lesson
from ..validators import validate_material_links, validate_youtube_url


class LinkValidatorTests(SimpleTestCase):
    def test_allowed_video_links(self):
        for value in ("", "https://youtube.com/watch?v=123", "https://www.youtube.com/watch?v=123",
                      "https://m.youtube.com/shorts/123", "https://YOUTUBE.COM/watch?v=123"):
            with self.subTest(value=value):
                validate_youtube_url(value)

    def test_forbidden_video_links(self):
        for value in (
            "https://example.com/video", "https://youtu.be/123", "https://notyoutube.com/video",
            "https://youtube.com.example.org/video", "https://youtube.com@example.org/video",
            "https://example.org/?next=https://youtube.com", "ftp://youtube.com/video",
            "https://user@youtube.com/video", "https://youtube.com\\@example.org/video",
            "https://[broken", "invalid-url",
        ):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_youtube_url(value)

    def test_text_links(self):
        for text in ("", "Введение в Python 3.12", "Видео: https://youtube.com/watch?v=123.",
                     "[Видео](https://www.youtube.com/watch?v=123)", "youtube.com/watch?v=123"):
            validate_material_links(text)
        for text in (
            "https://youtube.com/watch?v=123 и https://example.com/course",
            '[Курс](https://example.com/course)', '<a href="//example.com/course">Курс</a>',
            "Смотрите www.example.com", "Курс на example.org/lesson", "https://127.0.0.1/video",
        ):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                validate_material_links(text)


class MaterialLinkAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="links@example.com")
        self.client.force_authenticate(self.user)

    def test_create_rejects_external_links_in_both_material_types(self):
        for model, url in ((Course, '/api/courses/'), (Lesson, '/api/lessons/create/')):
            for field in ('title', 'description'):
                with self.subTest(model=model.__name__, field=field):
                    response = self.client.post(url, {'title': 'Introduction', field: 'https://example.com'})
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(field, response.data)
                    self.assertFalse(model.objects.exists())
        response = self.client.post('/api/lessons/create/', {
            'title': 'Introduction', 'video_url': 'https://example.com/video',
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn('video_url', response.data)

    def test_create_accepts_youtube_and_blank_optional_fields(self):
        for url in ('/api/courses/', '/api/lessons/create/'):
            response = self.client.post(url, {
                'title': 'Introduction', 'description': 'https://youtube.com/watch?v=123',
            })
            self.assertEqual(response.status_code, 201)
        for video in ('', 'https://www.youtube.com/watch?v=123'):
            response = self.client.post('/api/lessons/create/', {'title': 'Video', 'video_url': video})
            self.assertEqual(response.status_code, 201)

    def test_put_and_patch_reject_links_without_changing_saved_data(self):
        for model, template in ((Course, '/api/courses/{}/'), (Lesson, '/api/lessons/{}/update/')):
            obj = model.objects.create(title='Original', owner=self.user)
            fields = ('title', 'description', 'video_url') if model is Lesson else ('title', 'description')
            for method in ('put', 'patch'):
                for field in fields:
                    with self.subTest(model=model.__name__, method=method, field=field):
                        response = getattr(self.client, method)(template.format(obj.pk), {
                            'title': 'Changed', field: 'https://youtube.com.evil.example/video',
                        })
                        self.assertEqual(response.status_code, 400)
                        self.assertIn(field, response.data)
                        obj.refresh_from_db()
                        self.assertEqual(obj.title, 'Original')
                        self.assertEqual(obj.description, '')
            response = self.client.patch(template.format(obj.pk), {'description': 'https://youtube.com/watch?v=123'})
            self.assertEqual(response.status_code, 200)
