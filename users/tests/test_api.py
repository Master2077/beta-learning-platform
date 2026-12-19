from datetime import timedelta

from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from materials.models import Course
from ..models import Payment, User


class UserAPITests(APITestCase):
    password = "Strong-test-pass-78291"

    def setUp(self):
        self.user = User.objects.create_user(email="member@example.com", password=self.password)

    def authenticate(self):
        response = self.client.post(reverse("users:token_obtain_pair"), {
            "email": self.user.email, "password": self.password,
        })
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return response.data

    def test_registration_hashes_password_and_does_not_grant_privileges(self):
        response = self.client.post(reverse("users:register"), {
            "email": "new@example.com", "password": self.password,
            "is_staff": True, "is_superuser": True,
        })
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.data)
        user = User.objects.get(email="new@example.com")
        self.assertTrue(user.check_password(self.password))
        self.assertNotEqual(user.password, self.password)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_registration_validation(self):
        for data in (
            {"email": "new@example.com"},
            {"email": "new@example.com", "password": "123"},
            {"email": "bad-email", "password": self.password},
            {"email": self.user.email, "password": self.password},
        ):
            with self.subTest(data=data):
                self.assertEqual(self.client.post(reverse("users:register"), data).status_code, 400)

    def test_all_resource_endpoints_require_authentication(self):
        routes = [
            ("/api/", ["get"]),
            ("/api/courses/", ["get", "post"]),
            ("/api/courses/1/", ["get", "put", "patch", "delete"]),
            ("/api/lessons/", ["get"]),
            ("/api/lessons/create/", ["post"]),
            ("/api/lessons/1/", ["get"]),
            ("/api/lessons/1/update/", ["put", "patch"]),
            ("/api/lessons/1/delete/", ["delete"]),
            ("/api/users/", ["get", "post"]),
            ("/api/users/1/", ["get", "put", "patch", "delete"]),
            ("/api/payments/", ["get"]),
        ]
        for url, methods in routes:
            for method in methods:
                with self.subTest(url=url, method=method):
                    self.assertEqual(getattr(self.client, method)(url).status_code, 401)

    def test_token_refresh_and_invalid_tokens(self):
        tokens = self.authenticate()
        self.client.credentials()
        response = self.client.post(reverse("users:token_refresh"), {"refresh": tokens["refresh"]})
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        self.assertEqual(self.client.get('/api/payments/').status_code, 200)
        expired = AccessToken.for_user(self.user)
        expired.set_exp(lifetime=timedelta(seconds=-1))
        for token in ("invalid-token", str(expired), tokens["refresh"]):
            self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            self.assertEqual(self.client.get('/api/users/').status_code, 401)
        self.client.credentials()
        self.assertEqual(self.client.post(reverse("users:token_obtain_pair"), {
            "email": self.user.email, "password": "wrong",
        }).status_code, 401)
        self.assertEqual(self.client.post(reverse("users:token_refresh"), {"refresh": "bad"}).status_code, 401)

    def test_user_crud(self):
        self.authenticate()
        response = self.client.post('/api/users/', {"email": "other@example.com", "password": self.password})
        self.assertEqual(response.status_code, 201)
        url = f"/api/users/{response.data['id']}/"
        self.assertEqual(self.client.patch(url, {"password": "Attack-pass-4982"}).status_code, 404)
        self.user = User.objects.get(pk=response.data["id"])
        self.authenticate()
        self.assertEqual(self.client.get('/api/users/').status_code, 200)
        self.assertNotIn("password", self.client.get(url).data)
        response = self.client.put(url, {"email": "changed@example.com", "city": "Moscow"})
        self.assertEqual(response.status_code, 200)
        user = User.objects.get(email="changed@example.com")
        self.assertTrue(user.check_password(self.password))
        response = self.client.patch(url, {"password": "Updated-strong-pass-3462"})
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Updated-strong-pass-3462"))
        self.assertNotIn("password", response.data)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.client.force_authenticate(User.objects.get(email="member@example.com"))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_user_with_payments_cannot_be_deleted(self):
        self.authenticate()
        course = Course.objects.create(title="Python")
        Payment.objects.create(user=self.user, course=course, amount="100.00", payment_method="cash")
        self.assertEqual(self.client.delete(f'/api/users/{self.user.pk}/').status_code, 409)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
