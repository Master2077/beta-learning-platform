from django.db import models


class Course(models.Model):
    title = models.CharField("название", max_length=255)
    preview = models.ImageField("превью", upload_to="courses/previews/", blank=True)
    description = models.TextField("описание", blank=True)

    class Meta:
        verbose_name = "курс"
        verbose_name_plural = "курсы"
        ordering = ["pk"]

    def __str__(self):
        return self.title


class Lesson(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.SET_NULL,
        related_name="lessons",
        verbose_name="курс",
        null=True,
        blank=True,
    )
    title = models.CharField("название", max_length=255)
    description = models.TextField("описание", blank=True)
    preview = models.ImageField("превью", upload_to="lessons/previews/", blank=True)
    video_url = models.URLField("ссылка на видео", max_length=500, blank=True)

    class Meta:
        verbose_name = "урок"
        verbose_name_plural = "уроки"
        ordering = ["pk"]

    def __str__(self):
        return self.title
