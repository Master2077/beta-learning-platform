from io import StringIO

from django.contrib.auth.models import Group
from django.core.management import call_command
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from ..models import User
from ..serializers import UserSerializer


class EmailRegressionTests(APITestCase):
    password = "Strong-regression-pass-72594"

    def setUp(self):
        self.user = User.objects.create_user(email="existing@example.com", password=self.password)

    def test_registration_rejects_normalized_duplicate(self):
        response = self.client.post('/api/register/', {
            'email': 'existing@EXAMPLE.COM', 'password': self.password,
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.data)
        self.assertEqual(User.objects.count(), 1)

    def test_normalized_registration_can_log_in(self):
        response = self.client.post('/api/register/', {
            'email': 'new@EXAMPLE.COM', 'password': self.password,
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['email'], 'new@example.com')
        self.assertEqual(self.client.post('/api/token/', {
            'email': 'new@example.com', 'password': self.password,
        }).status_code, 200)

    def test_authenticated_creation_rejects_normalized_duplicate(self):
        self.client.force_authenticate(self.user)
        response = self.client.post('/api/users/', {
            'email': 'existing@EXAMPLE.COM', 'password': self.password,
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.data)

    def test_update_normalizes_email_and_rejects_duplicate(self):
        self.client.force_authenticate(self.user)
        url = f'/api/users/{self.user.pk}/'
        for method in ('put', 'patch'):
            with self.subTest(method=method):
                # Нормализованный адрес самого текущего пользователя не считается дубликатом.
                response = getattr(self.client, method)(url, {'email': 'existing@EXAMPLE.COM'})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data['email'], 'existing@example.com')
        User.objects.create_user(email='taken@example.com')
        for method in ('put', 'patch'):
            response = getattr(self.client, method)(url, {'email': 'taken@EXAMPLE.COM'})
            self.assertEqual(response.status_code, 400)
            self.assertIn('email', response.data)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'existing@example.com')

    def test_create_conflict_between_validation_and_save_is_handled(self):
        serializer = UserSerializer(data={'email': 'raced@example.com', 'password': self.password})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        User.objects.create_user(email='raced@example.com')
        with self.assertRaises(ValidationError) as error:
            serializer.save()
        self.assertIn('email', error.exception.detail)
        self.assertEqual(User.objects.filter(email='raced@example.com').count(), 1)

    def test_update_conflict_rolls_back_password_and_email(self):
        serializer = UserSerializer(self.user, data={
            'email': 'raced@example.com', 'password': 'Another-strong-pass-13579',
        }, partial=True)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        User.objects.create_user(email='raced@example.com')
        with self.assertRaises(ValidationError) as error:
            serializer.save()
        self.assertIn('email', error.exception.detail)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'existing@example.com')
        self.assertTrue(self.user.check_password(self.password))


class GroupFixtureTests(APITestCase):
    def test_fixture_loads_without_fixed_ids_and_is_repeatable(self):
        unrelated = Group.objects.create(name='unrelated')
        for _ in range(2):
            call_command('loaddata', 'groups', stdout=StringIO())
        self.assertTrue(Group.objects.filter(pk=unrelated.pk, name='unrelated').exists())
        self.assertEqual(Group.objects.filter(name='moderators').count(), 1)
        group = Group.objects.get(name='moderators')
        self.assertSetEqual(set(group.permissions.values_list('codename', flat=True)), {
            'view_course', 'change_course', 'view_lesson', 'change_lesson',
        })

    def test_fixture_preserves_existing_group_membership(self):
        call_command('create_groups', stdout=StringIO())
        group = Group.objects.get(name='moderators')
        user = User.objects.create_user(email='moderator@example.com')
        user.groups.add(group)
        call_command('loaddata', 'groups', stdout=StringIO())
        self.assertEqual(Group.objects.get(name='moderators').pk, group.pk)
        self.assertTrue(user.groups.filter(pk=group.pk).exists())
        self.client.force_authenticate(user)
        self.assertEqual(self.client.post('/api/courses/', {'title': 'Forbidden'}).status_code, 403)
        self.assertEqual(self.client.post('/api/lessons/create/', {'title': 'Forbidden'}).status_code, 403)
