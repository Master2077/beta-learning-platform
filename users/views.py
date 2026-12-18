from django.db.models.deletion import ProtectedError
from django.db import transaction
from rest_framework.response import Response
from rest_framework import status
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, viewsets
from rest_framework.exceptions import APIException
from rest_framework.filters import OrderingFilter
from rest_framework.permissions import AllowAny
from .models import Payment, User
from .serializers import PaymentFilterSerializer, PaymentSerializer, PaymentCreateSerializer, UserSerializer
from .services import create_course_checkout, retrieve_payment_status


class RegisterAPIView(generics.CreateAPIView):
    serializer_class = UserSerializer
    permission_classes = [AllowAny]
    authentication_classes = []


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return User.objects.none()
        return super().get_queryset().filter(pk=self.request.user.pk)

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            error = APIException("Нельзя удалить пользователя, у которого есть платежи.")
            error.status_code = 409
            raise error

class PaymentListAPIView(generics.ListAPIView):
    queryset = Payment.objects.none()
    serializer_class = PaymentSerializer
    filter_backends = [OrderingFilter]
    ordering_fields = ["payment_date"]
    ordering = ["-payment_date", "-pk"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Payment.objects.none()
        filters = PaymentFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return Payment.objects.filter(user=self.request.user, **filters.validated_data)


class PaymentCreateAPIView(generics.GenericAPIView):
    serializer_class = PaymentCreateSerializer

    @swagger_auto_schema(
        operation_description="Создать тестовую оплату доступного курса в USD. Передайте только course. Сумма берётся из цены курса. Ответ содержит ссылку Checkout; он не подтверждает факт оплаты.",
        responses={201: PaymentSerializer, 502: "Ошибка Stripe", 503: "Stripe не настроен"},
    )
    @transaction.atomic
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        course = serializer.validated_data["course"]
        payment = Payment.objects.create(
            user=request.user, course=course, amount=course.price,
            currency="usd", payment_method=Payment.Method.STRIPE,
        )
        checkout = create_course_checkout(payment)
        for field, value in checkout.items():
            setattr(payment, field, value)
        payment.save(update_fields=list(checkout))
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)


class PaymentStatusAPIView(generics.GenericAPIView):
    serializer_class = PaymentSerializer
    queryset = Payment.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Payment.objects.none()
        return Payment.objects.filter(user=self.request.user).select_for_update()

    @swagger_auto_schema(
        operation_description="Запросить Stripe и сохранить актуальные статусы оплаты и Checkout-сессии своего платежа. Обновляет status_checked_at; при ошибке прежние значения сохраняются. paid означает оплату, complete — завершение сессии, а не обязательно оплату. Список платежей возвращает последний сохранённый статус без обращения к Stripe.",
        responses={200: PaymentSerializer, 409: "У платежа нет сессии Stripe", 502: "Ошибка Stripe", 503: "Stripe не настроен"},
    )
    @transaction.atomic
    def get(self, request, pk):
        payment = self.get_object()
        if payment.payment_method != Payment.Method.STRIPE or not payment.stripe_session_id:
            error = APIException("Проверка статуса доступна только платежам с сессией Stripe.")
            error.status_code = 409
            raise error
        fields = retrieve_payment_status(payment)
        for field, value in fields.items():
            setattr(payment, field, value)
        payment.save(update_fields=list(fields))
        return Response(self.get_serializer(payment).data)
