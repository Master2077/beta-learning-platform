from rest_framework import generics
from rest_framework.filters import OrderingFilter
from rest_framework.permissions import AllowAny
from .models import Payment
from .serializers import PaymentFilterSerializer, PaymentSerializer

class PaymentListAPIView(generics.ListAPIView):
    serializer_class = PaymentSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    filter_backends = [OrderingFilter]
    ordering_fields = ["payment_date"]
    ordering = ["-payment_date", "-pk"]

    def get_queryset(self):
        filters = PaymentFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return Payment.objects.filter(**filters.validated_data)
