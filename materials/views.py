from datetime import timedelta

from django.utils import timezone
from rest_framework import generics, viewsets
from rest_framework.permissions import IsAuthenticated
from django.db.models import Exists, OuterRef, Prefetch
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from users.permissions import IsModerator, IsOwner

from .models import Course, Lesson, Subscription
from .serializers import CourseSerializer, LessonSerializer
from .access import visible_to
from .mixins import ProtectedPaymentDeleteMixin
from .paginators import MaterialsPagination
from .tasks import send_course_update_email


class CourseViewSet(ProtectedPaymentDeleteMixin, viewsets.ModelViewSet):
    pagination_class = MaterialsPagination
    queryset = Course.objects.all()
    serializer_class = CourseSerializer

    def get_permissions(self):
        permission_classes = [IsAuthenticated]
        if self.action in ("create", "destroy"):
            permission_classes.append(~IsModerator)
        if self.action == "destroy":
            permission_classes.append(IsOwner)
        elif self.action in ("retrieve", "update", "partial_update"):
            permission_classes.append(IsModerator | IsOwner)
        return [permission() for permission in permission_classes]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Course.objects.none()
        return visible_to(super().get_queryset(), self.request).annotate(
            user_is_subscribed=Exists(
                Subscription.objects.filter(course_id=OuterRef("pk"), user_id=self.request.user.pk)
            ),
        ).prefetch_related(
            Prefetch("lessons", queryset=visible_to(Lesson.objects.all(), self.request))
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @transaction.atomic
    def perform_update(self, serializer):
        """Уведомляет после обновления, если курс не менялся более четырёх часов."""
        # Блокировка строки не позволяет параллельным запросам назначить две рассылки.
        serializer.instance = self.get_queryset().select_for_update().get(pk=serializer.instance.pk)
        should_notify = timezone.now() - serializer.instance.updated_at > timedelta(hours=4)
        course = serializer.save()
        if should_notify:
            transaction.on_commit(lambda: send_course_update_email.delay(course.pk))


class LessonQuerysetMixin:
    queryset = Lesson.objects.all().order_by("pk")

    def get_queryset(self):
        return visible_to(super().get_queryset(), self.request)


class LessonListAPIView(LessonQuerysetMixin, generics.ListAPIView):
    pagination_class = MaterialsPagination
    serializer_class = LessonSerializer
    permission_classes = [IsAuthenticated]


class LessonCreateAPIView(generics.CreateAPIView):
    serializer_class = LessonSerializer
    permission_classes = [IsAuthenticated, ~IsModerator]

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class LessonRetrieveAPIView(LessonQuerysetMixin, generics.RetrieveAPIView):
    serializer_class = LessonSerializer
    permission_classes = [IsAuthenticated, IsModerator | IsOwner]


class LessonUpdateAPIView(LessonQuerysetMixin, generics.UpdateAPIView):
    serializer_class = LessonSerializer
    permission_classes = [IsAuthenticated, IsModerator | IsOwner]


class LessonDestroyAPIView(ProtectedPaymentDeleteMixin, LessonQuerysetMixin, generics.DestroyAPIView):
    serializer_class = LessonSerializer
    permission_classes = [IsAuthenticated, ~IsModerator, IsOwner]


class CourseSubscriptionAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        course = get_object_or_404(
            visible_to(Course.objects.select_for_update(), request), pk=pk,
        )
        subscription, created = Subscription.objects.get_or_create(user=request.user, course=course)
        if created:
            return Response(
                {"course": course.pk, "is_subscribed": True, "message": "Подписка оформлена."},
                status=status.HTTP_201_CREATED,
            )
        subscription.delete()
        return Response({"course": course.pk, "is_subscribed": False, "message": "Подписка отменена."})
