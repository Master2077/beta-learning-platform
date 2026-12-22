import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings


class DeploymentTests(SimpleTestCase):
    """Проверяет необходимые для Swagger ресурсы при отключённой отладке."""

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
    def test_swagger_works_without_debug(self):
        self.assertEqual(self.client.get("/swagger/").status_code, 200)
        self.assertEqual(self.client.get("/swagger.json").status_code, 200)

    def test_collectstatic_includes_swagger_and_admin(self):
        with tempfile.TemporaryDirectory() as directory:
            with override_settings(DEBUG=False, STATIC_ROOT=directory):
                call_command("collectstatic", interactive=False, verbosity=0)
            self.assertTrue((Path(directory) / "drf-yasg/style.css").is_file())
            self.assertTrue((Path(directory) / "admin/css/base.css").is_file())
