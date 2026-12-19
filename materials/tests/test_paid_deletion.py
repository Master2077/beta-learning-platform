from django.contrib.auth.models import Group
from rest_framework.test import APITestCase

from users.models import Payment, User
from users.permissions import MODERATOR_GROUP
from ..models import Course, Lesson


class PaidMaterialDeletionTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email='owner@example.com')
        self.client.force_authenticate(self.owner)

    def test_paid_material_returns_conflict_and_preserves_data(self):
        for model, route in ((Course, '/api/courses/{}/'), (Lesson, '/api/lessons/{}/delete/')):
            with self.subTest(model=model.__name__):
                obj = model.objects.create(title='Paid material', owner=self.owner)
                payment = Payment.objects.create(
                    user=self.owner, amount='100.00', payment_method='cash',
                    **{model.__name__.lower(): obj},
                )
                response = self.client.delete(route.format(obj.pk))
                self.assertEqual(response.status_code, 409)
                self.assertIn('detail', response.data)
                self.assertEqual(response.data['detail'].code, 'material_has_payments')
                self.assertTrue(model.objects.filter(pk=obj.pk).exists())
                self.assertTrue(Payment.objects.filter(pk=payment.pk).exists())

    def test_permission_checks_precede_payment_conflict(self):
        other = User.objects.create_user(email='other@example.com')
        moderator = User.objects.create_user(email='moderator@example.com')
        moderator.groups.add(Group.objects.create(name=MODERATOR_GROUP))
        for model, route in ((Course, '/api/courses/{}/'), (Lesson, '/api/lessons/{}/delete/')):
            obj = model.objects.create(title='Paid material', owner=self.owner)
            Payment.objects.create(
                user=self.owner, amount='100.00', payment_method='cash',
                **{model.__name__.lower(): obj},
            )
            for user, expected in ((None, 401), (other, 404), (moderator, 403)):
                with self.subTest(model=model.__name__, user=user):
                    self.client.force_authenticate(user)
                    self.assertEqual(self.client.delete(route.format(obj.pk)).status_code, expected)
