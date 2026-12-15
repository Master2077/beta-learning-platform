from rest_framework import generics, viewsets
from rest_framework.permissions import IsAuthenticated
from django.db.models import Prefetch

from users.permissions import IsModerator, IsOwner

from .models import Course, Lesson
from .serializers import CourseSerializer, LessonSerializer
from .access import visible_to
from .mixins import ProtectedPaymentDeleteMixin


class CourseViewSet(ProtectedPaymentDeleteMixin, viewsets.ModelViewSet):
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
        return visible_to(super().get_queryset(), self.request).prefetch_related(
            Prefetch("lessons", queryset=visible_to(Lesson.objects.all(), self.request))
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class LessonQuerysetMixin:
    queryset = Lesson.objects.all().order_by("pk")

    def get_queryset(self):
        return visible_to(super().get_queryset(), self.request)


class LessonListAPIView(LessonQuerysetMixin, generics.ListAPIView):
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
