from django.db import transaction
from django.db.models.deletion import ProtectedError
from rest_framework.exceptions import APIException


class PaidMaterialConflict(APIException):
    status_code = 409
    default_detail = "Нельзя удалить материал, для которого есть платежи."
    default_code = "material_has_payments"


class ProtectedPaymentDeleteMixin:
    def perform_destroy(self, instance):
        try:
            with transaction.atomic():
                super().perform_destroy(instance)
        except ProtectedError as exc:
            raise PaidMaterialConflict() from exc
