from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction
from rest_framework.validators import UniqueValidator
from .models import Payment, User
from materials.models import Course
from materials.access import visible_to


class NormalizedEmailField(serializers.EmailField):
    def to_internal_value(self, data):
        return User.objects.normalize_email(super().to_internal_value(data))


class UserSerializer(serializers.ModelSerializer):
    email = NormalizedEmailField(
        max_length=254,
        validators=[UniqueValidator(
            queryset=User.objects.all(), message="Пользователь с таким email уже существует.",
        )],
    )
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta:
        model = User
        fields = ("id", "email", "password", "first_name", "last_name", "phone", "city", "avatar")
        read_only_fields = ("id",)

    def validate(self, attrs):
        if self.instance is None and "password" not in attrs:
            raise serializers.ValidationError({"password": "Это поле обязательно."})
        if "password" in attrs:
            candidate = User(**{
                field: attrs.get(field, getattr(self.instance, field, ""))
                for field in ("email", "first_name", "last_name")
            })
            validate_password(attrs["password"], user=candidate)
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError:
            if User.objects.filter(email=validated_data["email"]).exists():
                raise serializers.ValidationError({"email": "Пользователь с таким email уже существует."})
            raise

    def update(self, instance, validated_data):
        email = validated_data.get("email", instance.email)
        password = validated_data.pop("password", None)
        try:
            with transaction.atomic():
                if password is not None:
                    instance.set_password(password)
                return super().update(instance, validated_data)
        except IntegrityError:
            instance.refresh_from_db()
            if User.objects.filter(email=email).exclude(pk=instance.pk).exists():
                raise serializers.ValidationError({"email": "Пользователь с таким email уже существует."})
            raise

class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ("id", "user", "payment_date", "course", "lesson", "amount", "payment_method", "currency", "stripe_product_id", "stripe_price_id", "stripe_session_id", "payment_url", "payment_status", "session_status", "status_checked_at")
        read_only_fields = fields


class PaymentCreateSerializer(serializers.Serializer):
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.none())

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request:
            fields["course"].queryset = visible_to(Course.objects.all(), request)
        return fields

    def validate_course(self, course):
        if course.price <= 0:
            raise serializers.ValidationError("Для оплаты курса необходимо установить положительную цену.")
        return course

class PaymentFilterSerializer(serializers.Serializer):
    course = serializers.IntegerField(min_value=1, required=False)
    lesson = serializers.IntegerField(min_value=1, required=False)
    payment_method = serializers.ChoiceField(choices=Payment.Method.choices, required=False)
