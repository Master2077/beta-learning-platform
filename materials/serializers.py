from rest_framework import serializers
from .models import Course, Lesson
from .access import visible_to
from .validators import validate_material_links, validate_youtube_url

class LessonSerializer(serializers.ModelSerializer):
    title = serializers.CharField(max_length=255, validators=[validate_material_links])
    description = serializers.CharField(required=False, allow_blank=True, validators=[validate_material_links])
    video_url = serializers.URLField(
        max_length=500, required=False, allow_blank=True, validators=[validate_youtube_url],
    )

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
    title = serializers.CharField(max_length=255, validators=[validate_material_links])
    description = serializers.CharField(required=False, allow_blank=True, validators=[validate_material_links])
    lessons_count = serializers.SerializerMethodField()
    is_subscribed = serializers.SerializerMethodField()
    lessons = LessonSerializer(many=True, read_only=True)

    class Meta:
        model = Course
        fields = ("id", "title", "preview", "description", "lessons_count", "lessons", "owner", "is_subscribed", "price")
        read_only_fields = ("owner",)

    def get_lessons_count(self, obj) -> int:
        return obj.lessons.count()

    def get_is_subscribed(self, obj) -> bool:
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        if hasattr(obj, "user_is_subscribed"):
            return obj.user_is_subscribed
        return obj.subscriptions.filter(user=request.user).exists()
