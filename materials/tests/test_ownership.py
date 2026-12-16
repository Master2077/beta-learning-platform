from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APITestCase

from users.models import User
from users.permissions import MODERATOR_GROUP
from ..models import Course, Lesson


class OwnershipTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.other = User.objects.create_user(email="other@example.com")
        self.moderator = User.objects.create_user(email="moderator@example.com")
        self.moderator.groups.add(Group.objects.create(name=MODERATOR_GROUP))
        self.course = Course.objects.create(title="Own", owner=self.owner)
        self.foreign_course = Course.objects.create(title="Other", owner=self.other)
        self.lesson = Lesson.objects.create(title="Own", owner=self.owner, course=self.course)
        self.foreign_lesson = Lesson.objects.create(title="Other", owner=self.other, course=self.course)
        self.client.force_authenticate(self.owner)

    def test_lists_and_nested_lessons_hide_foreign_objects(self):
        Course.objects.create(title="Legacy")
        Lesson.objects.create(title="Legacy", course=self.course)
        response = self.client.get('/api/courses/')
        self.assertEqual([item['id'] for item in response.data["results"]], [self.course.pk])
        self.assertEqual(response.data["results"][0]['lessons_count'], 1)
        self.assertEqual([item['id'] for item in response.data["results"][0]['lessons']], [self.lesson.pk])
        response = self.client.get('/api/lessons/')
        self.assertEqual([item['id'] for item in response.data["results"]], [self.lesson.pk])
        self.client.force_authenticate(self.moderator)
        response = self.client.get(f'/api/courses/{self.course.pk}/')
        self.assertEqual(response.data['lessons_count'], 3)
        self.assertEqual(len(response.data['lessons']), 3)

    def test_foreign_detail_update_and_delete_are_denied(self):
        for resource, obj in (("course", self.foreign_course), ("lesson", self.foreign_lesson)):
            detail = reverse(f'materials:{resource}-detail', args=[obj.pk])
            update = reverse('materials:lesson-update', args=[obj.pk]) if resource == 'lesson' else detail
            delete = reverse('materials:lesson-delete', args=[obj.pk]) if resource == 'lesson' else detail
            with self.subTest(resource=resource):
                self.assertEqual(self.client.get(detail).status_code, 404)
                self.assertEqual(self.client.put(update, {'title': 'Stolen'}).status_code, 404)
                self.assertEqual(self.client.patch(update, {'title': 'Stolen'}).status_code, 404)
                self.assertEqual(self.client.delete(delete).status_code, 404)
                obj.refresh_from_db()
                self.assertEqual(obj.title, 'Other')

    def test_owner_is_assigned_and_cannot_be_changed(self):
        for resource, model in (("course", Course), ("lesson", Lesson)):
            create = reverse('materials:lesson-create' if resource == 'lesson' else 'materials:course-list')
            response = self.client.post(create, {'title': 'New', 'owner': self.other.pk})
            self.assertEqual(response.status_code, 201)
            obj = model.objects.get(pk=response.data['id'])
            self.assertEqual(obj.owner, self.owner)
            update = reverse('materials:lesson-update' if resource == 'lesson' else 'materials:course-detail', args=[obj.pk])
            self.assertEqual(self.client.patch(update, {'owner': self.other.pk}).status_code, 200)
            obj.refresh_from_db()
            self.assertEqual(obj.owner, self.owner)

    def test_lesson_cannot_be_attached_to_foreign_course(self):
        self.assertEqual(self.client.post('/api/lessons/create/', {
            'title': 'New', 'course': self.foreign_course.pk,
        }).status_code, 400)
        self.assertEqual(self.client.patch(f'/api/lessons/{self.lesson.pk}/update/', {
            'course': self.foreign_course.pk,
        }).status_code, 400)
        self.client.force_authenticate(self.moderator)
        self.assertEqual(self.client.patch(f'/api/lessons/{self.lesson.pk}/update/', {
            'course': self.foreign_course.pk,
        }).status_code, 200)

    def test_superuser_without_moderator_group_has_no_ownership_bypass(self):
        self.owner.is_staff = self.owner.is_superuser = True
        self.owner.save()
        self.assertEqual(self.client.get(f'/api/courses/{self.foreign_course.pk}/').status_code, 404)

    def test_anonymous_user_cannot_use_any_lesson_crud_operation(self):
        self.client.force_authenticate(None)
        for method, url, data in (
            ('get', '/api/lessons/', {}),
            ('post', '/api/lessons/create/', {'title': 'New lesson'}),
            ('get', f'/api/lessons/{self.lesson.pk}/', {}),
            ('put', f'/api/lessons/{self.lesson.pk}/update/', {'title': 'Changed'}),
            ('patch', f'/api/lessons/{self.lesson.pk}/update/', {'title': 'Changed'}),
            ('delete', f'/api/lessons/{self.lesson.pk}/delete/', {}),
        ):
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(self.client, method)(url, data).status_code, 401)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.title, 'Own')
        self.assertEqual(Lesson.objects.count(), 2)

    def test_missing_lesson_returns_not_found(self):
        missing_pk = self.foreign_lesson.pk + 1000
        for method, url in (
            ('get', f'/api/lessons/{missing_pk}/'),
            ('put', f'/api/lessons/{missing_pk}/update/'),
            ('patch', f'/api/lessons/{missing_pk}/update/'),
            ('delete', f'/api/lessons/{missing_pk}/delete/'),
        ):
            with self.subTest(method=method):
                self.assertEqual(getattr(self.client, method)(url, {'title': 'Missing'}).status_code, 404)
