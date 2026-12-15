from django.db.models.deletion import ProtectedError
from rest_framework import generics, viewsets
from rest_framework.exceptions import APIException
from rest_framework.filters import OrderingFilter
from rest_framework.permissions import AllowAny
from .models import Payment, User
from .serializers import PaymentFilterSerializer, PaymentSerializer, UserSerializer


class RegisterAPIView(generics.CreateAPIView):
    serializer_class = UserSerializer
    permission_classes = [AllowAny]
    authentication_classes = []


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer

    def get_queryset(self):
        return super().get_queryset().filter(pk=self.request.user.pk)

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            error = APIException("Нельзя удалить пользователя, у которого есть платежи.")
            error.status_code = 409
            raise error

class PaymentListAPIView(generics.ListAPIView):
    serializer_class = PaymentSerializer
    filter_backends = [OrderingFilter]
    ordering_fields = ["payment_date"]
    ordering = ["-payment_date", "-pk"]

    def get_queryset(self):
        filters = PaymentFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return Payment.objects.filter(**filters.validated_data)
