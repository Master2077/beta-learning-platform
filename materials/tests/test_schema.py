from rest_framework.test import APITestCase


class DocumentationTests(APITestCase):
    def test_documentation_is_public(self):
        for path in ("/swagger/", "/redoc/", "/swagger.json"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_schema_describes_all_operations(self):
        response = self.client.get('/swagger.json')
        self.assertEqual(response.status_code, 200)
        schema = response.json()
        paths = schema['paths']
        expected = {
            '/courses/': {'get', 'post'},
            '/courses/{id}/': {'get', 'put', 'patch', 'delete'},
            '/courses/{id}/subscribe/': {'post'},
            '/lessons/': {'get'}, '/lessons/create/': {'post'},
            '/lessons/{id}/': {'get'}, '/lessons/{id}/update/': {'put', 'patch'},
            '/lessons/{id}/delete/': {'delete'},
            '/users/': {'get', 'post'}, '/users/{id}/': {'get', 'put', 'patch', 'delete'},
            '/payments/': {'get'}, '/register/': {'post'},
            '/payments/create/': {'post'}, '/payments/{id}/status/': {'get'},
            '/token/': {'post'}, '/token/refresh/': {'post'},
        }
        for path, methods in expected.items():
            with self.subTest(path=path):
                self.assertIn(path, paths)
                self.assertTrue(methods.issubset(paths[path]))
        for path in ('/register/', '/token/', '/token/refresh/'):
            self.assertEqual(paths[path]['post']['security'], [])
        for path in ('/courses/', '/lessons/'):
            operation = paths[path]['get']
            self.assertTrue({'page', 'page_size'}.issubset({p['name'] for p in operation['parameters']}))
            self.assertIn('results', operation['responses']['200']['schema']['properties'])
        subscription = paths['/courses/{id}/subscribe/']['post']
        self.assertTrue({'200', '201', '401', '404'}.issubset(subscription['responses']))
        self.assertEqual(schema['definitions']['Course']['properties']['is_subscribed']['type'], 'boolean')
        self.assertEqual(schema['definitions']['Course']['properties']['lessons_count']['type'], 'integer')
        payment_parameters = {p['name'] for p in paths['/payments/']['get']['parameters']}
        self.assertTrue({'course', 'lesson', 'payment_method', 'ordering'}.issubset(payment_parameters))

    def test_uploads_registration_and_jwt_schemas(self):
        paths = self.client.get('/swagger.json').json()['paths']
        for path, field in (('/courses/', 'preview'), ('/lessons/create/', 'preview'), ('/register/', 'avatar')):
            operation = paths[path]['post']
            self.assertEqual(operation['consumes'], ['multipart/form-data'])
            parameters = {p['name']: p for p in operation['parameters']}
            self.assertEqual(parameters[field]['type'], 'file')
        registration = paths['/register/']['post']
        parameters = {p['name']: p for p in registration['parameters']}
        self.assertTrue(parameters['password']['required'])
        self.assertTrue(parameters['email']['required'])
        self.assertNotIn('password', registration['responses']['201']['schema']['properties'])
        token = paths['/token/']['post']
        body = next(p['schema'] for p in token['parameters'] if p['in'] == 'body')
        self.assertSetEqual(set(body['required']), {'email', 'password'})
        self.assertSetEqual(set(token['responses']['200']['schema']['properties']), {'access', 'refresh'})
        refresh = paths['/token/refresh/']['post']
        self.assertSetEqual(set(refresh['responses']['200']['schema']['properties']), {'access'})

    def test_partial_update_fields_are_optional_but_put_fields_are_required(self):
        paths = self.client.get('/swagger.json').json()['paths']
        for path, required in (('/courses/{id}/', 'title'), ('/lessons/{id}/update/', 'title'), ('/users/{id}/', 'email')):
            with self.subTest(path=path):
                patch_fields = [p for p in paths[path]['patch']['parameters'] if p['in'] == 'formData']
                self.assertTrue(patch_fields)
                self.assertFalse(any(p.get('required') for p in patch_fields))
                put_fields = {p['name']: p for p in paths[path]['put']['parameters']}
                self.assertTrue(put_fields[required]['required'])

    def test_errors_and_status_response_are_documented(self):
        schema = self.client.get('/swagger.json').json()
        paths = schema['paths']
        self.assertIn('400', paths['/payments/']['get']['responses'])
        for path in ('/courses/', '/lessons/'):
            self.assertIn('detail', paths[path]['get']['responses']['404']['schema']['properties'])
        for path, method in (('/payments/create/', 'post'), ('/payments/{id}/status/', 'get')):
            for code in ('502', '503'):
                self.assertIn('detail', paths[path][method]['responses'][code]['schema']['properties'])
        operation = paths['/payments/{id}/status/']['get']
        self.assertTrue({'200', '401', '404', '409', '502', '503'}.issubset(operation['responses']))
        fields = schema['definitions']['Payment']['properties']
        for name in ('payment_status', 'session_status', 'status_checked_at'):
            self.assertTrue(fields[name]['readOnly'])
