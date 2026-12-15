from rest_framework import serializers
from .models import Course, Lesson
from .access import visible_to

class LessonSerializer(serializers.ModelSerializer):
    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        fields["course"].queryset = (
            visible_to(Course.objects.all(), request) if request else Course.objects.none()
        )
        return fields

    class Meta:
        model = Lesson
        fields = ("id", "title", "description", "preview", "video_url", "course", "owner")
        read_only_fields = ("owner",)

class CourseSerializer(serializers.ModelSerializer):
    lessons_count = serializers.SerializerMethodField()
    lessons = LessonSerializer(many=True, read_only=True)

    class Meta:
        model = Course
        fields = ("id", "title", "preview", "description", "lessons_count", "lessons", "owner")
        read_only_fields = ("owner",)

    def get_lessons_count(self, obj):
        return obj.lessons.count()
