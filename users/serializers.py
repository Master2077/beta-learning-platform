from rest_framework import serializers
from .models import Payment

class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ("id", "user", "payment_date", "course", "lesson", "amount", "payment_method")

class PaymentFilterSerializer(serializers.Serializer):
    course = serializers.IntegerField(min_value=1, required=False)
    lesson = serializers.IntegerField(min_value=1, required=False)
    payment_method = serializers.ChoiceField(choices=Payment.Method.choices, required=False)
