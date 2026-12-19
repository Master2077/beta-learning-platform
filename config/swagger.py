from drf_yasg import openapi
from drf_yasg.inspectors import SwaggerAutoSchema
from drf_yasg.views import get_schema_view
from rest_framework.permissions import AllowAny


def object_schema(properties, required=None):
    return openapi.Schema(type=openapi.TYPE_OBJECT, properties=properties, required=required)


STRING = openapi.Schema(type=openapi.TYPE_STRING)
ERROR = object_schema({"detail": STRING})
VALIDATION_ERROR = openapi.Schema(
    type="object", additional_properties=openapi.Schema(type="array", items=STRING),
)
SUBSCRIPTION = object_schema({
    "course": openapi.Schema(type=openapi.TYPE_INTEGER),
    "is_subscribed": openapi.Schema(type=openapi.TYPE_BOOLEAN),
    "message": STRING,
})
USER_RESPONSE = object_schema({
    "id": openapi.Schema(type="integer"),
    "email": openapi.Schema(type="string", format="email"),
    "first_name": STRING, "last_name": STRING, "phone": STRING, "city": STRING,
    "avatar": openapi.Schema(type="string", format="uri", x_nullable=True),
})


class ProjectAutoSchema(SwaggerAutoSchema):
    """Дополняет схему описаниями прав, нестандартных ответов и JWT."""

    def get_consumes(self):
        if self.method in ("POST", "PUT", "PATCH") and self.view.__class__.__name__ in (
            "CourseViewSet", "LessonCreateAPIView", "LessonUpdateAPIView", "RegisterAPIView", "UserViewSet",
        ):
            return ["multipart/form-data"]
        return super().get_consumes()

    def get_security(self):
        if self.view.__class__.__name__ in ("RegisterAPIView", "TokenObtainPairView", "TokenRefreshView"):
            return []
        return [{"Bearer": []}]

    def get_request_serializer(self):
        serializer = super().get_request_serializer()
        if self.view.__class__.__name__ in ("RegisterAPIView", "UserViewSet") and self.method == "POST":
            from users.serializers import UserSerializer

            class UserCreateSerializer(UserSerializer):
                class Meta(UserSerializer.Meta):
                    ref_name = "UserCreate"

            serializer = UserCreateSerializer(context=self.view.get_serializer_context())
            serializer.fields["password"].required = True
        return serializer

    def get_summary_and_description(self):
        summary, description = super().get_summary_and_description()
        name = self.view.__class__.__name__
        descriptions = {
            "CourseViewSet": "Курсы: пользователь видит только свои объекты. Модератор видит и редактирует любые, но не создаёт и не удаляет. Владелец назначается автоматически. is_subscribed относится к текущему пользователю. Ссылки разрешены только на youtube.com и его поддомены.",
            "UserViewSet": "Пользователи: просмотр, изменение и удаление только своего профиля. При создании обязательны email и password. Пароль не возвращается в ответе. Пользователя с платежами удалить нельзя.",
            "RegisterAPIView": "Регистрация без авторизации. Обязательны уникальный email и пароль, проходящий проверку Django. Пароль не возвращается в ответе.",
            "PaymentListAPIView": "Список платежей текущего пользователя. Фильтры course, lesson и payment_method можно сочетать. ordering=payment_date — по возрастанию даты, ordering=-payment_date — по убыванию.",
            "CourseSubscriptionAPIView": "Переключение подписки текущего пользователя на доступный ему курс. POST без тела: создаёт подписку при её отсутствии (201), иначе удаляет (200). Повторный запрос меняет состояние подписки.",
            "TokenObtainPairView": "Получение access и refresh по email и паролю без авторизации. Для защищённых запросов укажите в Authorize: Bearer <access>.",
            "TokenRefreshView": "Получение нового access по действующему refresh без access-токена.",
        }
        if name.startswith("Lesson"):
            description = "Уроки: обычный пользователь работает только со своими объектами. Модератор просматривает и изменяет любые уроки, но не создаёт и не удаляет. Владелец назначается автоматически. Ссылки разрешены только на youtube.com и его поддомены."
        return summary, descriptions.get(name, description)

    def get_request_body_parameters(self, consumes):
        name = self.view.__class__.__name__
        if name == "CourseSubscriptionAPIView":
            return []
        if self.method == "POST" and name in ("TokenObtainPairView", "TokenRefreshView"):
            properties = {"email": openapi.Schema(type="string", format="email"), "password": openapi.Schema(type="string", format="password")}
            if name == "TokenRefreshView":
                properties = {"refresh": STRING}
            return [openapi.Parameter("data", openapi.IN_BODY, required=True, schema=object_schema(properties, list(properties)))]
        parameters = super().get_request_body_parameters(consumes)
        if self.method == "PATCH":
            for parameter in parameters:
                if parameter.get("in") == openapi.IN_FORM:
                    parameter["required"] = False
        return parameters

    def get_query_parameters(self):
        parameters = super().get_query_parameters()
        if self.view.__class__.__name__ == "PaymentListAPIView":
            parameters.extend([
                openapi.Parameter("course", openapi.IN_QUERY, type="integer", description="ID оплаченного курса"),
                openapi.Parameter("lesson", openapi.IN_QUERY, type="integer", description="ID оплаченного урока"),
                openapi.Parameter("payment_method", openapi.IN_QUERY, type="string", enum=["cash", "transfer", "stripe"], description="Наличные, перевод на счёт или Stripe"),
            ])
        return parameters

    def get_responses(self):
        name = self.view.__class__.__name__
        if name == "CourseSubscriptionAPIView":
            responses = openapi.Responses({
                "201": openapi.Response("Подписка оформлена", SUBSCRIPTION),
                "200": openapi.Response("Подписка отменена", SUBSCRIPTION),
            })
        elif name in ("TokenObtainPairView", "TokenRefreshView"):
            properties = {"access": STRING}
            if name == "TokenObtainPairView":
                properties["refresh"] = STRING
            responses = openapi.Responses({"200": openapi.Response("Токены", object_schema(properties))})
        else:
            responses = super().get_responses()
        if name in ("RegisterAPIView", "UserViewSet") and self.method != "DELETE":
            schema = USER_RESPONSE
            if getattr(self.view, "action", None) == "list":
                schema = openapi.Schema(type="array", items=USER_RESPONSE)
            responses["201" if self.method == "POST" else "200"] = openapi.Response("Данные пользователя без пароля", schema)
        if self.method in ("POST", "PUT", "PATCH") or name == "PaymentListAPIView":
            responses["400"] = openapi.Response("Ошибки валидации: имя поля и список сообщений", VALIDATION_ERROR)
        if self.get_security() or name.startswith("Token"):
            responses["401"] = openapi.Response("Отсутствует или недействителен токен / неверные учётные данные", ERROR)
        if name.startswith(("Course", "Lesson")):
            responses["403"] = openapi.Response("Операция запрещена для этой роли", ERROR)
        if "{" in self.path:
            responses["404"] = openapi.Response("Объект не найден или недоступен", ERROR)
        if self.method == "GET" and self.should_page():
            responses["404"] = openapi.Response("Страница не найдена", ERROR)
        if name in ("PaymentCreateAPIView", "PaymentStatusAPIView"):
            responses["502"] = openapi.Response("Ошибка Stripe или некорректный ответ сервиса", ERROR)
            responses["503"] = openapi.Response("Stripe не настроен", ERROR)
        if name == "PaymentStatusAPIView":
            responses["409"] = openapi.Response("У платежа нет сессии Stripe", ERROR)
        if self.method == "DELETE":
            responses["409"] = openapi.Response("Удаление запрещено: есть связанные платежи", ERROR)
        return responses


schema_view = get_schema_view(
    openapi.Info(title="Учебная платформа API", default_version="v1", description="Курсы, уроки, подписки и платежи. JWT: Bearer <access>. Размер страницы по умолчанию 10, page_size — до 100."),
    public=True,
    permission_classes=[AllowAny],
    authentication_classes=[],
)
