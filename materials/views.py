from rest_framework import generics, viewsets
from rest_framework.permissions import AllowAny

from .models import Course, Lesson
from .serializers import CourseSerializer, LessonSerializer


class CourseViewSet(viewsets.ModelViewSet):
    queryset = Course.objects.prefetch_related("lessons").order_by("pk")
    serializer_class = CourseSerializer
    permission_classes = [AllowAny]
    authentication_classes = []


class LessonListCreateAPIView(generics.ListCreateAPIView):
    queryset = Lesson.objects.all().order_by("pk")
    serializer_class = LessonSerializer
    permission_classes = [AllowAny]
    authentication_classes = []


class LessonRetrieveUpdateDestroyAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Lesson.objects.all()
    serializer_class = LessonSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
