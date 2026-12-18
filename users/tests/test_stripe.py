from decimal import Decimal
from unittest.mock import Mock, patch

import requests
from django.test import override_settings
from rest_framework.test import APITestCase

from materials.models import Course
from users.models import Payment, User


@override_settings(
    STRIPE_SECRET_KEY="sk_test_fake_key",
    STRIPE_SUCCESS_URL="https://example.com/success",
    STRIPE_CANCEL_URL="https://example.com/cancel",
)
class StripePaymentTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="buyer@example.com")
        self.other = User.objects.create_user(email="other@example.com")
        self.course = Course.objects.create(title="Python", price=Decimal("19.99"), owner=self.user)
        self.client.force_authenticate(self.user)
        self.responses = [
            self.response({"id": "prod_test"}),
            self.response({"id": "price_test"}),
            self.response({"id": "cs_test", "url": "https://checkout.stripe.com/c/pay/cs_test", "payment_status": "unpaid", "status": "open"}),
        ]

    @staticmethod
    def response(data):
        response = Mock()
        response.json.return_value = data
        return response

    def test_checkout_sequence_and_server_controlled_payment_fields(self):
        with patch('users.services.requests.post', side_effect=self.responses) as post:
            response = self.client.post('/api/payments/create/', {
                'course': self.course.pk, 'amount': '0.01', 'user': self.other.pk,
                'payment_method': 'cash', 'payment_url': 'https://example.com',
            })
        self.assertEqual(response.status_code, 201, response.data)
        payment = Payment.objects.get()
        self.assertEqual(payment.user, self.user)
        self.assertEqual(payment.amount, Decimal('19.99'))
        self.assertEqual(payment.payment_method, 'stripe')
        self.assertEqual(payment.currency, 'usd')
        self.assertEqual(payment.stripe_product_id, 'prod_test')
        self.assertEqual(payment.stripe_price_id, 'price_test')
        self.assertEqual(payment.stripe_session_id, 'cs_test')
        self.assertEqual(payment.payment_status, 'unpaid')
        self.assertEqual(payment.session_status, 'open')
        self.assertIsNotNone(payment.status_checked_at)
        self.assertEqual(response.data['payment_url'], payment.payment_url)
        calls = post.call_args_list
        self.assertEqual([call.args[0] for call in calls], [
            'https://api.stripe.com/v1/products', 'https://api.stripe.com/v1/prices',
            'https://api.stripe.com/v1/checkout/sessions',
        ])
        self.assertEqual(calls[0].kwargs['data']['name'], self.course.title)
        self.assertEqual(calls[1].kwargs['data'], {'product': 'prod_test', 'currency': 'usd', 'unit_amount': 1999})
        self.assertEqual(calls[2].kwargs['data']['line_items[0][price]'], 'price_test')
        self.assertEqual(calls[2].kwargs['data']['mode'], 'payment')
        self.assertEqual(calls[2].kwargs['data']['allowed_payment_method_types[0]'], 'card')
        self.assertNotIn('payment_method_types[0]', calls[2].kwargs['data'])
        self.assertEqual(calls[2].kwargs['data']['client_reference_id'], str(payment.pk))
        self.assertEqual(calls[2].kwargs['data']['success_url'], 'https://example.com/success')
        self.assertEqual(len({call.kwargs['headers']['Idempotency-Key'] for call in calls}), 3)
        self.assertTrue(all(call.kwargs['timeout'] == (5, 20) for call in calls))

    def test_stripe_failure_at_each_step_rolls_back_payment(self):
        for step in range(3):
            with self.subTest(step=step):
                with patch('users.services.requests.post', side_effect=self.responses[:step] + [requests.Timeout('secret details')]):
                    response = self.client.post('/api/payments/create/', {'course': self.course.pk})
                self.assertEqual(response.status_code, 502)
                self.assertNotIn('secret details', str(response.data))
                self.assertFalse(Payment.objects.exists())

    def test_http_and_invalid_json_errors(self):
        for failure in ('http', 'json', 'missing_id', 'bad_url'):
            with self.subTest(failure=failure):
                bad = self.response({})
                responses = [bad]
                if failure == 'http':
                    bad.raise_for_status.side_effect = requests.HTTPError('Stripe private error')
                elif failure == 'json':
                    bad.json.side_effect = ValueError('bad json')
                elif failure == 'bad_url':
                    responses = self.responses[:2] + [self.response({'id': 'cs_test', 'url': 'https://evil.example'})]
                with patch('users.services.requests.post', side_effect=responses):
                    response = self.client.post('/api/payments/create/', {'course': self.course.pk})
                self.assertEqual(response.status_code, 502)
                self.assertFalse(Payment.objects.exists())

    def test_invalid_request_never_calls_stripe(self):
        foreign = Course.objects.create(title='Foreign', price='10.00', owner=self.other)
        free = Course.objects.create(title='Free', owner=self.user)
        with patch('users.services.requests.post') as post:
            for data in ({}, {'course': 'bad'}, {'course': 99999}, {'course': foreign.pk}, {'course': free.pk}):
                self.assertEqual(self.client.post('/api/payments/create/', data).status_code, 400)
            self.client.force_authenticate(None)
            self.assertEqual(self.client.post('/api/payments/create/', {'course': self.course.pk}).status_code, 401)
            post.assert_not_called()

    def test_missing_or_live_key_is_rejected_before_requests(self):
        for key in ('', 'sk_live_fake'):
            with override_settings(STRIPE_SECRET_KEY=key), patch('users.services.requests.post') as post:
                self.assertEqual(self.client.post('/api/payments/create/', {'course': self.course.pk}).status_code, 503)
                post.assert_not_called()
                self.assertFalse(Payment.objects.exists())

    def test_invalid_redirect_url_is_rejected_before_requests(self):
        with override_settings(STRIPE_SUCCESS_URL='invalid'), patch('users.services.requests.post') as post:
            self.assertEqual(self.client.post('/api/payments/create/', {'course': self.course.pk}).status_code, 503)
            post.assert_not_called()

    def test_payment_links_are_not_exposed_to_other_users(self):
        Payment.objects.create(user=self.other, course=self.course, amount='10.00', payment_method='stripe', payment_url='https://checkout.stripe.com/c/pay/other')
        self.assertEqual(self.client.get('/api/payments/').data, [])

    def test_schema_contains_checkout_request_and_response(self):
        schema = self.client.get('/swagger.json').json()
        operation = schema['paths']['/payments/create/']['post']
        self.assertTrue({'201', '400', '401', '502', '503'}.issubset(operation['responses']))
        self.assertIn('payment_url', schema['definitions']['Payment']['properties'])
        self.assertEqual(schema['definitions']['PaymentCreate']['required'], ['course'])

    def test_safe_diagnostics_distinguish_network_and_stripe_errors(self):
        cases = [
            (requests.Timeout('sk_test_private'), 'timeout'),
            (requests.ConnectionError('sk_test_private'), 'connection'),
            (requests.exceptions.SSLError('sk_test_private'), 'tls'),
        ]
        for status_code, reason in ((400, 'parameters'), (401, 'credentials'), (403, 'credentials'), (429, 'rate_limit'), (500, 'request')):
            upstream = requests.Response()
            upstream.status_code = status_code
            cases.append((requests.HTTPError('sk_test_private', response=upstream), reason))
        for error, reason in cases:
            with self.subTest(reason=reason), self.assertLogs('users.services', level='WARNING') as logs:
                with patch('users.services.requests.post', side_effect=error):
                    response = self.client.post('/api/payments/create/', {'course': self.course.pk})
                self.assertEqual(response.status_code, 502)
                self.assertEqual(response.data['detail'].code, f'stripe_{reason}')
                self.assertIn('products', str(response.data))
                self.assertNotIn('sk_test_private', str(response.data) + str(logs.output))
                self.assertFalse(Payment.objects.exists())
