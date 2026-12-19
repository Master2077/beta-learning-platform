from unittest.mock import Mock, patch

import requests
from django.contrib.auth.models import Group
from django.test import override_settings
from rest_framework.test import APITestCase

from materials.models import Course
from users.models import Payment, User
from users.permissions import MODERATOR_GROUP


@override_settings(STRIPE_SECRET_KEY="sk_test_fake_key")
class PaymentStatusTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="status@example.com")
        self.other = User.objects.create_user(email="other-status@example.com")
        self.course = Course.objects.create(title="Python", owner=self.user)
        self.payment = Payment.objects.create(
            user=self.user, course=self.course, amount="10.00", currency="usd",
            payment_method="stripe", stripe_session_id="cs_test_existing",
            payment_url="https://checkout.stripe.com/c/pay/cs_test_existing",
        )
        self.url = f"/api/payments/{self.payment.pk}/status/"
        self.client.force_authenticate(self.user)
        self.session = {
            "id": self.payment.stripe_session_id, "client_reference_id": str(self.payment.pk),
            "payment_status": "paid", "status": "complete", "url": None,
        }

    def response(self, data=None):
        result = Mock()
        result.json.return_value = self.session if data is None else data
        return result

    def assert_unchanged(self):
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.payment_status, "unknown")
        self.assertEqual(self.payment.session_status, "unknown")
        self.assertIsNone(self.payment.status_checked_at)

    def test_paid_status_is_saved_and_returned_in_list(self):
        with patch('users.services.requests.get', return_value=self.response()) as get:
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.payment_status, 'paid')
        self.assertEqual(self.payment.session_status, 'complete')
        self.assertIsNotNone(self.payment.status_checked_at)
        self.assertEqual(response.data['payment_status'], 'paid')
        self.assertEqual(response.data['payment_url'], self.payment.payment_url)
        get.assert_called_once_with(
            'https://api.stripe.com/v1/checkout/sessions/cs_test_existing',
            auth=('sk_test_fake_key', ''), timeout=(5, 20),
        )
        with patch('users.services.requests.get') as get:
            self.assertEqual(self.client.get('/api/payments/').data[0]['payment_status'], 'paid')
            get.assert_not_called()

    def test_all_supported_statuses_and_repeated_checks(self):
        for payment_status, session_status in (
            ('unpaid', 'open'), ('unpaid', 'expired'), ('unpaid', 'complete'),
            ('no_payment_required', 'complete'), ('paid', 'complete'), ('paid', 'complete'),
        ):
            with self.subTest(payment_status=payment_status, session_status=session_status):
                session = dict(self.session, payment_status=payment_status, status=session_status)
                with patch('users.services.requests.get', return_value=self.response(session)):
                    response = self.client.get(self.url)
                self.assertEqual(response.status_code, 200)
                self.payment.refresh_from_db()
                self.assertEqual(self.payment.payment_status, payment_status)
                self.assertEqual(self.payment.session_status, session_status)
                self.assertEqual(Payment.objects.count(), 1)

    def test_authentication_and_ownership_checked_before_stripe(self):
        with patch('users.services.requests.get') as get:
            self.client.force_authenticate(None)
            self.assertEqual(self.client.get(self.url).status_code, 401)
            self.client.force_authenticate(self.other)
            self.assertEqual(self.client.get(self.url).status_code, 404)
            self.other.groups.add(Group.objects.create(name=MODERATOR_GROUP))
            self.assertEqual(self.client.get(self.url).status_code, 404)
            self.assertEqual(self.client.get('/api/payments/99999/status/').status_code, 404)
            get.assert_not_called()
        self.assert_unchanged()

    def test_non_stripe_or_missing_session_returns_conflict(self):
        for method, session in (('cash', ''), ('stripe', '')):
            self.payment.payment_method, self.payment.stripe_session_id = method, session
            self.payment.save()
            with patch('users.services.requests.get') as get:
                response = self.client.get(self.url)
                self.assertEqual(response.status_code, 409)
                self.assertIn('detail', response.data)
                get.assert_not_called()

    def test_network_and_http_errors_preserve_status(self):
        upstream = requests.Response()
        upstream.status_code = 404
        for error in (requests.Timeout('private'), requests.ConnectionError('private'), requests.HTTPError('private', response=upstream)):
            with patch('users.services.requests.get', side_effect=error):
                response = self.client.get(self.url)
            self.assertEqual(response.status_code, 502)
            self.assertNotIn('private', str(response.data))
            self.assert_unchanged()

    def test_invalid_or_unrelated_response_is_not_saved(self):
        invalid = [None, {}, []]
        for field, value in (
            ('id', 'cs_other'), ('client_reference_id', '9999'),
            ('payment_status', 'unexpected'), ('status', 'unexpected'),
            ('payment_status', None), ('status', None),
        ):
            invalid.append(dict(self.session, **{field: value}))
        for data in invalid:
            with self.subTest(data=data):
                response = Mock()
                response.json.return_value = data
                with patch('users.services.requests.get', return_value=response):
                    self.assertEqual(self.client.get(self.url).status_code, 502)
                self.assert_unchanged()

    def test_invalid_json_does_not_change_previous_successful_status(self):
        with patch('users.services.requests.get', return_value=self.response()):
            self.client.get(self.url)
        self.payment.refresh_from_db()
        previous_time = self.payment.status_checked_at
        response = self.response()
        response.json.side_effect = ValueError('bad json')
        with patch('users.services.requests.get', return_value=response):
            self.assertEqual(self.client.get(self.url).status_code, 502)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.payment_status, 'paid')
        self.assertEqual(self.payment.status_checked_at, previous_time)

    def test_missing_key_and_unused_redirect_settings(self):
        with override_settings(STRIPE_SECRET_KEY=''), patch('users.services.requests.get') as get:
            self.assertEqual(self.client.get(self.url).status_code, 503)
            get.assert_not_called()
        with override_settings(STRIPE_SUCCESS_URL='invalid', STRIPE_CANCEL_URL='invalid'):
            with patch('users.services.requests.get', return_value=self.response()):
                self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_client_cannot_supply_payment_status(self):
        self.session['payment_status'] = 'unpaid'
        self.session['status'] = 'open'
        with patch('users.services.requests.get', return_value=self.response()):
            response = self.client.get(self.url, {'payment_status': 'paid', 'stripe_session_id': 'cs_other'})
        self.assertEqual(response.data['payment_status'], 'unpaid')
        self.assertEqual(self.client.patch(self.url, {'payment_status': 'paid'}).status_code, 405)
